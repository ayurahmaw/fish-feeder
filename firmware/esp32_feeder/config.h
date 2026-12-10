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

// ===========================================================================
// Pins — ESP32-WROOM-32 DevKit V1 (30-pin)
// ===========================================================================
#define PIN_SERVO 13
#define PIN_TRIG 5
#define PIN_ECHO 18
#define PIN_SDA 21
#define PIN_SCL 22

// Sensor kualitas air memakai ADC1: ADC2 tidak bisa dipakai saat WiFi aktif.
// Keduanya input-only, jadi hanya untuk AOUT sensor.
#define PIN_PH_ADC 34
#define PIN_TURBIDITY_ADC 35

// ===========================================================================
// Servo gate (SG90)
// ===========================================================================
#define SERVO_MIN_US 500
#define SERVO_MAX_US 2400
#define SERVO_CLOSED_DEG 0
#define SERVO_OPEN_DEG 90
#define SERVO_SETTLE_MS 300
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
// pH probe (DFRobot Gravity Analog pH V2) — kalibrasi dua titik
// ===========================================================================
// Satu sampel ADC per tick; median 5 x 3 detik = 15 detik perataan.
#define PH_INTERVAL_MS 3000UL
#define PH_SAMPLES 5
// Di luar rentang ini dianggap board/probe tidak terpasang atau wiring fault.
#define PH_ADC_MIN_MV 100
#define PH_ADC_MAX_MV 3200
#define PH_VALID_MIN 0.0f
#define PH_VALID_MAX 14.0f

// Hasil uji buffer 2026-12-07 (VCC 5 V, tanpa kapasitor):
// pH 6,86 -> 1888 mV; pH 4,00 -> 2320 mV; slope -151 mV/pH.
#define PH_CAL_PH_A 6.86f
#define PH_CAL_MV_A 1888.0f
#define PH_CAL_PH_B 4.00f
#define PH_CAL_MV_B 2320.0f

// ===========================================================================
// Turbidity (modul analog 5 V, keluaran 0-4.5 V) — pembagi 10k/20k ke GPIO35
// ===========================================================================
// Satu sampel ADC per tick; median 5 x 3 detik = 15 detik perataan.
#define TURB_INTERVAL_MS 3000UL
#define TURB_SAMPLES 5

// Pembagi tegangan di jalur AOUT: R1 seri dari sensor, R2 ke GND.
// Vpin = Vs x R2/(R1+R2) = Vs x 2/3, jadi 4.5 V menjadi 3.0 V.
#define TURB_DIVIDER_R1 10000
#define TURB_DIVIDER_R2 20000

// Di luar rentang tegangan pin (mV) dianggap sensor tidak terpasang.
#define TURB_ADC_MIN_MV 150
#define TURB_ADC_MAX_MV 3100
#define TURB_VALID_MIN_NTU 0.0f
#define TURB_VALID_MAX_NTU 3000.0f

// Kalibrasi dua titik: NTU = NTU_A + (mV - MV_A) * (NTU_B - NTU_A)/(MV_B - MV_A).
// Titik A = air jernih (datasheet: keluaran 4.1 +/- 0.3 V).
// Titik B masih PLACEHOLDER contoh — ganti dengan hasil pengujian sampel keruh,
// lalu selaraskan facts.tex + FACTS.md.
#define TURB_CAL_NTU_A 0.0f
#define TURB_CAL_MV_A 4100.0f
#define TURB_CAL_NTU_B 100.0f
#define TURB_CAL_MV_B 3300.0f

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
