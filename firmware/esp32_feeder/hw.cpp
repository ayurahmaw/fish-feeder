#include "hw.h"

#include <LiquidCrystal_I2C.h>
#include <OneWire.h>
#include <RTClib.h>
#include <Wire.h>

#include "config.h"

namespace hw {

namespace {

const uint8_t STEPPER_PINS[4] = {PIN_STEPPER_IN1, PIN_STEPPER_IN2,
                                 PIN_STEPPER_IN3, PIN_STEPPER_IN4};
// Bit i = IN(i+1). Full-step dua koil: 1100, 0110, 0011, 1001.
const uint8_t STEPPER_SEQ[4] = {0x03, 0x06, 0x0C, 0x09};
bool stepperIsReady = false;
int stepperPos = 0;
int stepperTarget = 0;
uint8_t stepperPhase = 0;
bool stepperEnergized = false;
uint32_t stepperLastStepMs = 0;

RTC_DS3231 rtc;
bool rtcPresent = false;
bool rtcReady = false;

LiquidCrystal_I2C *lcd = nullptr;
bool lcdReady = false;

bool ramClockSet = false;
int64_t ramEpoch = 0;
uint32_t ramBaseMs = 0;

uint8_t page = 0;
uint32_t pageAt = 0;
uint8_t page2 = 0;  // halaman baris 2, terpisah dari baris 1
uint32_t page2At = 0;
const char *lastWarning = nullptr;  // deteksi peringatan baru vs lanjutan
uint32_t splashUntil = 0;

// Riwayat ping untuk median berjalan, diisi satu sampel per siklus sensor.
float history[SENSOR_SAMPLES];
int stored = 0;
int next = 0;

// Riwayat tegangan pH (mV) untuk median berjalan.
float phHistory[PH_SAMPLES];
int phStored = 0;
int phNext = 0;

// Riwayat tegangan TDS di pin ADC (mV) untuk median berjalan.
float tdsHistory[TDS_SAMPLES];
int tdsStored = 0;
int tdsNext = 0;

// DS18B20 suhu air pada GPIO4 (1-Wire, pull-up eksternal ke 3V3).
OneWire waterTempWire(PIN_WATER_TEMP);
bool tempPresent = false;
bool tempValidFlag = false;
float tempC = -1.0f;
uint8_t tempAddr[8] = {0};
bool tempConverting = false;
uint32_t tempRequestAt = 0;
uint32_t tempConvertAt = 0;
bool tempFailLogged = false;

int64_t daysFromCivil(int y, unsigned m, unsigned d) {
  y -= m <= 2;
  const int64_t era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = static_cast<unsigned>(y - era * 400);
  const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return era * 146097 + static_cast<int64_t>(doe) - 719468;
}

int64_t toEpoch(int y, int mo, int d, int h, int mi, int s) {
  return daysFromCivil(y, static_cast<unsigned>(mo), static_cast<unsigned>(d)) * 86400 +
         h * 3600 + mi * 60 + s;
}

void fromEpoch(int64_t t, int &y, int &mo, int &d, int &h, int &mi, int &s) {
  int64_t days = t / 86400;
  int64_t rem = t % 86400;
  if (rem < 0) {
    rem += 86400;
    days -= 1;
  }

  const int64_t z = days + 719468;
  const int64_t era = (z >= 0 ? z : z - 146096) / 146097;
  const unsigned doe = static_cast<unsigned>(z - era * 146097);
  const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  const int64_t yy = static_cast<int64_t>(yoe) + era * 400;
  const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
  const unsigned mp = (5 * doy + 2) / 153;
  const unsigned dd = doy - (153 * mp + 2) / 5 + 1;
  const unsigned mm = mp + (mp < 10 ? 3 : -9);

  y = static_cast<int>(yy + (mm <= 2));
  mo = static_cast<int>(mm);
  d = static_cast<int>(dd);
  h = static_cast<int>(rem / 3600);
  mi = static_cast<int>((rem % 3600) / 60);
  s = static_cast<int>(rem % 60);
}

float readOnce() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(3);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  const unsigned long us = pulseIn(PIN_ECHO, HIGH, 30000UL);
  if (us == 0) {
    return -1;
  }
  const float cm = us / 58.0f;
  if (cm < 2.0f || cm > MAX_DISTANCE_CM) {
    return -1;
  }
  return cm;
}

// Kalibrasi tiga titik: segmen asam (B-A) untuk mV >= mV_A dan segmen basa
// (C-A) untuk mV < mV_A. Titik A (pH 6,86) adalah batas kedua segmen.
// DS18B20 mengoreksi kemiringan Nernst terhadap suhu kalibrasi (25 C) di
// sekitar titik isopotensial pH 7; tanpa suhu valid, hasil kalibrasi mentah.
float phFromMv(float mv) {
  const bool acidSide = mv >= PH_CAL_MV_A;
  const float spanMv =
      acidSide ? PH_CAL_MV_A - PH_CAL_MV_B : PH_CAL_MV_C - PH_CAL_MV_A;
  if (fabsf(spanMv) < 1.0f) {
    return -1.0f;
  }
  const float spanPh =
      acidSide ? PH_CAL_PH_A - PH_CAL_PH_B : PH_CAL_PH_C - PH_CAL_PH_A;
  float ph = PH_CAL_PH_A + (mv - PH_CAL_MV_A) * spanPh / spanMv;
  if (tempValidFlag) {
    const float ratio = (273.15f + PH_CAL_TEMP_C) / (273.15f + tempC);
    ph = PH_ISO_PH + (ph - PH_ISO_PH) * ratio;
  }
  if (ph < PH_VALID_MIN || ph > PH_VALID_MAX) {
    return -1.0f;
  }
  return ph;
}

// Formula pabrikan pada 25 C:
// V = mV/1000; raw = (133.42*V^3 - 255.86*V^2 + 857.39*V) * 0.5.
// DS18B20 mengoreksi suhu: deviasi di atas titik nol (raw - A) diskalakan
// dari suhu kalibrasi 27 C ke 25 C dengan koefisien 2%/C. Tanpa suhu valid,
// raw dipakai apa adanya (perilaku kalibrasi 27 C).
// Kalibrasi 2 titik linier raw -> ppm (TDS_CAL_* di config.h),
// lalu hasil di-clamp ke rentang valid 0..1000 ppm.
float tdsFromMv(float mv) {
  const float v = mv / 1000.0f;
  const float raw = (133.42f * v * v * v - 255.86f * v * v + 857.39f * v) * 0.5f;
  float rawScaled = raw;
  if (tempValidFlag) {
    const float calFactor = 1.0f + TDS_TEMP_COEFF * (TDS_TEMP_CAL_C - 25.0f);
    const float nowFactor = 1.0f + TDS_TEMP_COEFF * (tempC - 25.0f);
    rawScaled =
        TDS_CAL_RAW_A + (raw - TDS_CAL_RAW_A) * calFactor / nowFactor;
  }
  const float slope = (TDS_CAL_PPM_B - TDS_CAL_PPM_A) /
                      (TDS_CAL_RAW_B - TDS_CAL_RAW_A);
  float ppm = TDS_CAL_PPM_A;
  if (rawScaled > TDS_CAL_RAW_A) {
    ppm = TDS_CAL_PPM_A + (rawScaled - TDS_CAL_RAW_A) * slope;
  }
  if (ppm < TDS_VALID_MIN_PPM) {
    ppm = TDS_VALID_MIN_PPM;
  }
  if (ppm > TDS_VALID_MAX_PPM) {
    ppm = TDS_VALID_MAX_PPM;
  }
  return ppm;
}

String pad16(const String &text) {
  String out = text.substring(0, 16);
  while (out.length() < 16) {
    out += ' ';
  }
  return out;
}

void drawLine(uint8_t row, const String &text) {
  if (lcd == nullptr) {
    return;
  }
  // Redraw every tick: an I2C glitch (motor current spike) corrupts the
  // display until the next write, so the text must not be cached.
  lcd->setCursor(0, row);
  lcd->print(pad16(text));
}

void stepperWritePhase(uint8_t phase) {
  const uint8_t mask = STEPPER_SEQ[phase % 4];
  for (uint8_t i = 0; i < 4; i++) {
    digitalWrite(STEPPER_PINS[i], (mask >> i) & 0x01);
  }
}

void stepperRelease() {
  for (uint8_t i = 0; i < 4; i++) {
    digitalWrite(STEPPER_PINS[i], LOW);
  }
  stepperEnergized = false;
}

void detectI2c() {
  Serial.println("[i2c] scan bus:");
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("[i2c]   0x%02X\n", addr);
    }
  }
}

}  // namespace

