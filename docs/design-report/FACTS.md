# FACTS — nilai acuan untuk semua diagram dan bab

Berkas kerja internal (bukan bagian PDF). Setiap angka di sini sudah diverifikasi terhadap kode.
**Jangan mengarang nilai.** Kalau ragu, buka berkas sumber yang ditunjuk.

Sumber utama:
- `firmware/esp32_feeder/config.h`
- `firmware/esp32_feeder/esp32_feeder.ino`
- `firmware/esp32_feeder/net.cpp`, `hw.cpp`, `protocol.cpp`
- `dashboard/commands.py`, `handlers.py`, `mqtt.py`, `runtime.py`, `db.py`, `config.py`
- `database/schema.sql`

---

## 1. Identitas

| Item | Nilai |
|---|---|
| Firmware | `1.0.0` |
| Papan | ESP32-WROOM-32 DevKit V1, 30 pin |
| Inti Arduino | esp32 3.3.12, FQBN `esp32:esp32:esp32:UploadSpeed=115200`, `-Os` |
| Serial | 115200 baud |
| Prefix topik | `feeder-ayurahmaw` |
| Device id | `<prefix>-<3 byte MAC terakhir>`, contoh `feeder-64008c`; `DEVICE_ID_OVERRIDE` bisa memaksa |
| Device seed di DB | `feeder01` ("Feeder Kolam 1") |
| NVS namespace | `feeder` |

Topik lengkap = `feeder-ayurahmaw/<device_id>/<kind>`.

---

## 2. Pin (config.h)

| Makro | GPIO | Fungsi |
|---|---|---|
| `PIN_SERVO` | 13 | sinyal PWM SG90 |
| `PIN_TRIG` | 5 | trigger HC-SR04 |
| `PIN_ECHO` | 18 | echo HC-SR04 (lewat pembagi 1k/2k) |
| `PIN_SDA` | 21 | I²C SDA (DS3231 + LCD) |
| `PIN_SCL` | 22 | I²C SCL |
| `PIN_PH_ADC` | 34 | AOUT probe pH V2 (ADC1, input-only, tanpa divider) |
| `PIN_TDS_ADC` | 35 | AOUT sensor TDS analog (ADC1, input-only, tanpa divider) |

I²C: 100 kHz (tidak ada `Wire.setClock()`), alamat DS3231 `0x68`, LCD PCF8574 `0x27` (alternatif `0x3F`).

Pin yang **tidak dipakai**: 2, 4, 12, 14, 15, 16, 17, 19, 23, 25, 26, 27, 32, 33, 36, 39.
Pin **terlarang**: 6–11 (flash SPI), 1/3 (UART0 ke CH340), 0/2/12/15 (boot strapping, 2 = LED onboard).
34–39 **input-only**: boleh untuk ADC (34/35 sudah dipakai), tidak untuk output. 20/24/28–31 tidak ada di modul 30 pin.

---

## 3. Kalibrasi (config.h — acuan resmi)

- `HOPPER_FULL_CM` = **3.0**
- `HOPPER_EMPTY_CM` = **17.0**
- `MAX_DISTANCE_CM` = 40.0
- span = 14.0 cm
- `pct = (empty - d) / (empty - full) × 100`, dibatasi 0..100
- contoh: d = 3.0 cm → 100 %; d = 10.0 cm → 50 %; d = 17.0 cm → 0 %

Nilai lama 5.0/25.0 sudah **tidak dipakai** (dimigrasi 2026-11-19).

### 3.1 pH (DFRobot Gravity Analog pH V2)

- `PIN_PH_ADC` = 34 (ADC1_CH6), `PIN_TDS_ADC` = 35 (ADC1_CH7).
- `PH_INTERVAL_MS` = 3000, `PH_SAMPLES` = 5 → median 15 detik.
- Kalibrasi tiga titik (buffer nominal 4.01/6.86/9.18; pH referensi dari pH meter
  4.00/6.85/9.09 pada buffer 9.18 baru; uji 2026-12-26, VCC 5 V tanpa kapasitor,
  median 10 bacaan):
  `PH_CAL_PH_A` = 6.85 @ `PH_CAL_MV_A` = 1698.0 mV (titik batas segmen);
  `PH_CAL_PH_B` = 4.00 @ `PH_CAL_MV_B` = 2087.0 mV;
  `PH_CAL_PH_C` = 9.09 @ `PH_CAL_MV_C` = 1275.0 mV (30 bacaan stabil).
