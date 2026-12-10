# esp32_feeder — ESP32 firmware for the autofeeder

Arduino IDE sketch for the ESP32-WROOM-32 DevKit V1 (30-pin) side of the aquaponic autofeeder.
It implements the device contract in `CONTEXT.md` §10 and talks to the Streamlit platform's
embedded MQTT broker.

## Libraries (Arduino IDE → Library Manager)

| Library | Author | Version |
|---|---|---|
| `PubSubClient` | Nick O'Leary | 2.8+ |
| `ArduinoJson` | Benoit Blanchon | **7.x** |
| `RTClib` | Adafruit | 2.1+ |
| `LiquidCrystal I2C` | Frank de Brabander | 1.1+ |
| `ESP32Servo` | Kevin Harrington / John K. Bennett | 0.13+ |

Board core: **esp32 by Espressif** (Boards Manager URL
`https://espressif.github.io/arduino-esp32/package_esp32_index.json`), then select
**Tools → Board → ESP32 Dev Module**.

## Wiring

| Module | Module pin | Goes to | Note |
|---|---|---|---|
| SG90 | signal (orange) | **GPIO 13** | |
| SG90 | VCC (red) | **5 V** (`VIN` or external 5 V) | never 3.3 V; stall current ~700 mA |
| SG90 | GND (brown) | GND | common ground |
| HC-SR04 | VCC | 5 V (`VIN`) | |
| HC-SR04 | TRIG | **GPIO 5** | |
| HC-SR04 | ECHO | **GPIO 18** | **5 V output → resistor divider required** |
| HC-SR04 | GND | GND | |
| LCD1602 (PCF8574) | SDA | **GPIO 21** | 3.3 V VCC |
| LCD1602 (PCF8574) | SCL | **GPIO 22** | address `0x27` or `0x3F`, auto-detected |
| DS3231 | SDA | **GPIO 21** | same bus, address `0x68` |
| DS3231 | SCL | **GPIO 22** | 3.3 V VCC |
| pH V2 (SEN0161-V2) | VCC | **5 V** (`VIN`) | module supports 3.3–5.5 V; 5 V is the most stable |
| pH V2 | GND | GND | common ground, close to the ESP32 GND pin |
| pH V2 | AOUT / PO | **GPIO 34** | 0–3.0 V output, ADC1, **no divider needed** |
| pH V2 | BNC | probe | keep the board and connector dry |
| Turbidity | VCC | **5 V** (`VIN`) | module needs 5 V; output is 0–4.5 V |
| Turbidity | GND | GND | common ground |
| Turbidity | AOUT | **GPIO 35** | **divider required**: 10 kΩ series + 20 kΩ to GND (4.5 V → 3.0 V) |

Turbidity divider: `AOUT —[10 kΩ]—+— GPIO 35`, and `+ —[20 kΩ]— GND`. The firmware multiplies
the pin voltage by 1.5 to recover the sensor-side voltage before applying the calibration.

ECHO divider: `ECHO —[1 kΩ]—+— GPIO 18`, and `+ —[2 kΩ]— GND`. That drops 5 V to ~3.3 V.

The pH board and the turbidity module each need a **100 nF ceramic (MLCC, non-polar, ≥16 V, X7R)**
bypass across VCC/GND, as close to the module as possible — two capacitors in this build.
Tantalum/electrolytic capacitors are polarised and are only for **bulk** energy storage on the
servo rail (470–1000 µF here), never a substitute for the 100 nF bypass. Route AOUT away from the
servo wires and keep it short. GPIO 34/35 are input-only and ADC1-only, which is exactly what the
probes need.

Powering the servo from `VIN` works when the board is on USB, but a moving SG90 can brown out the
ESP32. For a stable prototype use a separate 5 V supply with a shared ground and a 470–1000 µF
capacitor across the servo's VCC/GND.

## Configure