void begin() {
  Wire.begin(PIN_SDA, PIN_SCL);
  detectI2c();

  analogReadResolution(12);
#ifdef ADC_ATTEN_DB_12
  analogSetAttenuation(ADC_ATTEN_DB_12);  // core 3.x, ~0-3,3 V
#else
  analogSetAttenuation(ADC_11db);  // core 2.x
#endif
  pinMode(PIN_PH_ADC, INPUT);
  analogReadMilliVolts(PIN_PH_ADC);  // buang sampel pertama setelah set atenuasi
  Serial.printf("[ph] ADC siap di GPIO%d\n", PIN_PH_ADC);

  pinMode(PIN_TDS_ADC, INPUT);
  analogReadMilliVolts(PIN_TDS_ADC);
  Serial.printf("[tds] ADC siap di GPIO%d\n", PIN_TDS_ADC);

  pinMode(PIN_WATER_TEMP, INPUT_PULLUP);
  waterTempWire.reset_search();
  if (waterTempWire.search(tempAddr) &&
      OneWire::crc8(tempAddr, 7) == tempAddr[7]) {
    tempPresent = true;
    Serial.printf("[temp] DS18B20 siap di GPIO%d ROM:", PIN_WATER_TEMP);
    for (uint8_t i = 0; i < 8; i++) {
      Serial.printf(" %02X", tempAddr[i]);
    }
    Serial.println();
    waterTempWire.reset();
    waterTempWire.select(tempAddr);
    waterTempWire.write(0x44);
    tempConverting = true;
    tempRequestAt = millis();
    tempConvertAt = tempRequestAt;
  } else {
    Serial.printf("[temp] DS18B20 tidak terdeteksi di GPIO%d — kompensasi suhu nonaktif\n",
                  PIN_WATER_TEMP);
  }

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  digitalWrite(PIN_TRIG, LOW);

  for (uint8_t i = 0; i < 4; i++) {
    pinMode(STEPPER_PINS[i], OUTPUT);
    digitalWrite(STEPPER_PINS[i], LOW);
  }
  stepperIsReady = true;
  stepperPos = 0;
  stepperTarget = 0;
  stepperPhase = 0;
  stepperEnergized = false;
  Serial.println("[stepper] siap (IN1=GPIO25 IN2=GPIO26 IN3=GPIO27 IN4=GPIO32)");

  rtcPresent = rtc.begin();
  if (!rtcPresent) {
    Serial.println("[rtc] DS3231 tidak terdeteksi — memakai jam internal");
  } else if (rtc.lostPower()) {
    Serial.println("[rtc] lost power — jam belum valid, kirim set_rtc dari dashboard");
  } else {
    rtcReady = true;
    Serial.println("[rtc] DS3231 siap");
  }

  Wire.beginTransmission(I2C_ADDR_LCD);
  if (Wire.endTransmission() == 0) {
    lcd = new LiquidCrystal_I2C(I2C_ADDR_LCD, 16, 2);
  } else {
    Wire.beginTransmission(I2C_ADDR_LCD_ALT);
    if (Wire.endTransmission() == 0) {
      lcd = new LiquidCrystal_I2C(I2C_ADDR_LCD_ALT, 16, 2);
    }
  }
  if (lcd != nullptr) {
    lcd->init();
    lcd->backlight();
    lcd->clear();
    lcdReady = true;
    Serial.println("[lcd] LCD1602 siap");
  } else {
    Serial.println("[lcd] LCD1602 tidak terdeteksi");
  }
}