- Konversi piecewise-linear di `PH_CAL_MV_A`: segmen asam 4.00–6.85
  (slope ≈ -136,49 mV/pH) untuk mV ≥ 1698, segmen basa 6.85–9.09
  (slope ≈ -188,84 mV/pH) untuk mV < 1698; luar rentang diekstrapolasi.
- Kecocokan model tiga titik: rata-rata error rate 0,47%, error absolut maksimum
  0,081 pH → status KONSISTEN.
- Tabel uji terpisah: `Data Uji Excel.xlsx`, sheet `Kalibrasi pH`.
- `PH_ADC_MIN_MV` = 100, `PH_ADC_MAX_MV` = 3200; di luar itu `ph`/`ph_mv` dihilangkan.
- Tidak ada pengukuran/kompensasi suhu.

### 3.2 TDS — sensor TDS analog (SEN0244)

- Label komponen: `sensor TDS analog (SEN0244)`, DFRobot Gravity Analog TDS Sensor
  SEN0244: suplai 3.3–5.5 V, keluaran analog 0–2.3 V, rentang 0–1000 ppm,
  akurasi ±10% F.S. pada 25 °C, tanpa sensor suhu.
- `PIN_TDS_ADC` = 35 (ADC1_CH7). `AOUT` masuk **langsung** ke GPIO35 tanpa divider;
  tidak ada pembagi tegangan dan tidak ada skala balik di firmware.
- `TDS_INTERVAL_MS` = 3000, `TDS_SAMPLES` = 5 → median 15 detik.
- `TDS_ADC_MIN_MV` = 80, `TDS_ADC_MAX_MV` = 2300 (tegangan pin, tanpa skala).
  Batas bawah 80 mV menolak input mengambang/0 mV (aquades 142,00 mV tetap valid);
  batas atas 2300 mV = AOUT maksimum 2,3 V. Tegangan di luar rentang dianggap modul
  tidak terpasang/wiring fault: riwayat median dikosongkan (`resetTdsFilter()`) dan
  pembacaan invalid dengan ppm -1, sehingga `tds_ppm`/`tds_mv` dihilangkan.
- Konversi pada 25 °C, dengan `V = mV/1000`:
  `raw = (133.42*V^3 - 255.86*V^2 + 857.39*V) * 0.5`;
  lalu `raw` dipetakan ke ppm secara piecewise-linear melalui tiga titik kalibrasi
  30-12-2026 (raw → ppm): 58.486 → 0.0 (aquades, 142,00 mV); 323.667507 → 353.0
  (larutan nominal 359 ppm, 880,07 mV, kalibrasi ulang 16:40 dengan TDS meter
  353 ppm); 393.600837 → 486.0 (larutan nominal 500 ppm, 1069,07 mV, kalibrasi
  ulang 17:06 dengan TDS meter 486 ppm). Acuan B = pembacaan TDS meter 353 ppm pada
  larutan nominal 359 ppm (capture live 16:40: 15 bacaan, rata-rata 880,07 mV,
  SD 0,96 mV); acuan C = pembacaan TDS meter 486 ppm pada larutan nominal 500 ppm
  yang masih valid (bacaan meter pada sesi sebelumnya 465–487); aquades: 0/0.
  Titik B lama 338.004 → 351.14 (919,83 mV; acuan rata-rata
  353/352/350/352/351/350/350 = 351.14) dan titik C lama 377.474597 → 480.444
  (1026,67 mV) sudah digantikan dan merupakan data historis/pre-rekalibrasi.
  Di bawah titik A hasil 0; di atas titik C diekstrapolasi memakai segmen B–C
  (slope 1.901811 ppm/raw); hasil dibatasi `TDS_VALID_MIN_PPM` = 0.0 …
  `TDS_VALID_MAX_PPM` = 1000.0.
