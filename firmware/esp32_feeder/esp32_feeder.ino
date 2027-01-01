// ESP32 aquaponic autofeeder — MQTT device for the Streamlit platform.
// Contract: CONTEXT.md §10 (topics, telemetry, command, ack).

#include <ArduinoJson.h>
#include <esp_system.h>
#include <esp_task_wdt.h>
#include <time.h>

#include "config.h"
#include "hw.h"
#include "net.h"
#include "protocol.h"

namespace {

enum FeedPhase : uint8_t {
  FEED_IDLE,
  FEED_OPENING,
  FEED_OPEN,
  FEED_CLOSING,
  FEED_SETTLE,
  FEED_GAP
};

FeedPhase phase = FEED_IDLE;
uint32_t phaseAt = 0;

int jobTotal = 0;
int jobRemaining = 0;
bool jobScheduled = false;
bool jobAckPending = false;
char jobFeedTime[9] = {0};
char jobAckId[48] = {0};

float distanceCm = -1;
int feedPct = -1;

float phValue = -1;
float phMv = -1;
bool phValid = false;

float tdsPpm = -1;
float tdsMv = -1;
bool tdsValid = false;

float waterTempCValue = -1;
bool waterTempValid = false;

// Kategori peringatan terakhir: 0 normal, 1 menipis, 2 habis.
uint8_t feedWarnLevel = 0;
bool feedWarnKnown = false;

uint32_t lastSensorAt = 0;
uint32_t lastPhAt = 0;
uint32_t lastTdsAt = 0;
uint32_t lastTelemetryAt = 0;
uint32_t lastDisplayAt = 0;
uint32_t lastSecondAt = 0;

bool wasMqttConnected = false;
bool wasWifiConnected = false;

bool ntpRequested = false;
bool ntpSynced = false;

const char *bootResetReason = "unknown";
bool bootEventSent = false;

void onMqttMessage(const char *topic, const uint8_t *payload, unsigned int len);
const char *stateString();
void measureDistance();
void logFeedWarning();
void publishTelemetry();
bool feedStart(int portions, bool scheduled, const char *feedTime, const char *ackId);
void feedTick();
void ntpStart();
void ntpTick();
void handleCommand(const proto::Command &cmd);
String stateSnapshotJson();

bool parseHhMmSs(const char *text, int &h, int &m, int &s) {
  if (text == nullptr || strlen(text) < 8) {
    return false;
  }
  if (sscanf(text, "%2d:%2d:%2d", &h, &m, &s) != 3) {
    return false;
  }
  return h >= 0 && h < 24 && m >= 0 && m < 60 && s >= 0 && s < 60;
}

bool parseIsoLocal(const char *text, int &y, int &mo, int &d, int &h, int &mi, int &s) {
  if (text == nullptr || strlen(text) < 19) {
    return false;
  }
  if (sscanf(text, "%4d-%2d-%2dT%2d:%2d:%2d", &y, &mo, &d, &h, &mi, &s) != 6) {
    return false;
  }
  return y >= 2020 && mo >= 1 && mo <= 12 && d >= 1 && d <= 31 && h >= 0 && h < 24 &&
         mi >= 0 && mi < 60 && s >= 0 && s < 60;
}

int pctFromCm(float cm) {
  if (cm < 0) {
    return -1;
  }
  const float span = HOPPER_EMPTY_CM - HOPPER_FULL_CM;
  if (span <= 0) {
    return -1;
  }
  float pct = (HOPPER_EMPTY_CM - cm) / span * 100.0f;
  if (pct < 0.0f) {
    pct = 0.0f;
  }
  if (pct > 100.0f) {
    pct = 100.0f;
  }
  return static_cast<int>(pct + 0.5f);
}

void measureDistance() {
  distanceCm = hw::readDistanceCm();
  feedPct = pctFromCm(distanceCm);

  // Cetak mentah + persentase tiap pengukuran: ini alat kalibrasi utama,
  // karena nilai cm di sini yang harus dipakai sebagai HOPPER_FULL/EMPTY_CM.
  if (distanceCm >= 0) {
    Serial.printf("[sensor] %.1f cm -> %d%%\n", distanceCm, feedPct);
  } else {
    Serial.println("[sensor] tidak valid");
  }

  logFeedWarning();
}

// Peringatan hanya dicetak saat kategorinya berubah, bukan tiap 2 detik.
// 0 = normal, 1 = menipis, 2 = habis.
// Histeresis: peringatan "menipis" baru dilepas di atas batas + hysteresis,
// supaya bacaan yang berayun di sekitar batas tidak memicu pesan berulang.
void logFeedWarning() {
  if (feedPct < 0) {
    return;
  }
  const int threshold = proto::thresholdPct();

  uint8_t now = 0;
  if (feedPct == 0) {
    now = 2;
  } else if (feedPct <= threshold) {
    now = 1;
  } else if (feedPct <= threshold + FEED_WARN_HYSTERESIS_PCT) {
    // Di zona histeresis: pertahankan status sebelumnya.
    now = (feedWarnLevel == 1) ? 1 : 0;
  }

  if (now == feedWarnLevel) {
    return;
  }
  const bool firstReading = !feedWarnKnown;
  feedWarnLevel = now;
  feedWarnKnown = true;

  if (now == 2) {
    Serial.println("[peringatan] PAKAN HABIS — isi ulang hopper");
  } else if (now == 1) {
    Serial.printf("[peringatan] pakan menipis: %d%% (batas %d%%)\n", feedPct, threshold);
  } else if (!firstReading) {
    Serial.println("[info] level pakan kembali normal");
  }
}

void measurePh() {
  const hw::PhReading r = hw::readPh();
  phValue = r.ph;
  phMv = r.mv;
  phValid = r.valid;
  if (r.valid) {
    Serial.printf("[ph] %d mV -> %.2f pH\n", (int)r.mv, r.ph);
  } else {
    Serial.printf("[ph] tidak valid (%d mV) — cek VCC/GND/AOUT\n", (int)r.mv);
  }
}

void phTick() {
  const uint32_t now = millis();
  if (now - lastPhAt < PH_INTERVAL_MS) {
    return;
  }
  lastPhAt = now;
  measurePh();
}

void measureTds() {
  const hw::TdsReading r = hw::readTds();
  tdsPpm = r.ppm;
  tdsMv = r.mv;
  tdsValid = r.valid;
  if (r.valid) {
    Serial.printf("[tds] %d mV -> %.1f ppm (suhu %.2f C)\n", (int)r.mv, r.ppm,
                  hw::waterTempValid() ? hw::waterTempC() : NAN);
  } else {
    Serial.printf("[tds] tidak valid (%d mV) — cek VCC 3.3-5V/GND/AOUT\n",
                  (int)r.mv);
  }
}

void tempTick() {
  if (!hw::tempTick()) {
    return;
  }
  waterTempValid = hw::waterTempValid();
  waterTempCValue = waterTempValid ? hw::waterTempC() : -1.0f;
  if (waterTempValid) {
    Serial.printf("[temp] %.2f C\n", waterTempCValue);
  } else {
    Serial.println("[temp] DS18B20 tidak valid");
  }
}

void tdsTick() {
  const uint32_t now = millis();
  if (now - lastTdsAt < TDS_INTERVAL_MS) {
    return;
  }
  lastTdsAt = now;
  measureTds();
}

const char *stateString() {
  if (phase != FEED_IDLE) {
    return "feeding";
  }
  if (distanceCm < 0) {
    return "error";
  }
  return "idle";
}

void publishTelemetry() {
  lastTelemetryAt = millis();
  proto::Telemetry frame;
  frame.state = stateString();
  frame.distanceCm = distanceCm;
  frame.feedPct = feedPct;
  frame.phValid = phValid;
  frame.ph = phValue;
  frame.phMv = phMv;
  frame.tdsValid = tdsValid;
  frame.tdsPpm = tdsPpm;
  frame.tdsMv = tdsMv;
  frame.waterTempValid = waterTempValid;
  frame.waterTempC = waterTempCValue;
  proto::publishTelemetry(frame);
}

void onMqttMessage(const char *topic, const uint8_t *payload, unsigned int len) {
  // The embedded broker can deliver retained messages of other topics, so filter.
  if (net::topic("command") != topic) {
    return;
  }
  proto::enqueue(payload, len);
}

bool feedStart(int portions, bool scheduled, const char *feedTime, const char *ackId) {
  if (phase != FEED_IDLE || !hw::stepperReady()) {
    return false;
  }

  jobTotal = constrain(portions, 1, 10);
  jobRemaining = jobTotal;
  jobScheduled = scheduled;
  jobAckPending = (ackId != nullptr && ackId[0] != '\0');

  strncpy(jobAckId, ackId != nullptr ? ackId : "", sizeof(jobAckId) - 1);
  jobAckId[sizeof(jobAckId) - 1] = '\0';
  strncpy(jobFeedTime, feedTime != nullptr ? feedTime : "", sizeof(jobFeedTime) - 1);
  jobFeedTime[sizeof(jobFeedTime) - 1] = '\0';

  hw::stepperOpen();
  phase = FEED_OPENING;
  phaseAt = millis();
  Serial.printf("[feed] %d porsi (%s)\n", jobTotal, scheduled ? "jadwal" : "manual");
  return true;
}

void finishFeed() {
  phase = FEED_IDLE;
  // Level baru berubah: riwayat median sebelum pakan sudah tidak relevan.
  hw::resetDistanceFilter();
  measureDistance();

  if (jobScheduled) {
    // Event first: the platform uses its latest telemetry row as the "before" level.
    proto::publishScheduledFeed(jobTotal, jobFeedTime, distanceCm);
    publishTelemetry();
  } else {
    // Telemetry first so attach_feed_level_after() sees the post-feed level.
    publishTelemetry();
    if (jobAckPending) {
      proto::ack(jobAckId, "ok", String("feeding ") + jobTotal + " portions");
    }
  }
  jobAckPending = false;
}

void feedTick() {
  if (phase == FEED_IDLE) {
    return;
  }
  const uint32_t now = millis();

  switch (phase) {
    case FEED_OPENING:
      if (hw::stepperAtTarget()) {
        phase = FEED_OPEN;
        phaseAt = now;
      }
      break;
    case FEED_OPEN:
      if (now - phaseAt >= PORTION_OPEN_MS) {
        hw::stepperClose();
        phase = FEED_CLOSING;
        phaseAt = now;
      }
      break;
    case FEED_CLOSING:
      if (hw::stepperAtTarget()) {
        phase = FEED_SETTLE;
        phaseAt = now;
      }
      break;
    case FEED_SETTLE:
      if (now - phaseAt >= STEPPER_SETTLE_MS) {
        jobRemaining--;
        if (jobRemaining > 0) {
          phase = FEED_GAP;
          phaseAt = now;
        } else {
          finishFeed();
        }
      }
      break;
    case FEED_GAP:
      if (now - phaseAt >= PORTION_GAP_MS) {
        hw::stepperOpen();
        phase = FEED_OPENING;
        phaseAt = now;
      }
      break;
    default:
      break;
  }
}

void commandTick() {
  proto::Command cmd;
  if (proto::pop(cmd)) {
    handleCommand(cmd);
  }
}

void handleCommand(const proto::Command &cmd) {
  if (strcmp(cmd.type, "stepper_test") == 0) {
    if (cmd.angle != 0 && cmd.angle != STEPPER_OPEN_DEG) {
      proto::ack(cmd.id, "error_bad_payload", "angle must be 0 or 45");
      return;
    }
    if (phase != FEED_IDLE) {
      proto::ack(cmd.id, "error_busy", "feeding in progress");
      return;
    }
    if (!hw::stepperReady()) {
      proto::ack(cmd.id, "error_stepper", "stepper not ready");
      return;
    }
    if (cmd.angle == STEPPER_OPEN_DEG) {
      hw::stepperOpen();
    } else {
      hw::stepperClose();
    }
    Serial.printf("[stepper] test ke %d derajat\n", cmd.angle);
    proto::ack(cmd.id, "ok", String("stepper ") + cmd.angle + " deg");
    return;
  }

  if (strcmp(cmd.type, "manual_feed") == 0) {
    if (phase != FEED_IDLE) {
      proto::ack(cmd.id, "error_busy", "feeding in progress");
      return;
    }
    if (!hw::stepperReady()) {
      proto::ack(cmd.id, "error_stepper", "stepper not ready");
      return;
    }
    if (feedPct == 0) {
      proto::ack(cmd.id, "error_low_level", "hopper empty");
      return;
    }
    feedStart(cmd.portions, false, "", cmd.id);
    return;
  }

  if (strcmp(cmd.type, "set_schedule") == 0) {
    int stored = 0;
    if (proto::storeSchedules(cmd.schedulesJson, stored)) {
      proto::ack(cmd.id, "ok", String("schedules stored: ") + stored);
    } else {
      proto::ack(cmd.id, "error_bad_payload", "schedules invalid");
    }
    return;
  }

  if (strcmp(cmd.type, "set_threshold") == 0) {
    if (cmd.thresholdPct < 0 || cmd.thresholdPct > 100) {
      proto::ack(cmd.id, "error_bad_payload", "threshold_pct missing");
      return;
    }
    proto::setThresholdPct(cmd.thresholdPct);
    proto::ack(cmd.id, "ok", String("threshold ") + cmd.thresholdPct + "%");
    return;
  }

  if (strcmp(cmd.type, "set_rtc") == 0) {
    int y, mo, d, h, mi, s;
    if (!parseIsoLocal(cmd.datetime, y, mo, d, h, mi, s)) {
      proto::ack(cmd.id, "error_bad_payload", "datetime invalid");
      return;
    }
    const bool rtcWritten = hw::clockSet(y, mo, d, h, mi, s);
    proto::ack(cmd.id, "ok", rtcWritten ? "rtc set" : "rtc absent; internal clock");
    return;
  }

  if (strcmp(cmd.type, "get_state") == 0) {
    proto::ack(cmd.id, "ok", stateSnapshotJson());
    return;
  }

  proto::ack(cmd.id, "error_unknown_type", cmd.type);
}

String stateSnapshotJson() {
  JsonDocument doc;
  doc["state"] = stateString();
  if (distanceCm >= 0) {
    doc["distance_cm"] = roundf(distanceCm * 10.0f) / 10.0f;
  }
  if (feedPct >= 0) {
    doc["feed_level_pct"] = feedPct;
  }
  if (phValid) {
    doc["ph"] = roundf(phValue * 100.0f) / 100.0f;
    doc["ph_mv"] = (int)roundf(phMv);
  }
  if (tdsValid) {
    doc["tds_ppm"] = roundf(tdsPpm * 10.0f) / 10.0f;
    doc["tds_mv"] = (int)roundf(tdsMv);
  }
  if (waterTempValid) {
    doc["water_temp_c"] = roundf(waterTempCValue * 100.0f) / 100.0f;
  }
  if (hw::clockValid()) {
    doc["rtc"] = hw::clockIso();
  }
  doc["threshold"] = proto::thresholdPct();
  doc["schedules"] = proto::scheduleCount();
  doc["rssi"] = net::rssi();
  doc["fw"] = FW_VERSION;
  doc["reset_reason"] = bootResetReason;

  String out;
  serializeJson(doc, out);
  return out;
}

void sensorTick() {
  const uint32_t now = millis();
  if (now - lastSensorAt < SENSOR_INTERVAL_MS) {
    return;
  }
  // Saat gate bergerak, arus motor stepper menarik tegangan 5 V turun, dan
  // echo ultrasonik ikut kacau. Ukur hanya saat idle; finishFeed() tetap
  // mengukur sekali setelah motor benar-benar diam.
  if (phase != FEED_IDLE) {
    return;
  }
  lastSensorAt = now;
  measureDistance();
}

void scheduleTick() {
  const uint32_t now = millis();
  if (now - lastSecondAt < 1000) {
    return;
  }
  lastSecondAt = now;
  if (!hw::clockValid()) {
    return;
  }

  int y, mo, d, h, mi, s;
  hw::clockNow(y, mo, d, h, mi, s);
  const uint32_t dateKey = static_cast<uint32_t>(y) * 10000UL +
                           static_cast<uint32_t>(mo) * 100UL +
                           static_cast<uint32_t>(d);

  for (int i = 0; i < proto::scheduleCount(); i++) {
    const proto::Schedule &entry = proto::scheduleList()[i];

    int sh, sm, ss;
    if (!parseHhMmSs(entry.feedTime, sh, sm, ss)) {
      continue;
    }
    if (h != sh || mi != sm || s >= SCHEDULE_WINDOW_SEC) {
      continue;
    }
    if (proto::wasFired(dateKey, i)) {
      continue;
    }
    if (phase != FEED_IDLE) {
      continue;  // retry next second, still inside the 60 s window
    }
    if (!hw::stepperReady()) {
      proto::markFired(dateKey, i);
      Serial.println("[sched] stepper tidak siap — jadwal dilewati");
      continue;
    }
    if (feedPct == 0) {
      proto::markFired(dateKey, i);
      Serial.println("[sched] pakan habis — jadwal dilewati");
      continue;
    }
    if (feedStart(entry.portions, true, entry.feedTime, nullptr)) {
      proto::markFired(dateKey, i);
    }
  }
}

void telemetryTick() {
  const uint32_t now = millis();
  if (now - lastTelemetryAt < TELEMETRY_INTERVAL_MS) {
    return;
  }
  publishTelemetry();
}

void displayTick() {
  const uint32_t now = millis();
  if (now - lastDisplayAt < DISPLAY_INTERVAL_MS) {
    return;
  }
  lastDisplayAt = now;

  hw::DisplayData data;
  data.distanceCm = distanceCm;
  data.feedPct = feedPct;
  data.feedWarnLevel = feedWarnLevel;
  data.wifiOk = net::wifiConnected();
  data.mqttOk = net::connected();
  data.clockValid = hw::clockValid();
  hw::displayTick(data, now);
}

void ntpStart() {
  configTime(0, 0, NTP_SERVER);
  ntpRequested = true;
  ntpSynced = false;
  Serial.printf("[ntp] meminta waktu dari %s (UTC%+d)\n", NTP_SERVER,
                NTP_UTC_OFFSET_SEC / 3600);
}

void ntpTick() {
  if (!ntpRequested || ntpSynced) {
    return;
  }
  const time_t utc = time(nullptr);
  if (utc < static_cast<time_t>(NTP_MIN_VALID_EPOCH)) {
    return;
  }

  const time_t local = utc + NTP_UTC_OFFSET_SEC;
  struct tm parts;
  gmtime_r(&local, &parts);

  const int y = parts.tm_year + 1900;
  const int mo = parts.tm_mon + 1;
  const int d = parts.tm_mday;
  const int h = parts.tm_hour;
  const int mi = parts.tm_min;
  const int s = parts.tm_sec;

  // DS3231 keeps local wall-clock time, same as the dashboard's set_rtc.
  hw::clockSet(y, mo, d, h, mi, s);
  ntpSynced = true;

  char stamp[20];
  snprintf(stamp, sizeof(stamp), "%04d-%02d-%02d %02d:%02d:%02d", y, mo, d, h, mi, s);
  Serial.printf("[ntp] waktu tersinkron: %s %s -> RTC\n", stamp, DISPLAY_TZ);

  char line[17];
  snprintf(line, sizeof(line), "%02d:%02d:%02d", h, mi, s);
  hw::displaySplashHold("NTP -> RTC", line, millis(), 4000);
}

const char *resetReasonText(esp_reset_reason_t reason) {
  switch (reason) {
    case ESP_RST_POWERON:
      return "poweron";
    case ESP_RST_EXT:
      return "external";
    case ESP_RST_SW:
      return "software";
    case ESP_RST_PANIC:
      return "panic";
    case ESP_RST_INT_WDT:
      return "int_wdt";
    case ESP_RST_TASK_WDT:
      return "task_wdt";
    case ESP_RST_WDT:
      return "wdt";
    case ESP_RST_DEEPSLEEP:
      return "deepsleep";
    case ESP_RST_BROWNOUT:
      return "brownout";
    case ESP_RST_SDIO:
      return "sdio";
    case ESP_RST_USB:
      return "usb";
    case ESP_RST_JTAG:
      return "jtag";
    case ESP_RST_EFUSE:
      return "efuse";
    case ESP_RST_PWR_GLITCH:
      return "power_glitch";
    case ESP_RST_CPU_LOCKUP:
      return "cpu_lockup";
    default:
      return "unknown";
  }
}

// Register the loop task with the task watchdog so a hang panic-resets the
// board. idle_core_mask 1 keeps CPU0 idle-task monitoring; CPU1 is unused.
void enableLoopWatchdog() {
  esp_task_wdt_config_t config = {
      .timeout_ms = LOOP_WDT_TIMEOUT_MS,
      .idle_core_mask = 1,
      .trigger_panic = true,
  };
  esp_err_t err = esp_task_wdt_reconfigure(&config);
  if (err == ESP_ERR_INVALID_STATE) {
    // TWDT not initialized yet: initialize it with our configuration instead.
    err = esp_task_wdt_init(&config);
  }
  if (err != ESP_OK) {
    Serial.printf("[wdt] enable failed: %s\n", esp_err_to_name(err));
    return;
  }
  enableLoopWDT();
  Serial.printf("[wdt] loop watchdog enabled (%lu ms, panic reset)\n",
                static_cast<unsigned long>(LOOP_WDT_TIMEOUT_MS));
}

}  // namespace