bool stepperReady() { return stepperIsReady; }

void stepperMoveTo(int targetSteps) {
  if (targetSteps < 0) {
    targetSteps = 0;
  }
  if (targetSteps > STEPPER_OPEN_STEPS) {
    targetSteps = STEPPER_OPEN_STEPS;
  }
  const bool wasMoving = stepperPos != stepperTarget;
  stepperTarget = targetSteps;
  if (stepperPos == stepperTarget) {
    stepperRelease();
    return;
  }
  if (!wasMoving) {
    // Langkah pertama jatuh 2 ms setelah perintah: 256 langkah = 512 ms.
    stepperLastStepMs = millis();
  }
}

void stepperOpen() { stepperMoveTo(STEPPER_OPEN_STEPS); }

void stepperClose() { stepperMoveTo(0); }

bool stepperAtTarget() { return stepperPos == stepperTarget; }

void stepperTick() {
  if (!stepperIsReady || stepperPos == stepperTarget) {
    if (stepperEnergized) {
      stepperRelease();
    }
    return;
  }
  const uint32_t now = millis();
  if (now - stepperLastStepMs < STEPPER_STEP_MS) {
    return;
  }
  if (stepperTarget > stepperPos) {
    stepperPos++;
    stepperPhase = (stepperPhase + 1) & 0x03;
  } else {
    stepperPos--;
    stepperPhase = (stepperPhase + 3) & 0x03;
  }
  stepperWritePhase(stepperPhase);
  stepperEnergized = true;
  stepperLastStepMs = now;
  if (stepperPos == stepperTarget) {
    stepperRelease();
  }
}