- Contoh: 1000 mV (`V` = 1.000) → raw 367.475 → 436.31 ppm (≈ 436.3) pada
  segmen B–C (slope 1.901811 ppm/raw). (raw 367.647 adalah 1000,46 mV →
  ≈ 436.64 ppm.)
- Status uji 30-12-2026: kalibrasi ulang B 16:40 (15 bacaan 880,07 mV, SD 0,96) lalu
  validasi pasca-flash 16:42:11–16:42:38, 10 bacaan 353,8/353,8/351,5/350,1/351,5/
  351,5/351,5/353,0/353,0/352,5 ppm, rata-rata 352,22 ppm terhadap 353 ppm, SD 1,20,
  galat rerata bertanda -0,78 ppm (-0,221%), MAE 0,312%, galat maksimum 0,822%
  (lulus 5%). Kalibrasi ulang C 17:06 (larutan 500 ppm masih valid; TDS meter
  486 ppm) lalu validasi pasca-flash 17:09:13–17:09:40, 10 bacaan
  486,0/485,2/484,5/485,2/483,0/483,0/484,5/484,5/481,6/481,6 ppm, rata-rata
  483,91 ppm terhadap 486 ppm, SD 1,53, galat rerata bertanda -2,09 ppm (-0,430%),
  MAE 0,430%, galat maksimum 0,905% (lulus 5%). Aquades tetap 142 mV → 0.0 ppm.
  Konflik historis 14:06 500 ppm (971,33 mV/480,60 ppm) terprediksi 416,09 ppm
  (-13,42%) dengan kalibrasi saat ini dan belum terselesaikan; perlu sesi baru
  suhu terkontrol. Riwayat 1000,46 mV/458 ppm terprediksi 436,64 ppm (-4,66%).
  Window 500 ppm 15:54 (1024,08 mV) dan 16:22 (1013,90 mV), data statis 359 ppm
  14:49/15:10, serta live 500 ppm 15:43 dengan C lama adalah
  pre-rekalibrasi/historis. Suhu larutan pada titik aktif tidak tercatat; tidak ada
  kompensasi suhu. Validasi multi-titik 0/100/250/500 ppm belum lengkap; belum ada
  validasi multi-titik final. Audit konsistensi 30-12-2026: konstanta kalibrasi aktif
  tidak diubah; bacaan live 359 ppm 1013 mV → 445,7 ppm terhadap acuan 353 ppm
  (+26,26%) tidak dapat diperbaiki dengan kalibrasi statis; verifikasi
  suhu/probe/referensi masih tertunda dan sensor belum dinyatakan konsisten/tervalidasi.
- Ambang default platform `devices.tds_max_ppm` = 500 ppm.

---

## 4. Timing (config.h)

| Makro | Nilai | Arti |
|---|---|---|
| `PORTION_OPEN_MS` | 1000 ms | gate terbuka per porsi |
| `SERVO_SETTLE_MS` | 300 ms | jeda setelah menutup gate |
| `PORTION_GAP_MS` | 200 ms | jeda antar porsi |
| `TELEMETRY_INTERVAL_MS` | 15000 ms | publish telemetry |
| `SENSOR_INTERVAL_MS` | 2000 ms | sampling HC-SR04 |
| `PH_INTERVAL_MS` | 3000 ms | sampling ADC probe pH |
| `TDS_INTERVAL_MS` | 3000 ms | sampling ADC sensor TDS |
| `DISPLAY_INTERVAL_MS` | 500 ms | refresh LCD |
| `DISPLAY_PAGE_MS` | 4000 ms | ganti halaman LCD saat ada error |
| `MQTT_RETRY_MS` | 5000 ms | jeda percobaan connect |
| keepalive MQTT | 60 s | `setKeepAlive(60)` |
| `MQTT_SOCKET_TIMEOUT_SEC` | 5 s | socket timeout PubSubClient |
| `MQTT_TLS_HANDSHAKE_TIMEOUT_SEC` | 10 s | batas handshake TLS; di bawah WDT |
| `LOOP_WDT_TIMEOUT_MS` | 30000 ms | task watchdog `loop()`; hang → reset |
| `SCHEDULE_WINDOW_SEC` | 60 s | jendela eksekusi jadwal |
| `MAX_SCHEDULES` | 8 | |
| NTP min epoch | 1600000000 | |
| offset NTP | +25200 s (UTC+7, WIB) | |