Machine-specific settings (WiFi + broker address) live in `secrets.h`, which is **gitignored**:

```bash
cp secrets.h.example secrets.h
```

```cpp
// secrets.h
#define WIFI_SSID "…"
#define WIFI_PASS "…"
#define MQTT_HOST "broker.hivemq.com"   // deployed app's broker
// Local run instead: the Mac's LAN address (`ipconfig getifaddr en0`)
```

For an authenticated + TLS broker (e.g. HiveMQ Cloud free), also uncomment:

```cpp
#define MQTT_PORT 8883
#define MQTT_USE_TLS 1
#define MQTT_USER "…"
#define MQTT_PASS "…"
```

Everything else stays in `config.h` (pins, calibration, timings), including
`DEVICE_ID_OVERRIDE` — empty derives the id from the MAC (`feeder-64008c`) — and
`TOPIC_PREFIX`, which defaults to `feeder-ayurahmaw`. Keep `TOPIC_PREFIX` equal to the app's
`MQTT_TOPIC_PREFIX` secret. Topic examples in this README use `feeder/`; the sketch publishes
under `feeder-ayurahmaw/` unless you change it.

For a local broker, `MQTT_HOST` must be the Mac's current Wi-Fi address — DHCP changes it (this
machine moved from `.83` to `.85` during setup, which silently breaks the connection). Either
re-check with `ipconfig getifaddr en0` after every reconnect, or give the Mac a DHCP reservation
in the router.

### Device id

By default the id comes from the chip itself, not from the sketch: the last 3 bytes of the STA
MAC, e.g. MAC `20:43:a8:64:00:8c` → device id **`feeder-64008c`**, topics
`feeder/feeder-64008c/…`, MQTT clientId `feeder-64008c`. Two boards flashed with the same binary
get different ids automatically; it survives reflashing, and the dashboard device picker shows it.

The boot log prints it as `[id] device=…`. The platform auto-creates the matching `devices` row on
first contact (`db.ensure_device`), with the default calibration 3/17 cm and threshold 20 %.

If you want to keep an existing device row (its history, schedules and calibration), rename the
row instead of letting a second one appear — `device_id` foreign keys are untouched:

```bash
sqlite3 dashboard/feeder.db \
  "UPDATE devices SET device_code = 'feeder-64008c' WHERE device_code = 'feeder01';"
```

Set `DEVICE_ID_OVERRIDE` to a literal (e.g. `"feeder01"`) to pin the old behaviour.

Keep `HOPPER_FULL_CM` / `HOPPER_EMPTY_CM` in sync with the `devices` row (both ship as 3.0 and
17.0 cm). The dashboard can also be updated to match:

```bash
sqlite3 dashboard/feeder.db \
  "UPDATE devices SET sensor_full_cm = 3.0, sensor_empty_cm = 17.0 WHERE device_code = '<device-id>';"
```

## Flash

1. Open `esp32_feeder.ino` in the Arduino IDE (the whole folder is the sketch).
2. Select the board and the serial port.
3. **Verify**, then **Upload** (hold `BOOT` if it never syncs, tap `EN` to run).
4. Serial monitor at **115200**: `[i2c]` → `[servo]` → `[rtc]` → `[lcd]` → `[wifi] hasil scan` →
   `[mqtt] tersambung, birth online`.

On this board the CH340 bridge does **not** hold 921600 baud: set **Tools → Upload Speed →
115200**. Sync also fails intermittently (`No serial data received`, `termios error`) — just hit
Upload again, it usually syncs on the second or third try.

## What the firmware does

**LCD** — row 1 is the clock (or the active error, alternating every 4 s). Row 2 always reads
`Sisa Pakan: N%`, the same percentage the platform stores.

