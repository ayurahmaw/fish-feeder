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
| `OneWire` | Paul Stoffregen | 2.3.8+ (DS18B20 suhu air di GPIO4) |

No dedicated motor driver library is needed: the 28BYJ-48 is driven directly through the
ULN2003A with four GPIO outputs.

Board core: **esp32 by Espressif** (Boards Manager URL
`https://espressif.github.io/arduino-esp32/package_esp32_index.json`), then select
**Tools → Board → ESP32 Dev Module**.

## Wiring

| Module | Module pin | Goes to | Note |
|---|---|---|---|
| ULN2003 driver | IN1 | **GPIO 25** | 3.3 V logic high accepted |
| ULN2003 driver | IN2 | **GPIO 26** | |
| ULN2003 driver | IN3 | **GPIO 27** | |
| ULN2003 driver | IN4 | **GPIO 32** | |
| ULN2003 driver (pin 8) | GND | GND | common ground |
| ULN2003 driver (pin 9) | COM | **5 V motor rail** | COM to motor +5V |
| ULN2003 driver | +5V | **external 5 V** (shared GND) | recommended; C4 100 nF across driver +5V/GND, C1 470–1000 µF bulk across motor +5V/GND near driver |
| 28BYJ-48 | red (common +5V) | **5 V motor rail** | 5 VDC, 4-phase unipolar, 5-wire |
| 28BYJ-48 | 4 coil leads | ULN2003 OUT1..OUT4 | gearbox 1:64, 2048 full steps/rev |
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
| TDS SEN0244 | VCC | **3.3–5.5 V** (3.3 V pin or 5 V `VIN`) | module supports 3.3–5.5 V |
| TDS SEN0244 | GND | GND | common ground |
| TDS SEN0244 | AOUT | **GPIO 35** | 0–2.3 V output → **direct to the pin, no divider** |
| DS18B20 water temp | VDD | **3V3** | never 5 V; GPIO4 is not 5 V tolerant |
| DS18B20 water temp | GND | GND | common ground |
| DS18B20 water temp | DQ | **GPIO 4** | 1-Wire; **R3 ∥ R4 = two 10 kΩ in parallel (5 kΩ) pull-up DQ → 3V3** |

TDS wiring: `AOUT — GPIO 35` directly (ADC1_CH7). The `sensor TDS analog (SEN0244)` analog output
is 0–2.3 V full scale (1000 ppm), inside the ESP32 ADC range, so the firmware uses the pin voltage
as-is with no scaling. **Remove the old 10 kΩ / 20 kΩ divider** if it is still on the board — with
it the pin voltage is too low and the TDS reading collapses. Spec reference for this module
(DFRobot Gravity Analog TDS Sensor SEN0244): supply 3.3–5.5 V, analog output 0–2.3 V, range
0–1000 ppm, accuracy ±10% F.S. at 25 °C, no temperature sensor. The DS18B20 on GPIO4
supplies water temperature for pH/TDS compensation (see below); keep its VDD and pull-up on
**3V3**, with the probe tip at the same depth as the TDS/pH probes.

ECHO divider: `ECHO —[1 kΩ]—+— GPIO 18`, and `+ —[2 kΩ]— GND`. That drops 5 V to ~3.3 V.

GPIO 13 is unused/free.

The pH board and the TDS module each need a **100 nF ceramic (MLCC, non-polar, ≥16 V, X7R)**
bypass across VCC/GND, as close to the module as possible — **C2** at the pH board and **C3** at
the TDS module in this build. Tantalum/electrolytic capacitors are polarised and are only for
**bulk** energy storage on the motor/driver 5 V rail (**C1**, 470–1000 µF across motor +5V/GND
near the ULN2003 driver), never a substitute for the 100 nF bypass. The ULN2003 driver also gets
**C4** 100 nF across its +5V/GND right at the board. Route AOUT away from motor/driver leads and
keep it short. GPIO 34/35 are input-only and ADC1-only, which is exactly what the probes need.