Siklus per porsi = 1000 + 300 = **1300 ms**, plus 200 ms antar porsi.
N porsi ≈ N×1300 + (N−1)×200 ms → 1 porsi 1300 ms, 2 porsi 2800 ms, 10 porsi 14800 ms.

Servo: 50 Hz, pulsa 500–2400 µs, 0° = tutup, 90° = buka. SG90 stall ≈ 700 mA @ 5 V.

---

## 5. Buffer & NVS

- `MQTT_BUFFER_SIZE` = 1024 B
- `COMMAND_QUEUE_SIZE` = 4 (ring buffer, satu perintah di-pop per iterasi `loop()`)
- Reserve JSON: telemetry 448 B, state 256 B, ack 512 B
- `DEFAULT_THRESHOLD_PCT` = 20
- NVS keys: `threshold` (Int), `fireDate` (UInt, `y*10000+mo*100+d`), `fireMask` (UInt bitmask),
  `schedules` (String JSON array)

---

## 6. State machine gate (esp32_feeder.ino)

`enum FeedPhase { FEED_IDLE, FEED_OPEN, FEED_CLOSING, FEED_GAP }`

| Dari | Ke | Kondisi | Aksi |
|---|---|---|---|
| IDLE | OPEN | `feedStart()` dipanggil, `phase==IDLE`, servo siap | `servoOpen()`, `phaseAt=now` |
| OPEN | CLOSING | `now-phaseAt >= 1000` | `servoClose()`, `phaseAt=now` |
| CLOSING | GAP | `now-phaseAt >= 300` dan `--jobRemaining > 0` | `phaseAt=now` |
| CLOSING | IDLE | `now-phaseAt >= 300` dan `jobRemaining == 0` | `finishFeed()` |
| GAP | OPEN | `now-phaseAt >= 200` | `servoOpen()`, `phaseAt=now` |

`finishFeed()`: servo close → ukur jarak → kalau dijadwalkan, publish `state` (`scheduled_feed`) lalu
telemetry; kalau manual, publish telemetry lalu ack.

---

## 7. Main loop (tanpa `delay()`)

```
setup():
  Serial.begin(115200) — delay 300 ms
  loop WDT: esp_task_wdt_reconfigure(LOOP_WDT_TIMEOUT_MS = 30000) + enableLoopWDT();
            monitoring idle task CPU0 tetap, panic reset aktif
  reset reason boot dicatat ke serial
  hw::begin(): I2C scan, ADC pH (GPIO34) + ADC TDS (GPIO35), 12-bit, 12 dB,
               TRIG/ECHO, servo attach (closed), DS3231 probe, LCD probe 0x27→0x3F
  proto::begin(): NVS load threshold, fireDate, fireMask, schedules
  net::begin(): WiFi STA, device id dari MAC, hostname, scan, client.setServer, buffer 1024,
                keepAlive 60, socketTimeout 5, TLS handshake timeout 10, callback
  splash LCD 3000 ms, ukur pH, ukur TDS, ukur jarak

loop():
  net::tick()
  (rising edge MQTT)  -> state boot (sekali per boot, non-retained); publishTelemetry()
  (rising edge WiFi)  -> ntpStart()
  commandTick()  1 perintah per iterasi
  ntpTick()
  feedTick()
  sensorTick()   2000 ms
  phTick()       3000 ms
  tdsTick()      3000 ms
  scheduleTick() 1000 ms
  telemetryTick() 15000 ms
  displayTick()  500 ms
```

Watchdog: `loop()` terdaftar di task watchdog ESP-IDF (`esp_task_wdt_reconfigure` +
`enableLoopWDT`, timeout 30000 ms); hang → reset. Monitoring idle task CPU0 tetap aktif dan
panic reset aktif. Socket timeout 5 s dan TLS handshake timeout 10 s menjaga panggilan jaringan
tetap di bawah timeout WDT.