**Feed warnings** — when the level drops to `threshold_pct` or below (default 20 %), row 2 alternates
every 4 s between `Sisa Pakan: N%` and `Pakan Menipis!`; at 0 % it alternates with `Pakan Habis!`.
Above the threshold row 2 does not alternate. A newly appearing warning is shown immediately rather
than waiting for its turn, so a hopper that just ran empty says so at once. Serial prints the same
transitions once (`[peringatan] pakan menipis: 12% (batas 20%)`, `[peringatan] PAKAN HABIS`,
`[info] level pakan kembali normal`). Both the LCD and serial use a 3-point hysteresis
(`FEED_WARN_HYSTERESIS_PCT`): once a warning is active it only clears above `threshold + 3`, so a
reading that wobbles around the threshold does not flicker every 2 s.

Every measurement is also printed to serial as `[sensor] 2.7 cm -> 100%`, which is the easiest way
to read a calibration point: put a flat plate at the reference distance, watch a dozen lines, and
use the value that repeats.

**pH** — the DFRobot Gravity pH V2 probe is sampled every 3 s on **GPIO 34**. Each sample is
printed as `[ph] 2513 mV -> 6.98 pH`; the published value is the median of the last 5 samples
(15 s smoothing). Two-point calibration lives in `config.h`:

```c
#define PH_CAL_PH_A 6.86f   // reference buffer A
#define PH_CAL_MV_A 1888.0f // median mV measured in that buffer
#define PH_CAL_PH_B 4.00f   // reference buffer B
#define PH_CAL_MV_B 2320.0f // median mV measured in that buffer
```

These are the measured values for the current probe/board (5 V supply, no capacitor):
pH 6.86 -> 1888 mV and pH 4.00 -> 2320 mV, i.e. about -151 mV per pH unit.

Readings below 100 mV or above 3200 mV are treated as a disconnected probe/wiring fault; the
firmware then omits `ph`/`ph_mv` instead of publishing a bogus value. No temperature measurement
or compensation is performed.

**Turbidity** — an analog 5 V turbidity module (DFRobot SEN0189-compatible) is sampled every 3 s
on **GPIO 35**, behind a 10 kΩ / 20 kΩ divider. Each sample is printed as
`[turb] 3200 mV -> 12.4 NTU`; the published value is the median of the last 5 samples (15 s
smoothing), and the pin voltage is scaled back to the sensor side (×1.5) before conversion.
Two-point calibration lives in `config.h`:

```c
#define TURB_CAL_NTU_A 0.0f    // clear water
#define TURB_CAL_MV_A 4100.0f  // sensor-side mV in clear water
#define TURB_CAL_NTU_B 100.0f  // reference turbid sample (placeholder — measure it)
#define TURB_CAL_MV_B 3300.0f  // sensor-side mV in that sample
```

Murkier water produces a **lower** voltage, so the slope is negative. NTU is clamped to
`TURB_VALID_MIN_NTU`–`TURB_VALID_MAX_NTU`; pin voltages below 150 mV or above 3100 mV are treated
as a missing module and `turbidity_ntu`/`turbidity_mv` are omitted. Point B ships as a placeholder:
run the calibration workflow below and reflash with the measured values.

**Publishes**

| Topic | Payload |
|---|---|
| `feeder/<device-id>/status` | `online` (retained birth); LWT `offline` (retained) registered at connect |
| `feeder/<device-id>/telemetry` | `{"device","state","distance_cm","feed_level_pct","ph","ph_mv","turbidity_ntu","turbidity_mv","ts"}` every 15 s (`distance_cm`, `ph`/`ph_mv` and `turbidity_ntu`/`turbidity_mv` are omitted when their reading is invalid) |
| `feeder/<device-id>/ack` | `{"command_id","result","message","ts"}` — one for **every** command |
| `feeder/<device-id>/state` | `{"event":"scheduled_feed","portions","feed_time","distance_cm","ts"}` after a local scheduled feed |

**Subscribes** `feeder/<device-id>/command` and ignores everything else (the embedded broker can
deliver retained messages of other topics).