Powering the 28BYJ-48/ULN2003 from `VIN` works when the board is on USB, but a moving stepper can
brown out the ESP32. For a stable prototype use a separate 5 V supply with a shared ground, C1
470–1000 µF bulk across the motor +5V/GND near the driver, and C4 100 nF across the driver
+5V/GND.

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
4. Serial monitor at **115200**: look for `[i2c]`, `[stepper] siap (IN1=GPIO25 IN2=GPIO26
   IN3=GPIO27 IN4=GPIO32)`, `[rtc]`, `[lcd]`, `[tds] ADC siap di GPIO35`, then
   `[wifi] hasil scan` → `[mqtt] tersambung, birth online`.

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
(15 s smoothing). Three-point calibration lives in `config.h`:

```c
#define PH_CAL_PH_A 6.85f   // middle buffer A (segment boundary)
#define PH_CAL_MV_A 1698.0f // median mV measured in that buffer
#define PH_CAL_PH_B 4.00f   // acidic buffer B
#define PH_CAL_MV_B 2087.0f // median mV measured in that buffer
#define PH_CAL_PH_C 9.09f   // basic buffer C
#define PH_CAL_MV_C 1275.0f // median mV measured in that buffer
```

The `PH_CAL_PH_*` values are the reference pH meter readings for the nominal buffers 4.01 / 6.86 /
9.18. Measured medians for the current probe/board (5 V supply, no capacitor, test of
2026-12-26, 10 readings per buffer): nominal pH 4.01 (meter 4.00) -> 2087 mV, nominal pH 6.86
(meter 6.85) -> 1698 mV, nominal pH 9.18 fresh buffer (meter 9.09, 30 readings, std 3.5 mV) ->
1275 mV. The firmware converts
milivolts by piecewise-linear interpolation with buffer A as the segment boundary:

- `mV >= PH_CAL_MV_A`: pH = pH_A + (mV - mV_A) * (pH_B - pH_A) / (mV_B - mV_A)
- `mV < PH_CAL_MV_A`:  pH = pH_A + (mV - mV_A) * (pH_C - pH_A) / (mV_C - mV_A)

The result is then Nernst-compensated with the DS18B20 water temperature toward the 25 °C
calibration temperature around pH 7 (`PH_CAL_TEMP_C`, `PH_ISO_PH`).

That gives -136.49 mV/pH on the 4.00-6.85 segment and -188.84 mV/pH on the 6.85-9.09 segment.
Readings outside the three buffers are extrapolated along the nearest segment.

Readings below 100 mV or above 3200 mV are treated as a disconnected probe/wiring fault; the
firmware then omits `ph`/`ph_mv` instead of publishing a bogus value. When the DS18B20 reading is
valid, the pH result is compensation-corrected for the Nernst slope around the isopotential
point (calibration assumed at 25 °C):
`ph = 7 + (ph_raw - 7) * (273.15 + PH_CAL_TEMP_C) / (273.15 + T)`
(`PH_CAL_TEMP_C = 25.0`). If the DS18B20 is missing/invalid, the raw calibration result is used
unchanged. The DS18B20 is sampled every 3 s on GPIO4 (1-Wire, 800 ms conversion, non-blocking);
each new reading prints `[temp] 27.81 C`.

**TDS** — the DFRobot Gravity Analog TDS Sensor (`SEN0244`) is sampled every 3 s on
**GPIO 35** (ADC1_CH7), AOUT connected directly (no divider, no scaling). Each sample is printed as
`[tds] 1055 mV -> 500.0 ppm (suhu 27.00 C)`; the published value is the median of the last 5
samples (15 s smoothing). Conversion at 25 °C with V = mV / 1000:

```
raw = (133.42*V^3 - 255.86*V^2 + 857.39*V) * 0.5
```