Boot: reset reason dicatat ke serial saat boot; setelah MQTT tersambung, satu event `state`
`boot` (non-retained, sekali per boot) dikirim sebelum telemetry awal. `get_state` menyertakan
`reset_reason` di snapshot.

Handler `handle_state`:
- `scheduled_feed`: INSERT `feeding_logs` (trigger `scheduled`, level sebelum/sesudah, tanpa
  `command_id`), lalu `touch_device` online dan log.
- `boot`: `touch_device` online (perbarui `is_online`, `last_seen_at`) dan log
  `device <device_code> boot: reset_reason=<reason>`; tidak menambah baris tabel.
- Event lain: hanya dicatat ke log lalu diabaikan.

---

## 8. Topik & payload

| Kind | Arah | Retain | QoS | Payload |
|---|---|---|---|---|
| `status` | device → platform | **ya** | 0 | string `online` (birth) / `offline` (LWT) |
| `telemetry` | device → platform | tidak | 0 | JSON |
| `ack` | device → platform | tidak | 0 | JSON |
| `state` | device → platform | tidak | 0 | JSON (`scheduled_feed`, `boot`) |
| `command` | platform → device | tidak | 1 (subscribe) | JSON |

telemetry:
```json
{"device":"feeder-64008c","state":"idle","distance_cm":10.0,"feed_level_pct":50,"ph":7.02,"ph_mv":1523,"tds_ppm":436.3,"tds_mv":1000,"ts":"2026-11-19T13:00:00"}
```
`state` ∈ `idle|feeding|error` (`error` bila jarak invalid). Field dihilangkan bila tidak diketahui.
`ph`/`ph_mv` opsional (hilang bila probe invalid). `tds_ppm` (dibulatkan satu desimal;
parser menerima alias `tds` dan `ppm`, batas 0–1000) serta `tds_mv` (integer mV terukur
di GPIO35 tanpa skala; alias `tdsMv`) opsional (hilang bila tegangan pin di luar
80–2300 mV; di luar rentang riwayat median dikosongkan dan pembacaan invalid ppm -1).
Keempatnya disimpan di tabel `telemetry`.

ack:
```json
{"command_id":"cmd-…","result":"ok","message":"feeding 2 portions","ts":"…"}
```
`result`: `ok`, `error_bad_payload`, `error_busy`, `error_servo`, `error_low_level`, `error_unknown_type`.

state:
```json
{"event":"scheduled_feed","device":"…","portions":2,"feed_time":"07:00:00","distance_cm":14.8,"ts":"…"}
```
boot:
```json
{"event":"boot","device":"…","reset_reason":"task_wdt","ts":"…"}
```
Event `boot` dikirim sekali per boot setelah MQTT tersambung (non-retained); `ts` hanya ada bila
jam valid. Reset reason: `poweron`, `external`, `software`, `panic`, `int_wdt`, `task_wdt`,
`wdt`, `deepsleep`, `brownout`, `sdio`, `usb`, `jtag`, `efuse`, `power_glitch`, `cpu_lockup`,
`unknown`.

command:
```json
{"command_id":"cmd-…","type":"manual_feed","payload":{"portions":2},"timestamp":"…"}
```

Tipe command dan ack yang diharapkan:

| type | payload | guard (urutan) | ack sukses |
|---|---|---|---|
| `servo_test` | `{"angle":0\|90}` | angle≠0/90 → `error_bad_payload`; sibuk → `error_busy`; servo mati → `error_servo` | `ok`, "servo 90 deg" |
| `manual_feed` | `{"portions":1..10}` | sibuk → `error_busy`; servo mati → `error_servo`; level 0 → `error_low_level` | `ok` setelah porsi terakhir |
| `set_schedule` | `{"schedules":[…]}` | parse gagal → `error_bad_payload` | `ok`, "schedules stored: N" |
| `set_threshold` | `{"threshold_pct":0..100}` | di luar 0..100 → `error_bad_payload` | `ok`, "threshold N%" |
| `set_rtc` | `{"datetime":"YYYY-MM-DDTHH:MM:SS"}` | parse gagal → `error_bad_payload` | `ok`, "rtc set" |
| `get_state` | `{}` | — | `ok` + snapshot JSON di `message` (termasuk `reset_reason`) |