float readDistanceCm() {
  const float cm = readOnce();
  if (cm < 0) {
    // Satu ping gagal bukan alasan membuang riwayat; pakai nilai terakhir.
    if (stored == 0) {
      return -1.0f;
    }
    return history[(next + SENSOR_SAMPLES - 1) % SENSOR_SAMPLES];
  }

  history[next] = cm;
  next = (next + 1) % SENSOR_SAMPLES;
  if (stored < SENSOR_SAMPLES) {
    stored++;
  }

  // Median berjalan: satu bacaan liar tidak menggeser hasil, tanpa perlu
  // beberapa ping beruntun dalam satu panggilan (yang akan memblokir loop).
  float sorted[SENSOR_SAMPLES];
  for (int i = 0; i < stored; i++) {
    sorted[i] = history[i];
  }
  for (int i = 0; i < stored - 1; i++) {
    int smallest = i;
    for (int j = i + 1; j < stored; j++) {
      if (sorted[j] < sorted[smallest]) {
        smallest = j;
      }
    }
    if (smallest != i) {
      const float t = sorted[i];
      sorted[i] = sorted[smallest];
      sorted[smallest] = t;
    }
  }
  return sorted[stored / 2];
}

void resetDistanceFilter() {
  // Setelah pemberian pakan level berubah mendadak; tanpa reset, median
  // berjalan masih menahan nilai sebelum pakan selama satu jendela penuh.
  stored = 0;
  next = 0;
}

PhReading readPh() {
  PhReading out;
  out.valid = false;
  out.ph = -1.0f;
  out.mv = static_cast<float>(analogReadMilliVolts(PIN_PH_ADC));

  // Di luar rentang = board/probe lepas. Jangan pakai nilai lama: kondisi
  // probe harus terlihat sebagai error, bukan angka pH yang menyesatkan.
  if (out.mv < PH_ADC_MIN_MV || out.mv > PH_ADC_MAX_MV) {
    return out;
  }

  phHistory[phNext] = out.mv;
  phNext = (phNext + 1) % PH_SAMPLES;
  if (phStored < PH_SAMPLES) {
    phStored++;
  }

  // Median berjalan, pola sama dengan readDistanceCm().
  float sorted[PH_SAMPLES];
  for (int i = 0; i < phStored; i++) {
    sorted[i] = phHistory[i];
  }
  for (int i = 0; i < phStored - 1; i++) {
    int smallest = i;
    for (int j = i + 1; j < phStored; j++) {
      if (sorted[j] < sorted[smallest]) {
        smallest = j;
      }
    }
    if (smallest != i) {
      const float t = sorted[i];
      sorted[i] = sorted[smallest];
      sorted[smallest] = t;
    }
  }

  out.mv = sorted[phStored / 2];
  out.ph = phFromMv(out.mv);
  out.valid = out.ph >= 0.0f;
  return out;
}

void resetPhFilter() {
  phStored = 0;
  phNext = 0;
}

