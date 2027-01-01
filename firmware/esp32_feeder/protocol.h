#pragma once

#include <Arduino.h>

namespace proto {

struct Command {
  char id[48];
  char type[24];
  int portions;
  int thresholdPct;
  int angle;
  char datetime[24];
  char schedulesJson[512];
};

struct Schedule {
  int id;
  char feedTime[9];
  int portions;
};

// One periodic telemetry frame. Invalid sensor readings are simply flagged and
// omitted from the JSON, matching the pH contract.
struct Telemetry {
  const char *state;
  float distanceCm;
  int feedPct;
  bool phValid;
  float ph;
  float phMv;
  bool tdsValid;
  float tdsPpm;
  float tdsMv;
  bool waterTempValid;
  float waterTempC;
};

void begin();

// Parsed on arrival so the callback only does cheap work.
void enqueue(const uint8_t *payload, unsigned int len);
bool pop(Command &out);

void ack(const char *commandId, const char *result, const String &message);
void publishTelemetry(const Telemetry &t);
bool publishScheduledFeed(int portions, const char *feedTime, float distanceCm);
bool publishBoot(const char *resetReason);

int thresholdPct();
void setThresholdPct(int pct);

int scheduleCount();
const Schedule *scheduleList();
bool storeSchedules(const char *json, int &stored);

bool wasFired(uint32_t dateKey, int index);
void markFired(uint32_t dateKey, int index);

}  // namespace proto