`raw` is mapped to ppm through two calibrated points (raw → ppm): 58.486 → 0.0
(aquades, 142.00 mV) and 388.218 → 500.0 (nominal 500 ppm standard, 1055 mV,
measured 01-01-2027 at 27 °C, steady median 1054–1060 mV). The handheld TDS
meter is not used as the reference: its reading changed whenever the battery
was re-plugged. Below the first point the output is 0; above the second point
the same slope is extrapolated (1.516385 ppm/raw).

`ppm` is clamped to `TDS_VALID_MIN_PPM`–`TDS_VALID_MAX_PPM` (0–1000 ppm). With a valid DS18B20
reading, the deviation above the zero anchor `(raw - TDS_CAL_RAW_A)` is scaled from the 27 °C
calibration point to the measured temperature using the 2%/°C coefficient
(`TDS_TEMP_COEFF = 0.02`, `TDS_TEMP_CAL_C = 27.0`) before the linear map; without a valid
temperature the raw value is used unchanged (old 27 °C behaviour). The constants live in
`config.h`:

```c
#define PIN_TDS_ADC 35
#define TDS_INTERVAL_MS 3000UL
#define TDS_SAMPLES 5
#define TDS_ADC_MIN_MV 80
#define TDS_ADC_MAX_MV 2300
#define TDS_VALID_MIN_PPM 0.0f
#define TDS_VALID_MAX_PPM 1000.0f
#define TDS_CAL_RAW_A 58.486f    // 142.00 mV  -> TDS_CAL_PPM_A (aquades)
#define TDS_CAL_PPM_A 0.0f
#define TDS_CAL_RAW_B 388.218f   // 1055 mV    -> TDS_CAL_PPM_B (500 ppm, 27 C)
#define TDS_CAL_PPM_B 500.0f
```

Pin voltages outside `TDS_ADC_MIN_MV`–`TDS_ADC_MAX_MV` (80–2300 mV) are treated as a missing
module or wiring fault: the median history is reset (`resetTdsFilter()`) and the reading is
invalid with ppm -1; the firmware then prints
`[tds] tidak valid (<mV> mV) — cek VCC 3.3-5V/GND/AOUT` and omits `tds_ppm`/`tds_mv` from
telemetry. The 80 mV lower bound rejects floating/disconnected 0 mV inputs while aquades
142 mV remains valid; the 2300 mV upper bound is the 2.3 V AOUT maximum.
`TDS_CAL_RAW_A/B` and `TDS_CAL_PPM_A/B` are the two-point linear calibration
(01-01-2027) between the 25 °C polynomial raw value and nominal buffer ppm.
Pre-2027 calibration points anchored to the handheld meter (353/486 ppm) are
superseded; the meter was discarded as a reference because its readings changed
on battery re-plug.

Validation status (01-01-2027): aquades 142 mV → 0 ppm; nominal 500 ppm standard
at 27 °C → steady 1054–1060 mV, mapped to 500 ppm. Single nominal point only;
multi-point validation and temperature compensation are not done.

**Publishes**

| Topic | Payload |
|---|---|
| `feeder/<device-id>/status` | `online` (retained birth); LWT `offline` (retained) registered at connect |
| `feeder/<device-id>/telemetry` | `{"device","state","distance_cm","feed_level_pct","ph","ph_mv","tds_ppm","tds_mv","ts"}` every 15 s (`distance_cm`, `ph`/`ph_mv` and `tds_ppm`/`tds_mv` are omitted when their reading is invalid) — `tds_ppm` has one decimal, `tds_mv` is the integer GPIO35 pin voltage in mV (no scaling) |
| `feeder/<device-id>/ack` | `{"command_id","result","message","ts"}` — one for **every** command |
| `feeder/<device-id>/state` | `{"event":"scheduled_feed","portions","feed_time","distance_cm","ts"}` after a local scheduled feed; `{"event":"boot","device","reset_reason","ts"}` once per boot after MQTT connects (non-retained; `ts` only when the clock is valid) |