TdsReading readTds() {
  TdsReading out;
  out.valid = false;
  out.ppm = -1.0f;
  // AOUT 0-2,3 V masuk langsung ke GPIO35, tanpa pembagi.
  const float pinMv = static_cast<float>(analogReadMilliVolts(PIN_TDS_ADC));
  out.mv = pinMv;

  // Di luar rentang = sensor tidak terpasang, kabel lepas, atau wiring fault.
  // Kosongkan riwayat median supaya sampel lama tidak muncul lagi setelah
  // sensor tersambung kembali.
  if (pinMv < TDS_ADC_MIN_MV || pinMv > TDS_ADC_MAX_MV) {
    resetTdsFilter();
    return out;
  }

  tdsHistory[tdsNext] = pinMv;
  tdsNext = (tdsNext + 1) % TDS_SAMPLES;
  if (tdsStored < TDS_SAMPLES) {
    tdsStored++;
  }

  // Median berjalan, pola sama dengan readPh().
  float sorted[TDS_SAMPLES];
  for (int i = 0; i < tdsStored; i++) {
    sorted[i] = tdsHistory[i];
  }
  for (int i = 0; i < tdsStored - 1; i++) {
    int smallest = i;
    for (int j = i + 1; j < tdsStored; j++) {
      if (sorted[j] < sorted[smallest]) {
        smallest = j;
      }
    }
    if (smallest != i) {
      const float t = sorted[i];
      sorted[i] = sorted[smallest];
      sorted[smallest] = t;
    }
  }

  out.mv = sorted[tdsStored / 2];
  out.ppm = tdsFromMv(out.mv);
  // Lolos cek rentang pin dan ppm sudah di-clamp -> pembacaan valid.
  out.valid = true;
  return out;
}

void resetTdsFilter() {
  tdsStored = 0;
  tdsNext = 0;
}

bool tempTick() {
  if (!tempPresent) {
    return false;
  }
  const uint32_t now = millis();
  if (!tempConverting) {
    if (now - tempRequestAt < WATER_TEMP_INTERVAL_MS) {
      return false;
    }
    waterTempWire.reset();
    waterTempWire.select(tempAddr);
    waterTempWire.write(0x44);
    tempConverting = true;
    tempRequestAt = now;
    tempConvertAt = now;
    return false;
  }
  if (now - tempConvertAt < WATER_TEMP_CONVERSION_MS) {
    return false;
  }
  waterTempWire.reset();
  waterTempWire.select(tempAddr);
  waterTempWire.write(0xBE);
  uint8_t sp[9];
  for (uint8_t i = 0; i < 9; i++) {
    sp[i] = waterTempWire.read();
  }
  tempConverting = false;

  const bool crcOk = OneWire::crc8(sp, 8) == sp[8];
  const int16_t raw = static_cast<int16_t>((sp[1] << 8) | sp[0]);
  const float value = raw / 16.0f;
  if (crcOk && value >= WATER_TEMP_VALID_MIN_C &&
      value <= WATER_TEMP_VALID_MAX_C) {
    tempC = value;
    tempValidFlag = true;
    tempFailLogged = false;
  } else {
    tempValidFlag = false;
    if (!tempFailLogged) {
      Serial.printf("[temp] DS18B20 tidak valid (crc=%s raw=%d)\n",
                    crcOk ? "ok" : "BAD", static_cast<int>(raw));
      tempFailLogged = true;
    }
  }
  return true;
}

bool waterTempValid() { return tempValidFlag; }
float waterTempC() { return tempC; }

bool clockValid() { return rtcReady || ramClockSet; }

void clockNow(int &y, int &mo, int &d, int &h, int &mi, int &s) {
  if (rtcReady) {
    const DateTime now = rtc.now();
    y = now.year();
    mo = now.month();
    d = now.day();
    h = now.hour();
    mi = now.minute();
    s = now.second();
    return;
  }
  if (!ramClockSet) {
    y = mo = d = h = mi = s = 0;
    return;
  }
  const int64_t elapsed = static_cast<int64_t>((millis() - ramBaseMs) / 1000UL);
  fromEpoch(ramEpoch + elapsed, y, mo, d, h, mi, s);
}

bool clockSet(int y, int mo, int d, int h, int mi, int s) {
  ramEpoch = toEpoch(y, mo, d, h, mi, s);
  ramBaseMs = millis();
  ramClockSet = true;

  if (!rtcPresent) {
    return false;
  }
  rtc.adjust(DateTime(y, mo, d, h, mi, s));
  rtcReady = true;
  return true;
}