**Command handling**

| `type` | Behaviour | ack |
|---|---|---|
| `manual_feed` | queues `portions` (1–10) on the servo gate | after the last portion: `ok`, `error_busy`, `error_servo`, `error_low_level` |
| `servo_test` | drives the gate to `payload.angle` (only `0` or `90`; a wiring/mechanics check, not gated by the hopper level) | `ok` / `error_bad_payload` / `error_busy` / `error_servo` |
| `set_schedule` | stores up to 8 schedules in NVS, replaces the previous set | `ok` / `error_bad_payload` |
| `set_threshold` | stores `threshold_pct` in NVS | `ok` / `error_bad_payload` |
| `set_rtc` | local wall-clock `YYYY-MM-DDTHH:MM:SS` → DS3231 (falls back to a RAM clock) | `ok` |
| `get_state` | compact JSON snapshot in `message` | `ok` |

A **portion** = open the gate (`PORTION_OPEN_MS`), close it, settle (`SERVO_SETTLE_MS`), then wait
`PORTION_GAP_MS` before the next portion. Tune in `config.h`.

Schedules run **on the device**: once the RTC is valid, each stored `feed_time` fires within the
first 60 seconds of its minute, at most once per calendar day (tracked in NVS), and is skipped when
the hopper reads empty. A completed scheduled feed is reported on the `state` topic so the
dashboard History tab records it as *Terjadwal*.

### pH calibration workflow

1. Wire the board per the table above; power it from 5 V with a common ground. With the probe in
   pH 7 buffer, a multimeter on AOUT should read about 2.5 V.
2. Flash and open Serial at 115200. Confirm `[ph] ADC siap di GPIO34`, then watch
   `[ph] <mV> mV -> <pH>` every 3 s.
3. Rinse the probe with distilled water and blot it dry between buffers. Immerse it in pH 7
   buffer for 30–60 s and record the repeating median mV from about ten lines.
4. Repeat in pH 4 buffer (and optionally pH 10 to verify the span).
5. Put those two medians into `PH_CAL_MV_A` / `PH_CAL_MV_B` in `config.h` with
   `PH_CAL_PH_A 7.00f` and `PH_CAL_PH_B 4.00f`, then reflash.
6. Verify: pH 7 reads 7.00 ± 0.05 and pH 4 reads 4.00 ± 0.05. A missed step makes the probe read a
   plausible but wrong value, so always re-check against a buffer after changing constants.

### Turbidity calibration workflow

1. Wire the module per the table above and fit the **10 kΩ / 20 kΩ divider** before connecting
   AOUT to GPIO 35. With clean water, a multimeter on the module AOUT should read about 4.1 V and
   on the GPIO 35 side about 2.7 V.
2. Flash and confirm `[turb] ADC siap di GPIO35`, then watch `[turb] <mV> mV -> <NTU>` every 3 s.
   The printed mV is already the sensor-side value (pin mV × 1.5).
3. **Point A** — put the sensor in a glass of clean water, wait 30–60 s and record the repeating
   mV from about ten lines. Set `TURB_CAL_NTU_A 0.0f` and `TURB_CAL_MV_A` to that median.
4. **Point B** — use a water sample with a known turbidity (formazine standard or a prepared
   reference), record its median mV the same way, and set `TURB_CAL_MV_B` plus the matching
   `TURB_CAL_NTU_B`.
5. Reflash and verify against a third sample. The two-point line is only as good as the reference
   value used for point B — document it in the test sheet.
6. Keep the sensor faces clean and free of bubbles; both shift the reading without changing the
   calibration.

## Time keeping

- **Boot:** the DS3231 time is used immediately — serial prints `[rtc] waktu boot dari RTC: …`
  and the LCD holds it for 3 s. Without a valid RTC the clock waits for NTP.
