#pragma once

// ===========================================================================
// Identity
// ===========================================================================
#define FW_VERSION "1.0.0"

// Device id = devices.device_code in the platform database.
//
// Left empty, it is derived from the chip's factory MAC, e.g. `feeder-64008c`
// (last 3 bytes of the STA MAC). Unique per board, survives reflashing, and is
// also what the platform shows in its device picker.
//
// Set an explicit value (e.g. "feeder01") to keep the seeded device row instead.
#define DEVICE_ID_OVERRIDE ""
#define DEVICE_ID_PREFIX "feeder"

// ===========================================================================
// Network
// ===========================================================================
// WIFI_SSID, WIFI_PASS and MQTT_HOST live in secrets.h — that file is
// gitignored so credentials never reach the repository. Copy
// secrets.h.example to secrets.h and fill it in.
#if __has_include("secrets.h")
#include "secrets.h"
#endif

#ifndef WIFI_SSID
#define WIFI_SSID ""
#define WIFI_PASS ""
#endif
#ifndef MQTT_HOST
#define MQTT_HOST "127.0.0.1"
#endif

// Optional auth/TLS — override these in secrets.h for a protected broker.
#ifndef MQTT_PORT
#define MQTT_PORT 1883
#endif
#ifndef MQTT_USE_TLS
#define MQTT_USE_TLS 0
#endif
#ifndef MQTT_USER
#define MQTT_USER ""
#endif
#ifndef MQTT_PASS
#define MQTT_PASS ""
#endif

// Unique topic namespace so a public broker is not shared with other projects.
#define TOPIC_PREFIX "feeder-ayurahmaw"

// Keep blocking MQTT calls below LOOP_WDT_TIMEOUT_MS so a slow broker or TLS
// handshake cannot trip the loop watchdog.
#define MQTT_SOCKET_TIMEOUT_SEC 5
#define MQTT_TLS_HANDSHAKE_TIMEOUT_SEC 10

// ===========================================================================
// Pins — ESP32-WROOM-32 DevKit V1 (30-pin)
// ===========================================================================
// Stepper driver ULN2003A IN1..IN4. GPIO13 dibebaskan/tidak dipakai.
#define PIN_STEPPER_IN1 25
#define PIN_STEPPER_IN2 26
#define PIN_STEPPER_IN3 27
#define PIN_STEPPER_IN4 32
#define PIN_TRIG 5
#define PIN_ECHO 18
#define PIN_SDA 21
#define PIN_SCL 22

// Sensor kualitas air memakai ADC1: ADC2 tidak bisa dipakai saat WiFi aktif.
// Keduanya input-only, jadi hanya untuk AOUT sensor.
#define PIN_PH_ADC 34
#define PIN_TDS_ADC 35

// DS18B20 1-Wire suhu air: VDD 3V3, GND, DQ GPIO4 dengan pull-up 4.7k (5k
// dari dua 10k paralel) ke 3V3. Jangan beri VDD/pull-up 5 V — GPIO ESP32
// tidak 5 V tolerant.
#define PIN_WATER_TEMP 4
#define WATER_TEMP_INTERVAL_MS 3000UL
#define WATER_TEMP_CONVERSION_MS 800UL
#define WATER_TEMP_VALID_MIN_C 0.0f
#define WATER_TEMP_VALID_MAX_C 55.0f

// ===========================================================================
// Stepper gate — 28BYJ-48 5VDC + ULN2003A Darlington driver
// ===========================================================================
// 4-phase unipolar, 5-wire (red common +5V, 4 coil leads ke OUT1..OUT4),
// gearbox internal 1:64 -> 2048 full steps/rev. Full-step dua koil, urutan
// IN1..IN4 = 1100, 0110, 0011, 1001. 256 langkah = 45 derajat buka.
#define STEPPER_STEPS_PER_REV 2048
#define STEPPER_OPEN_STEPS 256
#define STEPPER_OPEN_DEG 45
#define STEPPER_STEP_MS 2
#define STEPPER_SETTLE_MS 300
#define PORTION_OPEN_MS 1000
#define PORTION_GAP_MS 200

// ===========================================================================
// Hopper calibration — keep in sync with the devices table
// ===========================================================================
#define HOPPER_FULL_CM 3.0f
#define HOPPER_EMPTY_CM 17.0f
#define MAX_DISTANCE_CM 40.0f

// Jumlah sampel untuk median berjalan. Satu ping diambil tiap siklus sensor,
// jadi jendela ini juga menentukan lama perataan: 5 x 2000 ms = 10 detik.
// Ganjil supaya selalu ada nilai tengah.
#define SENSOR_SAMPLES 5

// ===========================================================================
// pH probe (DFRobot Gravity Analog pH V2) — kalibrasi tiga titik
// ===========================================================================
// Satu sampel ADC per tick; median 5 x 3 detik = 15 detik perataan.
#define PH_INTERVAL_MS 3000UL
#define PH_SAMPLES 5
// Di luar rentang ini dianggap board/probe tidak terpasang atau wiring fault.
#define PH_ADC_MIN_MV 100
#define PH_ADC_MAX_MV 3200
#define PH_VALID_MIN 0.0f
#define PH_VALID_MAX 14.0f