String clockIso() {
  if (!clockValid()) {
    return "";
  }
  int y, mo, d, h, mi, s;
  clockNow(y, mo, d, h, mi, s);
  char buf[20];
  snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d", y, mo, d, h, mi, s);
  return String(buf);
}

String clockDate() {
  if (!clockValid()) {
    return "--/--";
  }
  int y, mo, d, h, mi, s;
  clockNow(y, mo, d, h, mi, s);
  char buf[6];
  snprintf(buf, sizeof(buf), "%02d/%02d", d, mo);
  return String(buf);
}

String clockTime() {
  if (!clockValid()) {
    return "--:--:--";
  }
  int y, mo, d, h, mi, s;
  clockNow(y, mo, d, h, mi, s);
  char buf[9];
  snprintf(buf, sizeof(buf), "%02d:%02d:%02d", h, mi, s);
  return String(buf);
}

void displaySplash(const char *line1, const char *line2) {
  if (!lcdReady) {
    return;
  }
  lcd->clear();
  drawLine(0, line1);
  drawLine(1, line2);
}

void displaySplashHold(const char *line1, const char *line2, uint32_t nowMs, uint32_t holdMs) {
  displaySplash(line1, line2);
  splashUntil = nowMs + holdMs;
}

static String clockLine() {
  if (!clockValid()) {
    return "jam belum di-set";
  }
  const String time = clockTime();
  return clockDate() + " " + time.substring(0, 5) + " " + DISPLAY_TZ;
}

// Peringatan level pakan. Kategorinya sudah dihitung pemanggil (termasuk
// histeresis), jadi di sini hanya menerjemahkan ke teks.
static const char *feedWarning(const DisplayData &data) {
  if (data.feedPct < 0) {
    return nullptr;  // tidak diketahui, jangan menebak
  }
  if (data.feedWarnLevel == 2) {
    return "Pakan Habis!";
  }
  if (data.feedWarnLevel == 1) {
    return "Pakan Menipis!";
  }
  return nullptr;
}

static const char *errorName(const DisplayData &data) {
  if (data.distanceCm < 0) {
    return "Sensor";
  }
  if (!stepperReady()) {
    return "Stepper";
  }
  if (!data.wifiOk) {
    return "WiFi";
  }
  if (!data.mqttOk) {
    return "MQTT";
  }
  if (!data.clockValid) {
    return "RTC";
  }
  return nullptr;
}

void displayTick(const DisplayData &data, uint32_t nowMs) {
  if (!lcdReady) {
    return;
  }

  if (splashUntil != 0) {
    if (nowMs < splashUntil) {
      return;
    }
    splashUntil = 0;
  }

  const char *error = errorName(data);
  String first;
  if (error != nullptr) {
    // Alternate the clock with the active error so both stay visible.
    if (nowMs - pageAt >= DISPLAY_PAGE_MS) {
      page = (page + 1) % 2;
      pageAt = nowMs;
    }
    first = page == 0 ? clockLine() : String("Error: ") + error;
  } else {
    page = 0;
    pageAt = nowMs;
    first = clockLine();
  }

  // Baris 2: "Sisa Pakan: N%". Di bawah ambang, isinya bergantian dengan
  // pesan peringatan supaya persentase tetap terbaca.
  String second = "Sisa Pakan:";
  second += data.feedPct >= 0 ? String(data.feedPct) : String("--");
  second += "%";

  if (const char *warning = feedWarning(data)) {
    // Saat peringatan baru muncul, tampilkan lebih dulu baru bergantian;
    // menunggu giliran berarti pengguna melihat angka selama 4 detik penuh.
    if (warning != lastWarning) {
      page2 = 1;
      page2At = nowMs;
    } else if (nowMs - page2At >= DISPLAY_PAGE_MS) {
      page2 = (page2 + 1) % 2;
      page2At = nowMs;
    }
    lastWarning = warning;
    if (page2 == 1) {
      second = warning;
    }
  } else {
    page2 = 0;
    page2At = nowMs;
    lastWarning = nullptr;
  }

  drawLine(0, first);
  drawLine(1, second);
}

}  // namespace hw