Example TDS fields: `"tds_ppm": 468.5, "tds_mv": 1000` (1000 mV → raw 367.475 → 468.5 ppm
on the two-point linear calibration, slope 1.516385 ppm/raw).

**Subscribes** `feeder/<device-id>/command` and ignores everything else (the embedded broker can
deliver retained messages of other topics).

**Command handling**

| `type` | Behaviour | ack |
|---|---|---|
| `manual_feed` | queues `portions` (1–10) on the stepper gate | after the last portion: `ok`, `error_busy`, `error_stepper`, `error_low_level` |
| `stepper_test` | moves the gate to `payload.angle` (only `0` or `45`; a wiring/mechanics check, not gated by the hopper level) | `ok` / `error_bad_payload` / `error_busy` / `error_stepper` |
| `set_schedule` | stores up to 8 schedules in NVS, replaces the previous set | `ok` / `error_bad_payload` |
| `set_threshold` | stores `threshold_pct` in NVS | `ok` / `error_bad_payload` |
| `set_rtc` | local wall-clock `YYYY-MM-DDTHH:MM:SS` → DS3231 (falls back to a RAM clock) | `ok` |
| `get_state` | compact JSON snapshot in `message` (includes `reset_reason`) | `ok` |

The 28BYJ-48 uses the full-step two-coil sequence IN1..IN4 = `1100`, `0110`, `0011`, `1001`;
256 steps (`STEPPER_OPEN_STEPS`) at 2 ms/step (`STEPPER_STEP_MS`) open 45°
(`STEPPER_OPEN_DEG`) = 512 ms travel; closing is the reverse 512 ms. The step counter counts
2048 full steps/rev (`STEPPER_STEPS_PER_REV`, internal 1:64 gearbox). A **portion** = open
(512 ms), dwell open (`PORTION_OPEN_MS` = 1000 ms), close (512 ms), settle
(`STEPPER_SETTLE_MS` = 300 ms), then wait `PORTION_GAP_MS` = 200 ms before the next portion.
One portion cycle = 2324 ms; 2 portions = 4848 ms; 10 portions = 25040 ms, under the 30 s ack
timeout. Tune in `config.h`.

Schedules run **on the device**: once the RTC is valid, each stored `feed_time` fires within the
first 60 seconds of its minute, at most once per calendar day (tracked in NVS), and is skipped when
the hopper reads empty. A completed scheduled feed is reported on the `state` topic so the
dashboard History tab records it as *Terjadwal*.

### pH calibration workflow (three buffers: 4.01, 6.86, 9.18)

Use fresh pH 4.01, 6.86 and 9.18 buffer solutions at room temperature (~25 °C; the firmware
compensates Nernst slope with the DS18B20 using `PH_CAL_TEMP_C = 25.0` as calibration
temperature). Three clean cups, distilled water for rinsing, and a lint-free tissue are enough.
Calibrate before settling on the final probe or when readings drift.

1. Wire the board per the table above; power it from 5 V with a common ground. With a probe in
   a pH 7-ish buffer, a multimeter on AOUT should read about 2.5 V.
2. Flash and open Serial at 115200. Confirm `[ph] ADC siap di GPIO34`; every 3 s the monitor
   prints `[ph] <mV> mV -> <pH> pH` (the mV is the running median of the last 5 ADC samples).
3. Rinse the probe with distilled water and blot it dry. Immerse the bulb and reference
   junction in **pH 6.86** buffer, wait 60–90 s for stabilisation, then record 10 consecutive
   `[ph]` lines. Take the median of their mV values.
4. Rinse, blot, and repeat step 3 in **pH 4.01**, then in **pH 9.18**. Do not pour used buffer
   back into the bottle.
5. Put the three medians into `config.h` (the reference pH values are already there):
   `PH_CAL_MV_A` for 6.86, `PH_CAL_MV_B` for 4.01, `PH_CAL_MV_C` for 9.18, then compile and
   flash.