Snapshot `get_state` (`stateSnapshotJson`): `state`, `distance_cm`, `feed_level_pct`, `ph`,
`ph_mv`, `tds_ppm`, `tds_mv`, `rtc` (bila jam valid), `threshold`, `schedules`, `rssi`, `fw`,
`reset_reason`; field sensor hilang bila tidak valid.

Firmware mengabaikan semua pesan yang topiknya bukan `command` (broker tertanam bisa mengirim
retained milik topik lain).

---

## 9. Platform (dashboard)

Thread: main Streamlit, `amqtt-broker` (daemon, asyncio), paho network thread, `timeout-sweeper`.

| Parameter | Nilai |
|---|---|
| broker bind | `0.0.0.0:1883`, anonim |
| mode broker | `embedded` / `existing` (port 1883 sudah dipakai) / `external` (`EMBED_BROKER=false`) |
| `COMMAND_TIMEOUT_SEC` | 30 s |
| `SWEEP_INTERVAL_MS` | 10 000 ms |
| `DEVICE_OFFLINE_SEC` | 45 s |
| `LIVE_TAIL_SIZE` | 200 |
| client id worker | `feeder-dashboard` |
| subscribe | `<prefix>/+/telemetry`, `+/ack`, `+/status`, `+/state` |
| publish | `<prefix>/<device>/command` QoS 1 |
| Streamlit | 1.64.0 lokal, minimum 1.50 |
| Python | 3.14 |

6 halaman: `status`, `live`, `alerts`, `history`, `schedules`, `control`.

Alur perintah:
`actions.client_command` → `commands.send_command` → `BEGIN IMMEDIATE` (`INSERT commands` status `sent`,
`INSERT feeding_logs` pending untuk `manual_feed`) → publish QoS 1 → ack masuk →
`handlers.handle_ack` → `db.apply_ack` → `command success/failed`; tanpa ack 30 s → sweeper
menandai `timeout`.

Alert (`handlers.evaluate_feed_alerts`): `pct <= 0` → `feed_empty` (critical);
`0 < pct <= threshold` → `feed_low` (warning); selain itu keduanya ditutup. Anti-spam:
`has_open_notification` sebelum insert.

Alert kualitas air (`handlers.evaluate_water_alerts`, ambang di `devices`, tidak dikirim ke device):
`ph < ph_min` → `ph_low`; `ph > ph_max` → `ph_high`; `tds_ppm > tds_max_ppm` →
`tds_high`; nilai normal menutup notifikasi terkait. Default 6.5 / 8.0 / 500 ppm.
Judul dan pesan alert `tds_high` (Indonesia): judul `TDS terlalu tinggi`, pesan
`TDS {ppm:.1f} ppm melebihi batas {limit:.0f} ppm.`
Halaman Status menampilkan kartu pH & TDS, Live menampilkan grafik keduanya.

---

## 10. Basis data (schema.sql)

6 tabel: `devices`, `telemetry`, `schedules`, `commands`, `feeding_logs`, `notifications`.
1 view: `v_device_status`. 6 index eksplisit. 2 UNIQUE (autoindex): `devices.device_code`,
`commands.command_id`.

Kolom kualitas air:
- `devices.ph_min` 6.5, `devices.ph_max` 8.0, `devices.tds_max_ppm` 500 (ambang platform).
- `telemetry.ph`, `telemetry.ph_mv`, `telemetry.tds_ppm`, `telemetry.tds_mv`.
- `notifications.type` menerima `ph_low`, `ph_high`, `tds_high` (total tujuh nilai).
- View menambah `ph`, `ph_mv`, `tds_ppm`, `tds_mv`, `ph_min`, `ph_max`, `tds_max_ppm`,
  `is_ph_low`, `is_ph_high`, `is_tds_high`.
