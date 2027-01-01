#pragma once

#include <Arduino.h>

namespace hw {

struct DisplayData {
  float distanceCm;       // < 0 when the reading is invalid
  int feedPct;            // < 0 when unknown
  uint8_t feedWarnLevel;  // 0 normal, 1 running low, 2 empty
  bool wifiOk;
  bool mqttOk;
  bool clockValid;
};

// Detects every I2C peripheral; missing parts degrade gracefully.
void begin();

bool stepperReady();
void stepperOpen();
void stepperClose();
void stepperMoveTo(int targetSteps);
bool stepperAtTarget();
void stepperTick();

// < 0 when the sensor is absent, out of range, or not answering.
// Nilainya median dari beberapa ping terakhir (lihat SENSOR_SAMPLES).
float readDistanceCm();
// Buang riwayat median; panggil setelah level berubah mendadak (selesai pakan).
void resetDistanceFilter();

struct PhReading {
  bool valid;  // false bila board tidak terpasang atau tegangan di luar rentang
  float ph;    // < 0 saat invalid
  float mv;    // tegangan median (mV), tetap diisi walau invalid untuk diagnosa
};

// Satu sampel ADC ditambahkan per pemanggilan (pola sama dengan readDistanceCm).
PhReading readPh();
void resetPhFilter();

struct TdsReading {
  bool valid;  // false bila sensor tidak terpasang atau tegangan di luar rentang
  float ppm;   // < 0 saat invalid
  float mv;    // tegangan pin langsung di GPIO35 (mV, tanpa pembagi)
};

// Satu sampel ADC ditambahkan per pemanggilan (pola sama dengan readPh).
TdsReading readTds();
void resetTdsFilter();

// DS18B20 suhu air (GPIO4, 1-Wire). tempTick() non-blocking: memulai
// konversi tiap WATER_TEMP_INTERVAL_MS dan membacanya setelah
// WATER_TEMP_CONVERSION_MS. Mengembalikan true saat ada percobaan baca baru
// (waterTempValid() menunjukkan hasilnya). Pembacaan pH/TDS memakai suhu ini
// untuk kompensasi bila valid; bila tidak, perilaku kalibrasi lama dipakai.
bool tempTick();
bool waterTempValid();
float waterTempC();

bool clockValid();
void clockNow(int &y, int &mo, int &d, int &h, int &mi, int &s);
// Returns true when the DS3231 was written, false when only the RAM clock was.
bool clockSet(int y, int mo, int d, int h, int mi, int s);
String clockIso();
String clockDate();
String clockTime();

void displaySplash(const char *line1, const char *line2);
// Same as displaySplash, but displayTick() leaves it on screen until nowMs + holdMs.
void displaySplashHold(const char *line1, const char *line2, uint32_t nowMs, uint32_t holdMs);
void displayTick(const DisplayData &data, uint32_t nowMs);

}  // namespace hw