void setup() {
  Serial.begin(SERIAL_BAUD);
  delay(300);
  Serial.printf("\n[feeder] fw %s\n", FW_VERSION);

  const esp_reset_reason_t reason = esp_reset_reason();
  bootResetReason = resetReasonText(reason);
  Serial.printf("[boot] reset reason: %s (%d)\n", bootResetReason,
                static_cast<int>(reason));
  enableLoopWatchdog();

  hw::begin();
  measurePh();
  measureTds();
  if (hw::clockValid()) {
    Serial.printf("[rtc] waktu boot dari RTC: %s\n", hw::clockIso().c_str());
  } else {
    Serial.println("[rtc] jam belum valid — menunggu NTP");
  }
  proto::begin();
  net::begin(onMqttMessage);
  hw::displaySplashHold(net::deviceId().c_str(),
                        hw::clockValid() ? hw::clockTime().c_str() : "starting...",
                        millis(), 3000);
  measureDistance();
}

void loop() {
  net::tick();

  if (net::connected() && !wasMqttConnected) {
    if (!bootEventSent && proto::publishBoot(bootResetReason)) {
      bootEventSent = true;
    }
    publishTelemetry();
    Serial.println("[mqtt] siap — telemetry awal terkirim");
  }
  wasMqttConnected = net::connected();

  if (net::wifiConnected() && !wasWifiConnected) {
    Serial.printf("[wifi] terhubung, rssi %d dBm\n", net::rssi());
    ntpStart();
  }
  wasWifiConnected = net::wifiConnected();

  commandTick();
  ntpTick();
  hw::stepperTick();
  feedTick();
  sensorTick();
  tempTick();
  phTick();
  tdsTick();
  scheduleTick();
  telemetryTick();
  displayTick();
}