6. Verify: rinse and re-immerse in each buffer and check the printed `[ph]` value against the
   buffer label within ±0.10 pH. Record the 10 readings per buffer in `Data Uji Excel.xlsx`,
   sheet `Kalibrasi pH` (separate from the two-point `pH` test sheet).
7. If a buffer reads outside ±0.10 pH, check buffer freshness, probe cleanliness, air bubbles,
   and probe condition; repeat from step 3. Store the probe wet in KCl storage solution, never
   dry, and re-check calibration when readings drift.

### TDS calibration workflow

1. Wire the sensor per the table above: VCC to 3.3–5.5 V, GND common, AOUT **directly to
   GPIO 35**. Remove any old 10 kΩ / 20 kΩ divider — there is no divider and no voltage scaling.
   Fit the 100 nF bypass at the module. With the probe in a reference solution a multimeter on
   AOUT reads between 0 and 2.3 V.
2. Flash and confirm `[tds] ADC siap di GPIO35`, then watch `[tds] <mV> mV -> <ppm> ppm` every
   3 s. The printed mV is the GPIO 35 pin voltage (no scaling); ppm is one decimal.
3. Prepare reference solutions (aquades 0 ppm and a nominal calibration standard such as
   500 ppm), immerse the probe, wait for the printed mV/ppm and `[temp]` to stabilize and
   record about ten lines per solution. Do not use a handheld TDS meter as the reference;
   use the nominal buffer value and record solution temperature.
4. Convert each recorded mV to `raw` with the polynomial above and put the two (raw, ppm)
   pairs into `TDS_CAL_RAW_A/B` and `TDS_CAL_PPM_A/B` in `config.h`; record the anchor
   temperature in `TDS_TEMP_CAL_C` (currently 27.0 °C) and reflash.
5. Verify at 0/100/250/500 ppm against the `TDS` test sheet: pass limits are average error
   ≤ 5% and maximum absolute error ≤ 100 ppm (0 ppm judged by absolute error); the response
   target is 500 ppm ± 50 ppm over 120 s, and 10 consecutive readings must be stable. Record the
   reference solution and its temperature in the sheet.
6. Temperature compensation requires a valid DS18B20 reading (`[temp]` prints on GPIO4); if the
   sensor is missing or invalid the firmware falls back to the raw calibration at `TDS_TEMP_CAL_C`.
   Keep the probe electrodes clean and free of air bubbles; both shift the reading without
   changing the calibration.

## Watchdog and reset

- `LOOP_WDT_TIMEOUT_MS` = `30000UL`: `loop()` is subscribed to the ESP-IDF task watchdog with
  `esp_task_wdt_reconfigure()` + `enableLoopWDT()`. A hung `loop()` for 30 s triggers a
  task-watchdog panic reset. Core 0 idle-task monitoring and panic reset stay enabled.
- Network calls stay below the watchdog window: `MQTT_SOCKET_TIMEOUT_SEC` = 5 (PubSubClient
  socket timeout) and `MQTT_TLS_HANDSHAKE_TIMEOUT_SEC` = 10 (TLS handshake timeout).
- At boot the firmware logs the reset reason to serial. After MQTT connects it publishes one
  non-retained `state` event, once per boot:
  `{"event":"boot","device":"...","reset_reason":"...","ts":"..."}` (`ts` only when the clock is
  valid). `get_state` snapshots also include `reset_reason`.

Reset reason strings:

| String | Reset reason |
|---|---|
| `poweron` | power-on reset |
| `external` | external pin reset |
| `software` | software reset |
| `panic` | panic / exception |
| `int_wdt` | interrupt watchdog |
| `task_wdt` | task watchdog |
| `wdt` | other watchdog reset |
| `deepsleep` | deep-sleep wake |
| `brownout` | brownout |
| `sdio` | SDIO reset |
| `usb` | USB reset |
| `jtag` | JTAG reset |
| `efuse` | eFuse error |
| `power_glitch` | power glitch |
| `cpu_lockup` | CPU lockup |
| `unknown` | unmapped value |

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
| 28BYJ-48 + ULN2003 | no electrical detection; firmware treats the stepper as ready after boot, so `manual_feed` and schedules still run (a disconnected motor simply does not move) |
| DS3231 | `set_rtc` still works but the clock dies on reboot; schedules run only after a `set_rtc` |
| pH V2 | no `ph`/`ph_mv` in telemetry (voltage outside 100–3200 mV); everything else works |
| TDS | no `tds_ppm`/`tds_mv` (pin outside 80–2300 mV, median history reset, invalid ppm -1); everything else works |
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
| Readings drift while the gate moves | motor current spike with no bypass capacitor; measure only while idle (firmware skips `sensorTick` during a feed), fit the C1 470–1000 µF bulk across motor +5V/GND near the driver and the C2/C3 100 nF bypass at each analog module (plus C4 100 nF at the driver) |
| ESP32 reboots when the stepper moves | motor/driver on a weak 5 V rail or missing bulk capacitance — use an external 5 V supply with a shared ground, C1 470–1000 µF across motor +5V/GND, and C4 100 nF at the driver |
| LCD blank | backlight pot on the PCF8574 backpack, wrong address (scan prints it), or SDA/SCL swapped |
| Clock resets on power loss | DS3231 backup cell missing or dead (CR2032) |
| `[ph] ... 0 mV` or always invalid | pH board not powered, AOUT on the wrong pin, or no common ground |
| pH stuck at ~7.00 after calibration | `PH_CAL_MV_A/B/C` still at the nominal defaults — measure the buffers and reflash |
| pH jumps while the stepper moves | 5 V rail dips; fit the C2 100 nF ceramic at the pH board, C4 100 nF at the ULN2003, keep AOUT away from motor/driver wiring, or power the motor from a separate 5 V supply with common ground |
| pH drifts over hours | probe contaminated or stored dry; rinse and keep the tip in KCl storage solution |
| `[tds] ... 0 mV` or always invalid | sensor not powered (needs 3.3–5.5 V), AOUT on the wrong pin, no common ground, or the old 10 kΩ / 20 kΩ divider still fitted (remove it) |
| TDS reads a constant 0 ppm or far too low | old 10 kΩ / 20 kΩ divider still on AOUT (remove it), `TDS_CAL_*` calibration points wrong, or VCC/GND/AOUT swapped — check with a multimeter: AOUT must read 0–2.3 V at GPIO 35 |
| TDS jumps when the stepper moves | supply rail dips; fit the C3 100 nF ceramic at the module, C4 100 nF at the ULN2003, keep AOUT wiring away from motor leads, and power the motor separately with common ground |
| 28BYJ-48 does not move or only vibrates | check IN1..IN4 to GPIO 25/26/27/32, ULN2003 pin 8 GND common, pin 9 COM to motor +5V, motor red to +5V, motor coils to OUT1..OUT4, and 3.3 V logic high is accepted |
| Stepper moves wrong direction or angle | 45° open = 256 full steps at 2 ms/step = 512 ms; check `STEPPER_OPEN_STEPS`, `STEPPER_OPEN_DEG`, `STEPPER_STEP_MS`, and the sequence `1100`, `0110`, `0011`, `1001` |
| `stepper_test` acks `error_stepper` | stepper outputs not initialized (no electrical detection; reboot and check the `[stepper] siap ...` boot line) |
| TDS drifts over hours | probe electrodes fouled or air bubbles; clean and rinse the probe, re-check calibration — check `[temp]` on GPIO4 is valid (compensation falls back to raw if DS18B20 is missing/invalid) |
| `[temp] DS18B20 tidak terdeteksi` | check VDD=3V3 (not 5 V), GND, DQ=GPIO4, and R3 ∥ R4 = two 10 kΩ parallel (5 kΩ) pull-up from DQ to 3V3 |