- **WiFi connect:** SNTP asks `NTP_SERVER` (`pool.ntp.org`) for UTC. The result is shifted by
  `NTP_UTC_OFFSET_SEC` (default WIB, UTC+7), written to the DS3231 as the backup clock, logged as
  `[ntp] waktu tersinkron: … -> RTC`, and shown on the LCD for 4 s. It re-syncs on every reconnect.
- **Fallback:** if NTP is unreachable the DS3231 (or the RAM clock when it is absent) keeps running,
  so schedules and the dashboard still see time. `set_rtc` from the dashboard overrides until the
  next NTP sync.

## Degraded mode

Every peripheral is optional. With only the ESP32 attached the sketch still connects, publishes
telemetry with `"state":"error"` (no distance), answers every command, and never reboots. Add the
sensors one at a time and reboot to pick them up.

| Missing | Effect |
|---|---|
| HC-SR04 | no `distance_cm`; dashboard level stays unknown; `manual_feed` is allowed (no low-level guard) |
| SG90 | `manual_feed` → `error_servo`; schedules skipped and marked fired for the day |
| DS3231 | `set_rtc` still works but the clock dies on reboot; schedules run only after a `set_rtc` |
| pH V2 | no `ph`/`ph_mv` in telemetry (voltage outside 100–3200 mV); everything else works |
| Turbidity | no `turbidity_ntu`/`turbidity_mv` (pin outside 150–3100 mV); everything else works |
| LCD1602 | silent; everything else works |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Serial shows `[mqtt] connect gagal rc=-2` | wrong `MQTT_HOST`, broker not running, or macOS firewall blocking 1883 |
| Dashboard never shows *online* | the derived id differs from the row you expect (check the `[id] device=` line), or `sim.js` is running with the same client id |
| `sim.js` + ESP32 both running | both use clientId `feeder01` → they keep kicking each other; run only one |
| Commands stay `sent` then `timeout` | firmware not subscribed, or the ack was dropped — check serial `[ack]` lines |
| Distance always invalid | ECHO not divided down / TRIG-ECHO swapped / sensor on 3.3 V |
| Distance jumps between two stable values ~1.3 cm apart | ECHO is 5 V with no divider, which is out of spec for a 3.3 V pin and makes the edge timing unstable; fit a divider (1 kΩ + 2 kΩ) and recalibrate |
| Readings drift while the gate moves | servo current spike with no bypass capacitor; measure only while idle (firmware skips `sensorTick` during a feed), fit the 470–1000 µF bulk on the servo rail, and fit the 100 nF bypass at each analog module |
| ESP32 reboots when the servo moves | servo on 3.3 V or weak 5 V — use an external supply with a shared ground |
| LCD blank | backlight pot on the PCF8574 backpack, wrong address (scan prints it), or SDA/SCL swapped |
| Clock resets on power loss | DS3231 backup cell missing or dead (CR2032) |
| `[ph] ... 0 mV` or always invalid | pH board not powered, AOUT on the wrong pin, or no common ground |
| pH stuck at ~7.00 after calibration | `PH_CAL_MV_A/B` still at the nominal defaults — measure the buffers and reflash |
| pH jumps while the servo moves | 5 V rail dips; fit the 100 nF ceramic at the pH board, keep AOUT away from servo wiring, or power the servo separately |
| pH drifts over hours | probe contaminated or stored dry; rinse and keep the tip in KCl storage solution |
| `[turb] ... 0 mV` or always invalid | module not powered (needs 5 V), AOUT on the wrong pin, no common ground, or the divider missing |
| Turbidity reads a constant 0 NTU | water cleaner than calibration point A; check `TURB_CAL_MV_A` and that the divider is 10 kΩ / 20 kΩ |
| Turbidity jumps when the servo moves | 5 V rail dips; fit the 100 nF ceramic at the module and keep AOUT wiring away from servo leads |
| Turbidity drifts over hours | algae film or air bubbles on the optical faces; clean them and re-check point A |