// Kalibrasi 2026-12-26 (VCC 5 V; buffer nominal 4,01 / 6,86 / 9,18; pH
// referensi dari pH meter: 4,00 / 6,85 / 9,09 pada buffer 9,18 baru).
// Median 10 bacaan terakhir: pH 4,00 -> 2087 mV (B); pH 6,85 -> 1698 mV
// (A, titik batas segmen); pH 9,09 -> 1275 mV (C, 30 bacaan stabil std
// 3,5 mV). Segmen asam 4,00-6,85: -136,49 mV/pH; segmen basa 6,85-9,09:
// -188,84 mV/pH. Nilai tengah A dipakai bersama kedua segmen; bacaan di
// luar ketiga titik diekstrapolasi dari segmen terdekat.
// Kompensasi suhu memakai DS18B20: kalibrasi dianggap pada 25 C; pH
// dikoreksi dengan rasio kemiringan Nernst terhadap titik isopotensial 7.
#define PH_CAL_TEMP_C 25.0f
#define PH_ISO_PH 7.0f
#define PH_CAL_PH_A 6.85f
#define PH_CAL_MV_A 1698.0f
#define PH_CAL_PH_B 4.00f
#define PH_CAL_MV_B 2087.0f
#define PH_CAL_PH_C 9.09f
#define PH_CAL_MV_C 1275.0f

// ===========================================================================
// TDS analog (SEN0244) — AOUT 0-2.3 V langsung ke GPIO35, tanpa pembagi
// ===========================================================================
// Spesifikasi referensi DFRobot Gravity Analog TDS (SEN0244): suplai 3,3-5,5 V,
// keluaran analog 0-2,3 V, rentang 0-1000 ppm, akurasi +/-10% F.S. pada 25 C,
// tanpa sensor suhu internal. AOUT masuk langsung ke GPIO35 (ADC1_CH7): tidak
// ada pembagi tegangan. Kompensasi suhu memakai DS18B20: deviasi konduktivitas
// di atas titik nol diskalakan ke 25 C dengan koefisien 2%/C terhadap titik
// kalibrasi 500 ppm pada 27 C.
// Satu sampel ADC per tick; median 5 x 3 detik = 15 detik perataan.
#define TDS_INTERVAL_MS 3000UL
#define TDS_SAMPLES 5

// Di luar rentang tegangan pin (mV) dianggap sensor tidak terpasang/wiring
// fault. Batas bawah 80 mV menolak input mengambang/0 mV (aquades 142 mV);
// batas atas 2300 mV = AOUT maksimum 2,3 V.
#define TDS_ADC_MIN_MV 80
#define TDS_ADC_MAX_MV 2300
#define TDS_VALID_MIN_PPM 0.0f
#define TDS_VALID_MAX_PPM 1000.0f
#define TDS_TEMP_COEFF 0.02f
#define TDS_TEMP_CAL_C 27.0f

// Konversi 25 C: V = mV/1000, raw = (133.42*V^3 - 255.86*V^2 + 857.39*V) * 0.5.
// Kalibrasi 2 titik (01-01-2027) memetakan raw (tanpa satuan) ke ppm secara
// linier: titik nol aquades dan satu standar nominal 500 ppm. TDS meter
// genggam tidak dipakai sebagai acuan karena hasilnya berubah setiap baterai
// dipasang ulang.
//   A aquades  : raw 58,486 (142,00 mV) -> 0,0 ppm
//   B 500 ppm  : raw 388,218 (1055 mV)  -> 500,0 ppm
// B diukur pada standar nominal 500 ppm, suhu larutan 27 C, median bacaan
// stabil 1054-1060 mV (acuan 1055 mV). Karena tidak ada sensor suhu, kalibrasi
// ini mematok bacaan benar di 27 C; pada suhu lain galat mengikuti koefisien
// suhu konduktivitas (~2%/C) dan belum dikompensasi.
// Di atas B diekstrapolasi dengan kemiringan yang sama; clamp 0..1000 ppm.
#define TDS_CAL_RAW_A 58.486f
#define TDS_CAL_PPM_A 0.0f
#define TDS_CAL_RAW_B 388.218f
#define TDS_CAL_PPM_B 500.0f

// ===========================================================================
// Timing (no delay() in loop(); everything is millis()-driven)
// ===========================================================================
#define SERIAL_BAUD 115200
#define TELEMETRY_INTERVAL_MS 15000UL
#define SENSOR_INTERVAL_MS 2000UL
#define MQTT_RETRY_MS 5000UL
#define DISPLAY_INTERVAL_MS 500UL
#define DISPLAY_PAGE_MS 4000UL
#define DISPLAY_TZ "WIB"

// Loop task watchdog; a hang auto-resets the board via panic reset.
#define LOOP_WDT_TIMEOUT_MS 30000UL

// ===========================================================================
// Time sync — SNTP on WiFi connect, DS3231 keeps local wall-clock as backup
// ===========================================================================
#define NTP_SERVER "pool.ntp.org"
#define NTP_UTC_OFFSET_SEC (7 * 3600)  // WIB = UTC+7
#define NTP_MIN_VALID_EPOCH 1600000000UL

// ===========================================================================
// Schedules
// ===========================================================================
#define MAX_SCHEDULES 8
#define SCHEDULE_WINDOW_SEC 60

// ===========================================================================
// I2C + MQTT buffers
// ===========================================================================
#define I2C_ADDR_RTC 0x68
#define I2C_ADDR_LCD 0x27
#define I2C_ADDR_LCD_ALT 0x3F

#define MQTT_BUFFER_SIZE 1024
#define COMMAND_QUEUE_SIZE 4
#define DEFAULT_THRESHOLD_PCT 20

// Histeresis peringatan level pakan. Tanpa ini, bacaan yang berayun di
// sekitar batas (mis. 20% <-> 21%) akan mencetak peringatan berulang-ulang
// setiap 2 detik; sensor ini memang berayun beberapa poin.
#define FEED_WARN_HYSTERESIS_PCT 3

#define NVS_NAMESPACE "feeder"