- Migrasi idempoten untuk DB lama: `ALTER TABLE` kolom baru, rebuild `notifications`
  (CHECK lama; jenis notifikasi lama yang setara dipetakan ke `tds_high`), lalu buat ulang
  view (kolom lama dihapus setelah view dibuat; schema.sql tidak dijalankan pada DB lama).

Kardinalitas:
- `devices` 1 : N `telemetry` (CASCADE)
- `devices` 1 : N `schedules` (CASCADE)
- `devices` 1 : N `commands` (CASCADE)
- `devices` 1 : N `feeding_logs` (CASCADE)
- `devices` 1 : N `notifications` (CASCADE)
- `schedules` 1 : 0..N `feeding_logs` (`schedule_id`, SET NULL) — **selalu NULL saat runtime**
- `commands` 1 : 0..1 `feeding_logs` via `command_id` — **tanpa FK**, korelasi di aplikasi
- `devices` 1 : 1 `v_device_status`

Status perintah: `pending` → `sent` → `success` / `failed` / `timeout` (`pending` tidak pernah ditulis).
Status feeding_log: `pending` → `success` / `failed`.

Temuan (untuk Bab 9, jangan "diperbaiki"):
1. `devices.low_feed_threshold_pct` disimpan & dilaporkan `get_state`, tetapi firmware tidak pernah
   memakainya untuk memicu alert lokal; hanya `feedPct == 0` yang memblokir pemberian pakan.
2. `feeding_logs.schedule_id` tidak pernah diisi (`insert_scheduled_feeding_log` menulis NULL).
3. `commands.status = 'pending'` ada di CHECK dan sweep, tetapi `insert_command` selalu menulis `sent`.
4. `DEVICE_OFFLINE_SEC` (45 s) ada karena broker tertanam tidak menutup sesi client yang diam.
5. `TDS_CAL_RAW_A/B/C` dan `TDS_CAL_PPM_A/B/C` memakai kalibrasi tiga titik
   30-12-2026 (aquades 142,00 mV → 0 ppm; larutan nominal 359 ppm 880,07 mV →
   353,0 ppm pada kalibrasi ulang 16:40; larutan nominal 500 ppm 1069,07 mV →
   486,0 ppm pada kalibrasi ulang 17:06; acuan TDS meter). Titik B lama
   338,004 → 351,14 (919,83 mV) dan titik C lama 377,474597 → 480,444 (1026,67 mV)
   sudah digantikan dan historis/pre-rekalibrasi. Verifikasi pasca-flash 16:42:11–16:42:38:
   aquades 142 mV → 0,0 ppm; 10 bacaan 359 ppm rata-rata 352,22 ppm, SD 1,20,
   galat rerata bertanda -0,78 ppm (-0,221%), MAE 0,312%, galat maksimum 0,822%
   terhadap 353 ppm (lulus 5%). Verifikasi pasca-flash 17:09:13–17:09:40 pada
   larutan 500 ppm yang masih valid (TDS meter 486 ppm): 10 bacaan rata-rata
   483,91 ppm, SD 1,53, galat rerata bertanda -2,09 ppm (-0,430%), MAE 0,430%,
   galat maksimum 0,905% terhadap 486 ppm (lulus 5%). Window 500 ppm 15:54
   (1024,08 mV) dan 16:22 (1013,90 mV) diukur sebelum kalibrasi ulang B/C dan
   historis/pre-rekalibrasi. Konflik historis 14:06 500 ppm (971,33 mV/480,60 ppm)
   terprediksi 416,09 ppm (-13,42%) dan belum terselesaikan; perlu sesi baru suhu
   terkontrol. Suhu larutan tidak tercatat dan tidak dikompensasi. Validasi
   0/100/250/500 ppm belum lengkap; akurasi ±10% F.S. masih spesifikasi modul.

---

## 11. Peringatan penulisan

- Label di dalam diagram: **English**.
- Prosa bab: **Bahasa Indonesia**; istilah teknis tetap English.
- Angka kalibrasi wajib 3.0 / 17.0. `bin/verify-facts.sh` menggagalkan build kalau ada 5.00/25.00.
- Nama makro LaTeX hanya boleh huruf (tidak ada `\I2cClock`; gunakan `\IicClock`).
