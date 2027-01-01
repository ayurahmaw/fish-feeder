# Product Requirements Document (PRD)
## Otomatisasi Internet of Things (IoT) pada Sistem Pemberi Pakan Ikan Aquaponik

> **Status dokumen (2026-10-06):** Tahap 1 (infrastruktur MQTT + simulator) dan sebagian besar
> Tahap 2 (dashboard web + database) **sudah berjalan** — broker MQTT tertanam, worker ingesti,
> SQLite, dan dashboard Streamlit aktif dalam satu proses Python (`dashboard/`). Yang belum:
> firmware ESP32 fisik dan perakitan prototipe akuaponik.
>
> **Dokumen ini adalah satu-satunya sumber acuan (single source of truth).** Seluruh isi
> `DEVICE_PROTOCOL.md`, `DATABASE_PLAN.md`, `DASHBOARD_FLOWCHART.md`, `FLOWCHART_PER_INSTANCE.md`,
> `STARTUP_GUIDE.md`, dan `CHEATSHEET.md` sudah disatukan ke dalam PRD ini (Bagian B–E).
> Berkas-berkas lama tetap ada sebagai arsip/referensi tambahan.

**Daftar Isi**
- **A. Requirements** — §1 Meta · §2 Masalah & Solusi · §3 Scope · §4 Arsitektur · §5 Fitur (FR) · §6 Data & Protokol · §7 Alur & State · §8 Skenario · §9 Non-Fungsional (NFR)
- **B. Design Detail** — §10 Protokol Device · §11 Desain Database
- **C. Flows & Diagrams** — §12 Flowchart per Instance · §13 Skenario (Web → MQTT → DB)
- **D. Traceability & Testing** — §14 Kriteria Penerimaan · §15 Matriks Traceability
- **E. Proyek** — §16 Timeline · §17 Asumsi · §18 Risiko · §19 Operasional · §20 Glossary

---

# BAGIAN A — REQUIREMENTS

## 1. META INFORMATION
- **Project Name:** Rancang Bangun Sistem Monitoring dan Pemberi Pakan Ikan Otomatis pada Aquaponik Menggunakan ESP32 Berbasis IoT
- **Platform:** Web-based Dashboard (Streamlit) & IoT Hardware
- **Core Technologies:** ESP32 (target), MQTT (broker tertanam **amqtt**; Mosquitto opsional), SQLite (tertanam), Python (broker + worker + dashboard), Streamlit, JavaScript (`sim.js` simulator)
- **Target Users:** Pemilik sistem akuaponik/aquarium yang membutuhkan pemantauan dan kontrol pakan jarak jauh.
  - **Persona utama:** pemilik kolam/akuarium rumahan dengan sedikit waktu, ingin pakan terjadwal tanpa harus hadir.
  - **Kebutuhan inti:** tahu sisa pakan tanpa melihat langsung, bisa memberi pakan darurat dari jarak jauh, menerima peringatan saat pakan habis atau perangkat mati.

---

## 2. PROBLEM STATEMENT & SOLUTION
### 2.1 Problems
- **Tantangan Pakan Manual:** Pemberian pakan manual sering tidak tepat waktu dan kuantitas. Pakan berlebih memicu amonia (merusak air), pakan kurang menghambat pertumbuhan ikan.
- **Keterbatasan Pemantauan:** Dibutuhkan sistem yang dapat dipantau dan dikontrol secara jarak jauh (*remote*) secara *real-time*.

### 2.2 Solution
- Membangun otomatisasi berbasis IoT menggunakan mikrokontroler **ESP32** terintegrasi dengan protokol **MQTT** (Publish-Subscribe) yang ringan dan responsif.
- Menyediakan Web Dashboard sentral untuk memantau sisa pakan, mengatur jadwal, memberi pakan manual, dan melihat riwayat secara *real-time*.

---

## 3. SCOPE & CONSTRAINTS (BATASAN MASALAH)
- **In-Scope (Termasuk):**
  - Penambahan mikrokontroler **ESP32** untuk mengendalikan sensor ultrasonik (level pakan) dan motor stepper 28BYJ-48 5VDC melalui driver ULN2003A.
  - Penggunaan protokol komunikasi MQTT dan basis data SQLite (keduanya **tertanam di dalam proses aplikasi**).
  - Pembuatan Web Dashboard untuk: monitoring sisa pakan, notifikasi, kontrol jadwal, pakan manual, dan histori.
  - Implementasi pada prototipe wadah akuaponik sebagai objek uji coba teknis.
- **Out-of-Scope (Tidak Termasuk):**
  - Penelitian terhadap parameter biologis tanaman.
  - Penelitian terhadap tingkat kesehatan ikan.
  - **Keamanan produksi:** autentikasi/TLS pada broker MQTT, multi-user & hak akses, serta deployment cloud (lihat NFR-05).
  - Dukungan multi-device yang teruji (sistem saat ini berjalan untuk 1 device, lihat NFR-06).

---

## 4. SYSTEM ARCHITECTURE
Arsitektur menggunakan pola aliran data *Event-Driven* dua arah melalui MQTT. **Seluruh komponen (broker, worker ingesti, sweeper, database, dashboard) berjalan di dalam satu proses Python** (`dashboard/run.py`).

### 4.1 Block Diagram Flow
1. **Device Level:** ESP32 (target) ATAU `sim.js` (simulator, Node v22). Node-RED (`flows.json`) tersedia sebagai simulator alternatif/legacy.
2. **Communication Layer:** Broker MQTT (`:1883`) — **tertanam (amqtt)**, atau memakai Mosquitto yang sudah jalan jika port 1883 terpakai. Berkomunikasi dua arah (<->) dengan Device.
3. **Logic Layer:**
   - **Worker ingesti** (`mqtt.py` + `handlers.py`) — subscribe `feeder/+/telemetry|ack|status|state`, menulis ke DB, mengevaluasi alert.
   - **Sweeper** (tiap 10 s) — menandai command yang tidak di-ACK sebagai `timeout`.
   - **Commands** (`commands.py`) — menyimpan command lalu publish ke device.
4. **Data Storage:** **SQLite** (`dashboard/feeder.db`, mode WAL) — dibaca/ditulis langsung oleh worker dan UI.
5. **Presentation Layer:** **Streamlit** (`app.py`, `:8501`) membaca DB dan mengirim perintah melalui worker.

```mermaid
flowchart LR
  DEV["sim.js / ESP32"] -- "publish telemetry, ack, status, state" --> BROKER
  CLI["cli.py"] -- "publish command" --> BROKER

  subgraph PROC["Satu proses Python (run.py)"]
    BROKER["Broker MQTT :1883<br/>embedded amqtt ATAU mosquitto"]
    WORKER["Worker paho<br/>subscribe feeder/+/telemetry|ack|status|state"]
    HANDLERS["handlers.py<br/>handle_telemetry / ack / status / state"]
    SWEEPER["Sweeper (10 s)<br/>sweep_timeouts"]
    DB[("SQLite feeder.db<br/>WAL · UTC")]
    UI["Streamlit app.py :8501"]
    BROKER --> WORKER --> HANDLERS
    HANDLERS -- "insert / update" --> DB
    SWEEPER -- "tandai timeout" --> DB
    UI -- "cache_data baca" --> DB
    UI -- "send_command" --> BROKER
    WORKER -- "publish command" --> BROKER
  end

  BROKER -- "deliver command" --> DEV
```

### 4.2 Hardware Components
- Mikrokontroler: ESP32
- Sensor: Sensor Ultrasonik HC-SR04 (TRIG GPIO5, ECHO GPIO18 dengan pembagi tegangan R1 1 kΩ / R2 2 kΩ ke 3,3 V) — pengukur jarak ke permukaan pakan → dikonversi ke level/sisa pakan
- Sensor kualitas air (monitoring saja): probe pH DFRobot Gravity V2 (GPIO34) dan sensor TDS analog DFRobot Gravity Analog TDS (SEN0244) di GPIO35 (ADC1_CH7) — AOUT 0–2,3 V masuk langsung tanpa pembagi, catu 3,3–5,5 V; spesifikasi acuan modul TDS analog: rentang 0–1000 ppm, akurasi ±10% F.S. pada 25 °C, tanpa sensor suhu
- Sensor suhu air: DS18B20 di GPIO4 (VDD 3V3, GND, DQ GPIO4, pull-up R3 ∥ R4 = dua 10 kΩ paralel = 5 kΩ ke 3V3); dipakai untuk kompensasi suhu pH dan TDS
- Aktuator: motor stepper 28BYJ-48 5VDC (4 fase unipolar, 5 kabel: merah ke motor +5V, 4 kabel kumparan ke OUT1–OUT4; gearbox internal 1:64, 2048 langkah penuh/rev) yang membuka/menutup katup pakan. Driver ULN2003A/ULN2003APG (board stepper ULN2003 5V): IN1–IN4 dari ESP32 GPIO25/GPIO26/GPIO27/GPIO32, OUT1–OUT4 ke kumparan motor, pin 8 GND, pin 9 COM ke motor +5V; logika tinggi 3,3 V dapat diterima; tanpa library tambahan (kontrol 4 GPIO langsung)
- Stepping: full-step 4-state dua kumparan, IN1..IN4 = `1100` → `0110` → `0011` → `1001` (1 = energized); maju 256 langkah membuka 45°, reverse menutup ke 0°; kumparan dilepas (de-energized) di target
- Pin ESP32: `PIN_TRIG=5`, `PIN_ECHO=18`, `PIN_SDA=21`, `PIN_SCL=22`, `PIN_PH_ADC=34`, `PIN_TDS_ADC=35`, `PIN_WATER_TEMP=4`, `PIN_STEPPER_IN1=25`, `PIN_STEPPER_IN2=26`, `PIN_STEPPER_IN3=27`, `PIN_STEPPER_IN4=32`; GPIO13 bebas/tidak dipakai
- Catu daya: rel 5 V untuk motor/driver (disarankan catu 5 V eksternal, GND bersama); C1 bulk 470–1000 µF di +5 V/GND motor dekat driver, C4 100 nF di +5 V/GND driver, C2/C3 100 nF di modul pH dan TDS

### 4.3 Runtime Components (`dashboard/`)
| Berkas | Peran |
|---|---|
| `run.py` | Entry point: init DB → start broker → start worker → start sweeper → jalankan Streamlit |
| `broker.py` | Broker MQTT tertanam (amqtt) atau deteksi broker eksternal |
| `mqtt.py` | Worker paho: subscribe `feeder/+/telemetry`, `ack`, `status`, `state`; buffer tail untuk tab Live |
| `handlers.py` | `handle_telemetry` / `handle_ack` / `handle_status` / `handle_state`, evaluasi alert pakan dan kualitas air |
| `commands.py` | `send_command()`: INSERT `commands` (+ `feeding_logs`) lalu publish; `apply_ack()` |
| `db.py` | Akses SQLite (thread-local, WAL, `BEGIN IMMEDIATE`) + view + query |
| `cli.py` | Kirim command tanpa dashboard (butuh app jalan) |
| `app.py` | UI Streamlit (6 tab) |
| `config.py` | Konfigurasi (port, path DB, timeout, topik) |

---

## 5. FUNCTIONAL REQUIREMENTS (FITUR)

### 5.1 Kategori Fitur (Dashboard Web Streamlit)
Web Dashboard dibagi menjadi beberapa tab/halaman utama:

#### A. Status / Live
- **FR-01 Grafik Sensor Periodik:** Menampilkan persentase sisa pakan dari waktu ke waktu (tab Live), rentang 1/6/24 jam, serta grafik pH dan TDS untuk rentang yang sama.
- **FR-02 Tampilan Data Terakhir:** Menampilkan status terkini perangkat (Jarak sensor, Sisa pakan, pH, TDS, State, Online) dengan auto-refresh tiap **2 detik**.

#### B. Kontrol
- **FR-03 Pemberian Pakan Manual:** Tombol untuk mengeksekusi pemberian pakan saat itu juga — mengirim **command MQTT `type: "manual_feed"`** dengan `payload: {"portions": N}` (fungsi `startFeed(portions)` dieksekusi di sisi device).
- **FR-04 Cek Status Pakan:** Mengirim command `get_state` untuk meminta pembaruan status alat terkini.
- **FR-05 Pengaturan Waktu & Penjadwalan (Schedules):** Lihat, tambah, atau ubah jadwal pemberian pakan otomatis. Jadwal disimpan lokal di DB, lalu dikirim ke device via command `set_schedule`.
- **FR-06 Pengaturan Threshold:** Mengatur batas persentase sisa pakan untuk memicu notifikasi (mengubah DB **dan** mengirim command `set_threshold`).

#### C. Alerts (Notifikasi)
- **FR-07 Notifikasi:** Menampilkan peringatan berdasarkan status pakan:
  - `feed_low` — Pakan hampir habis.
  - `feed_empty` — Pakan habis.
  - `feed_failed` — Pemberian pakan gagal.
  - `device_offline` — Perangkat *offline* (berdasarkan *Last Will and Testament* / LWT dari MQTT).
  - `ph_low` / `ph_high` — pH di luar ambang `devices.ph_min` / `ph_max`.
  - `tds_high` — TDS melebihi `devices.tds_max_ppm` (label `TDS tinggi` / `High TDS`, judul `TDS terlalu tinggi`, pesan `TDS {ppm:.1f} ppm melebihi batas {limit:.0f} ppm.`).
  - Tersedia aksi "Baca" per notifikasi dan "Tandai semua dibaca".

#### D. History (Riwayat)
- **FR-08 Tabel Riwayat:** Mencatat setiap kejadian pemberian pakan (waktu, trigger, jadwal, porsi, status, level sebelum/sesudah) beserta ringkasan sukses/gagal, untuk periode 1/7/30 hari.
  > Catatan: visualisasi tren historis sudah tercakup di tab **Live** (FR-01); tab History fokus pada tabel rincian.

#### E. Kualitas Air (monitoring, tanpa kontrol)
- **FR-09 Monitoring pH:** Menampilkan nilai pH terakhir di Status, grafik riwayat di Live, dan menyimpan setiap sampel (termasuk `ph_mv`) ke tabel `telemetry`.
- **FR-10 Monitoring TDS:** Sama seperti FR-09 untuk `tds_ppm` (ppm) dan `tds_mv` (tegangan pin GPIO35 dalam mV). Label UI `TDS` dengan satuan `ppm`; nilai ditampilkan satu desimal lewat `fmt_tds` (`—` bila belum ada).
- **FR-11 Alert Ambang Kualitas Air:** Mengatur `ph_min`, `ph_max`, dan `tds_max_ppm` (default 500 ppm, rentang input 0–1000, langkah 10) dari dashboard (disimpan di `devices`, **tidak dikirim ke device**) dan menutup notifikasi secara otomatis saat nilai kembali normal.

### 5.2 Tabel Fitur per Tab
| Tab | Fitur | FR |
|---|---|---|
| Status | Sisa pakan · Jarak sensor · pH · TDS · State · Online · badge alert (habis/menipis/sehat, pH, TDS) | FR-02/09/10 |
| Live | Grafik telemetry 1/6/24 jam (pakan, pH, TDS) · 200 pesan MQTT terakhir | FR-01/09/10 |
| Alerts | feed_low · feed_empty · feed_failed · device_offline · ph_low · ph_high · tds_high · tandai dibaca | FR-07/11 |
| History | Riwayat pakan 1/7/30 hari · level sebelum/sesudah · ringkasan sukses/gagal | FR-08 |
| Schedules | Lihat/tambah jadwal · aktif–nonaktif · kirim `set_schedule` | FR-05 |
| Control | `manual_feed` · `get_state` · `set_threshold` · `set_rtc` · `stepper_test` · ambang kualitas air (lokal) | FR-03/04/06/11 |

---

## 6. DATA & PROTOCOL MODELS

### 6.1 MQTT Topic Structure
Semua topik memakai format `<prefix>/<device_id>/<jenis>`. Prefix default di kode adalah
`feeder-ayurahmaw` (bisa diubah lewat `MQTT_TOPIC_PREFIX` di app dan `TOPIC_PREFIX` di
`firmware/esp32_feeder/config.h`); contoh di bawah memakai `feeder` (`feeder01` = device_id):

| Topik | Arah | Isi / Payload |
|---|---|---|
| `feeder/<device_id>/status` | device → platform | `online` / `offline` (string, **retained**; LWT saat device mati) |
| `feeder/<device_id>/telemetry` | device → platform | JSON: `{device, state, distance_cm, feed_level_pct, ph, ph_mv, tds_ppm, tds_mv, water_temp_c, ts}` |
| `feeder/<device_id>/state` | device → platform | JSON event yang dipicu device: `scheduled_feed` dan `boot` (lihat §10.6) |
| `feeder/<device_id>/command` | platform → device | JSON: `{command_id, type, payload, timestamp}` |
| `feeder/<device_id>/ack` | device → platform | JSON: `{command_id, result, message, ts}` — **wajib** untuk setiap command |

- **Telemetry payload (target):** `{"device": "feeder01", "state": "idle", "distance_cm": 12.5, "feed_level_pct": 87, "ph": 7.02, "ph_mv": 1523, "tds_ppm": 500.0, "tds_mv": 1055, "water_temp_c": 27.81, "ts": "2026-10-02T13:38:14Z"}`
  - Persen sisa pakan dihitung **aplikasi** dari kalibrasi: `pct = (empty_cm − distance_cm) / (empty_cm − full_cm) × 100` (dibatasi 0–100). Aplikasi juga menerima `feed_level_pct` / `level` dari device bila firmware menghitung sendiri.
  - `ph` (pH terkalibrasi, kompensasi Nernst DS18B20 terhadap 25 °C) dan `ph_mv` (tegangan median probe) **opsional**: dihilangkan saat probe tidak valid. `tds_ppm` (TDS polinomial 25 °C yang dipetakan linier dua titik dan dikompensasi suhu DS18B20 2%/°C terhadap titik kalibrasi 27 °C, dibulatkan 1 desimal) dan `tds_mv` (tegangan pin GPIO35 dalam mV, tanpa penskalaan) juga **opsional**: dihilangkan saat tegangan pin di luar 80–2300 mV (batas bawah 80 mV menolak input mengambang/0 mV; aquades 142 mV tetap valid; batas atas 2300 mV = AOUT maksimum 2,3 V). Di luar rentang, riwayat median dikosongkan dan pembacaan invalid (ppm -1). `water_temp_c` (suhu air DS18B20 di GPIO4, °C, 2 desimal) **opsional**: dihilangkan bila sensor tidak ada/invalid; tanpa suhu valid, pH/TDS memakai hasil kalibrasi mentah (tanpa kompensasi). Kelimanya **disimpan** di kolom `telemetry` dan dipakai untuk alert.
- **Korelasi:** `command_id` di-echo persis di `ack`; tanpa ack dalam 30 detik → `timeout`.
- Rincian lengkap kontrak device ada di **§10 Protokol Device**.

### 6.2 SQLite Database Tables (ringkas)
- `commands`: log perintah keluar + korelasi ack (`pending → sent → success/failed/timeout`).
- `devices`: status perangkat (online/offline) + kalibrasi sensor, threshold pakan, dan ambang kualitas air (`ph_min`, `ph_max`, `tds_max_ppm` default 500).
- `feeding_logs`: *history* pemberian pakan, porsi, waktu eksekusi.
- `notifications`: log peringatan (habis, menipis, gagal, offline, pH rendah/tinggi, TDS terlalu tinggi).
- `schedules`: jam + porsi penjadwalan otomatis (berlaku tiap hari).
- `telemetry`: *time-series* jarak/persentase sisa pakan + `ph`, `ph_mv`, `tds_ppm`, `tds_mv`, `water_temp_c`.
- **View `v_device_status`**: gabungan device + telemetry terbaru + flag `is_low`/`is_empty`/`is_ph_low`/`is_ph_high`/`is_tds_high`.
- Skema kolom lengkap ada di **§11 Desain Database**.

---

## 7. SYSTEM FLOW & STATE MACHINE

### 7.1 Hardware Flowchart (ESP32 Loop)
1. Inisialisasi WiFi & MQTT Server (Set LWT `offline` ke `feeder/<device_id>/status`, retain).
2. Publish status `online` (retain), Subscribe ke `feeder/<device_id>/command`. Setelah koneksi MQTT pertama terbentuk, publish event `boot` (non-retained) ke `feeder/<device_id>/state` satu kali per boot.
3. Masuk ke Non-blocking Loop (menggunakan `millis()`, tanpa `delay()`).
4. Cek jadwal lokal (`checkLocalSchedule()`) & proses FSM pakan/motor stepper (`stepperTick()` + `feedTick()`, satu langkah tiap 2 ms via `millis()`).
5. Jika ada pesan MQTT masuk di topik command, cek `type`:
   - Jika `manual_feed` -> jalankan `startFeed(portions)` secara non-blocking.
   - Jika `stepper_test` -> arahkan gate ke `angle` (`0` tertutup / `45` terbuka), ACK setelah command diterima (non-blocking; `error_bad_payload`/`error_busy`/`error_stepper`).
   - Jika `set_schedule`, `set_threshold`, `set_rtc` -> simpan konfigurasi.
   - Jika `get_state` -> susun state lengkap (termasuk `reset_reason`).
   - Publish ACK (Acknowledgment) dengan `command_id` dan `result` — **untuk semua tipe, sukses maupun gagal**.
6. Jika masuk periode pengiriman data sensor -> publish telemetry `{device, state, distance_cm, ph, tds_ppm, tds_mv, water_temp_c}`.
7. Ulangi loop selama terhubung. Jika putus, broker menerbitkan LWT `offline`.

> **Watchdog & reset:** loop task terdaftar di task watchdog ESP-IDF dengan timeout 30 s (`LOOP_WDT_TIMEOUT_MS`), panic reset aktif, dan idle task CPU0 tetap dipantau. Socket timeout 5 s (`MQTT_SOCKET_TIMEOUT_SEC`) dan handshake TLS 10 s (`MQTT_TLS_HANDSHAKE_TIMEOUT_SEC`) menjaga panggilan jaringan sinkron tetap di bawah watchdog. Alasan reset dibaca saat boot, dicatat ke log, lalu dikirim sebagai event `boot` (§10.6) dan disertakan sebagai `reset_reason` di snapshot `get_state`. Reset watchdog menginisialisasi posisi motor stepper ke 0 saat boot (tanpa deteksi elektris), tetapi pemberian pakan yang sedang berjalan hilang; penanda jadwal yang sudah dijalankan dapat sudah tersimpan di NVS sehingga jadwal itu tidak diulang pada hari yang sama.

### 7.2 Website Flowchart (Streamlit)
1. Muat Antarmuka (Sidebar: pilih device, status broker/worker/DB, tombol "Muat ulang data").
2. Tampilkan semua data terkait perangkat (Read DB, cache 2 s).
3. Evaluasi interaksi pengguna:
   - Jika tombol 'Muat ulang data' diklik -> kosongkan cache + tarik ulang data dari DB.
4. Render Tab yang dipilih oleh pengguna: Status, Live, Alerts, History, Schedules, atau Control.

---

## 8. SKENARIO PENGGUNA (RINGKAS)
Daftar skenario utama (diagram lengkap di **§13**):

| Kode | Skenario | Instance terlibat |
|---|---|---|
| S1 | Buka dashboard & pilih device (read-only) | Web, DB |
| S2 | Monitor Status (auto-refresh 2 s) | Web, DB |
| S3 | Monitor Live (grafik + pesan MQTT) | Web, DB, Worker |
| S4 | Alerts — baca / tandai dibaca | Web, DB |
| S5 | History pemberian pakan | Web, DB |
| S6 | Schedules — tambah & aktif/nonaktif (lokal) | Web, DB |
| S7 | Schedules — kirim `set_schedule` ke device | Web, MQTT, DB, HW |
| S8 | Control — pakan manual sukses | Web, MQTT, DB, HW |
| S9 | Control — pakan manual gagal (ack error) | Web, MQTT, DB, HW |
| S10 | Control — pakan manual timeout (tanpa ack) | Web, MQTT, DB, HW |
| S11 | Control — `set_threshold` | Web, MQTT, DB, HW |
| S12 | Control — `get_state` | Web, MQTT, DB, HW |
| S13 | Control — `set_rtc` | Web, MQTT, DB, HW |
| S14 | Device online (birth) | MQTT, Worker, DB |
| S15 | Device offline (LWT) | MQTT, Worker, DB |
| S16 | Telemetry — alert level menipis/habis | MQTT, Worker, DB |
| S17 | Muat ulang data (clear cache) | Web, DB |

---

## 9. NON-FUNCTIONAL REQUIREMENTS & METRICS
Pengujian dan analisis didasarkan pada parameter teknis IT. Target di bawah adalah ambang uji yang disepakati:

1. **NFR-01 Keandalan Infrastruktur:** transmisi data alat fisik/simulator → MQTT → Database → Web berjalan tanpa kehilangan pesan; telemetry tiap 10–30 s; UI auto-refresh 2 s; reconnect otomatis.
2. **NFR-02 Latensi Perintah:** round-trip perintah manual feed (web → ack device) **≤ 2 detik** pada jaringan lokal; command tanpa ack ditandai `timeout` setelah **30 detik** (sweep tiap 10 s).
3. **NFR-03 Akurasi Sensor:** deviasi persentase sisa pakan hasil konversi terhadap pengukuran manual **≤ 5%**.
4. **NFR-04 Akurasi Penjadwalan:** eksekusi jadwal menyimpang **≤ 60 detik** dari jam terjadwal.
5. **NFR-05 Keamanan (constraint):** broker MQTT berjalan tanpa autentikasi dan tanpa TLS — hanya untuk jaringan lokal, bukan deployment publik.
6. **NFR-06 Skala (constraint):** sistem divalidasi untuk **1 device** (`feeder01`); multi-device belum diuji.
7. **NFR-07 Akurasi Sensor Kualitas Air:** pH dihitung dari kalibrasi tiga titik (buffer 4,01/6,86/9,18) pada firmware; TDS dihitung dengan polinomial 25 °C yang dipetakan piecewise-linear melalui tiga titik kalibrasi (aquades 0 ppm / 142,00 mV; larutan nominal 359 ppm → 353,0 ppm / 880,07 mV pada kalibrasi ulang 16:40; larutan nominal 500 ppm → 486,0 ppm / 1069,07 mV pada kalibrasi ulang 17:06; 30-12-2026; titik B lama 338,004 / 919,83 mV → 351,14 ppm dan titik C lama 377,474597 / 1026,67 mV → 480,444 ppm historis/pre-rekalibrasi). Kalibrasi dan kecocokan model pH dicatat pada `Data Uji Excel.xlsx`, sheet `Kalibrasi pH` (10 bacaan per buffer, ambang error ≤ 0,1 pH / 2%); galat TDS dicatat pada sheet `TDS`: titik acuan 0/100/250/500 ppm ×3; batas lulus rata-rata error ≤ 5% dan galat absolut maksimum ≤ 100 ppm (0 ppm dinilai dari galat absolut); target respons 500 ppm ± 50 ppm dalam 120 s; stabil pada 10 bacaan berturut-turut. Status uji 30-12-2026: kalibrasi ulang B 16:40 (15 bacaan 880,07 mV, SD 0,96); validasi pasca-flash 16:42:11–16:42:38 (10 bacaan 353,8/353,8/351,5/350,1/351,5/351,5/351,5/353,0/353,0/352,5 ppm) rata-rata 352,22 ppm terhadap 353 ppm, SD 1,20, galat rerata bertanda -0,78 ppm (-0,221%), MAE 0,312%, galat maksimum 0,822% (lulus 5%); aquades 142 mV → 0,0 ppm; kalibrasi ulang C 17:06 pada larutan 500 ppm yang masih valid (TDS meter 486 ppm; bacaan meter sesi sebelumnya 465–487); validasi pasca-flash 17:09:13–17:09:40 (10 bacaan 486,0/485,2/484,5/485,2/483,0/483,0/484,5/484,5/481,6/481,6 ppm) rata-rata 483,91 ppm terhadap 486 ppm, SD 1,53, galat rerata bertanda -2,09 ppm (-0,430%), MAE 0,430%, galat maksimum 0,905% (lulus 5%); window 500 ppm 15:54/16:22 dan data statis 359 ppm 14:49/15:10 adalah pre-rekalibrasi/historis; konflik historis 14:06 500 ppm (971,33 mV/480,60 ppm) terprediksi 416,09 ppm (-13,42%) dan belum terselesaikan, perlu sesi baru suhu terkontrol; suhu larutan tidak tercatat dan tidak dikompensasi; validasi multi-titik 0/100/250/500 ppm belum lengkap (bukan validasi multi-titik final). Audit konsistensi 30-12-2026: konstanta kalibrasi aktif tidak diubah; bacaan live 359 ppm 1013 mV → 445,7 ppm terhadap acuan 353 ppm tidak dapat diperbaiki dengan kalibrasi statis; verifikasi suhu/probe/referensi masih tertunda dan sensor belum dinyatakan konsisten/tervalidasi.

---

# BAGIAN B — DESIGN DETAIL

## 10. PROTOKOL DEVICE (Kontrak MQTT untuk Firmware ESP32)
> Bagian ini = "apa yang harus dilakukan device". Sudah tervalidasi E2E dengan `sim.js` + aplikasi (broker MQTT tertanam + database SQLite).

### 10.1 Koneksi
| Parameter | Nilai | Catatan |
|---|---|---|
| Broker | `mqtt://<IP-Mac-anda>:1883` | Broker MQTT di dalam aplikasi (default port `1883`) |
| ClientId | `<device_id>` (= `devices.device_code`) | **Harus unik & stabil** — jangan dipakai 2 proses (bug nyata: sesi saling tendang). Firmware `firmware/esp32_feeder` menurunkannya dari MAC chip: `feeder-<6 hex>` (mis. `feeder-64008c`), jadi tiap board otomatis unik; `DEVICE_ID_OVERRIDE` bisa dipakai untuk memaksa nilai lain |
| Keepalive | 60 s | |
| LWT (Will) | topic `feeder/<device_id>/status`, payload `offline`, **retain=true** | Otomatis terpublish broker saat device mati |
| Saat connect | publish `online` ke `feeder/<device_id>/status`, **retain=true** (birth) | Lalu subscribe command |
| Socket timeout | 5 s | `MQTT_SOCKET_TIMEOUT_SEC`; menjaga panggilan jaringan sinkron di bawah watchdog |
| TLS handshake | 10 s | `MQTT_TLS_HANDSHAKE_TIMEOUT_SEC`; berlaku bila `MQTT_USE_TLS` aktif |
| Task watchdog loop | 30 s | `LOOP_WDT_TIMEOUT_MS`; loop task terdaftar di task watchdog ESP-IDF, panic reset aktif, idle task CPU0 tetap dipantau |

**Publish oleh device (4 topic):**

| Topic | Kapan | Format |
|---|---|---|
| `feeder/feeder01/status` | connect (birth) + LWT | string `online` / `offline` (bukan JSON) |
| `feeder/feeder01/telemetry` | periodik 10–30 s | JSON (lihat §10.2) |
| `feeder/feeder01/ack` | **wajib** balas tiap command | JSON (lihat §10.4) |
| `feeder/feeder01/state` | setelah mengeksekusi jadwal lokal, dan sekali setelah koneksi MQTT pertama tiap boot | JSON event `scheduled_feed` atau `boot` (lihat §10.6) |

**Subscribe oleh device (1 topic):**

| Topic | Isi |
|---|---|
| `feeder/feeder01/command` | JSON perintah dari platform/dashboard (lihat §10.3) |

> **Penting — filter berdasarkan topic.** Firmware **wajib mengabaikan setiap pesan yang topic-nya bukan `feeder/<device>/command`**, jangan menganggap semua pesan masuk sebagai perintah. Broker tertanam (amqtt) punya perilaku non-standar: pesan *retained* (mis. `status` `online`/`offline`) bisa ikut terkirim ke subscriber apa pun tanpa memedulikan filter topic. Filter di sisi device membuat perilaku broker itu tidak berbahaya.

### 10.2 Payload Telemetry (device → platform)
Format target firmware (jarak mentah dari sensor ultrasonik — aplikasi yang menghitung persen dari kalibrasi di database):

```json
{
  "device": "feeder01",
  "state": "idle",
  "distance_cm": 12.5,
  "feed_level_pct": 87,
  "ph": 7.02,
  "ph_mv": 1523,
  "tds_ppm": 436.3,
  "tds_mv": 1000,
  "ts": "2026-09-23T13:00:00Z"
}
```

| Field | Wajib | Keterangan |
|---|---|---|
| `device` | ya | device_code (harus sama dengan clientId) |
| `state` | ya | `idle` / `feeding` / `error` |
| `distance_cm` | target utama | jarak sensor ke permukaan pakan (cm). Persen dihitung aplikasi: `(empty_cm − distance) / (empty_cm − full_cm) × 100` |
| `feed_level_pct` | alternatif | boleh menggantikan `distance_cm` jika firmware sudah hitung sendiri persen |
| `ph` | opsional (pH) | pH hasil kalibrasi tiga titik; dihilangkan bila probe invalid (< 100 mV atau > 3200 mV) |
| `ph_mv` | opsional (pH) | tegangan median probe dalam mV; dihilangkan bersama `ph` |
| `tds_ppm` | opsional (TDS) | ppm hasil polinomial 25 °C yang dipetakan piecewise-linear 3 titik (`TDS_CAL_*`), dibatasi 0–1000 ppm, dibulatkan 1 desimal; dihilangkan bila tegangan pin di luar 80–2300 mV (riwayat median dikosongkan, invalid ppm -1; batas bawah menolak input mengambang/0 mV, aquades 142 mV valid; batas atas 2300 mV = AOUT maksimum 2,3 V) |
| `tds_mv` | opsional (TDS) | tegangan **pin GPIO35** dalam mV (tanpa penskalaan/pembagi); dihilangkan bersama `tds_ppm` |
| `ts` | opsional | ISO-8601; DB pakai waktu terima jika tidak ada |

Catatan: keempat nilai disimpan di `telemetry` dan dievaluasi terhadap ambang pada baris
`devices`. Ambang tidak pernah dikirim ke device; tidak ada command MQTT untuk sensor air.

Aplikasi juga menerima alias `tds` / `ppm` untuk `tds_ppm` (batas 0–1000) dan `tdsMv` untuk
`tds_mv`. Format lama `{ "level": 50 }` (Node-RED) tetap kompatibel.

### 10.3 Payload Command (platform → device, device SUBSCRIBE)
```json
{
  "command_id": "cmd-ed239f2b-f305-46e6-8998-4fa7a4492986",
  "type": "manual_feed",
  "payload": { "portions": 2 },
  "timestamp": "2026-09-23T13:50:18Z"
}
```

| `type` | `payload` | Aksi device |
|---|---|---|
| `manual_feed` | `{ "portions": 2 }` | Jalankan stepper × porsi, lalu ACK |
| `stepper_test` | `{ "angle": 0 }` atau `{ "angle": 45 }` | Arahkan gate ke `angle` (`0` = tertutup, `45` = terbuka; nilai lain → `error_bad_payload`), lalu ACK `stepper 0 deg` / `stepper 45 deg`; gerakan non-blocking, ACK dikirim setelah command diterima; `error_busy` bila sedang sibuk, `error_stepper` bila motor belum siap — khusus uji wiring/kinerja motor stepper, tidak butuh level pakan |
| `set_schedule` | `{ "schedules": [ { "id": 1, "feed_time": "07:00:00", "portions": 2 } ] }` | Simpan ke NVS/RTC, ACK |
| `set_threshold` | `{ "threshold_pct": 25 }` | Simpan, ACK |
| `set_rtc` | `{ "datetime": "2026-09-23T13:00:00" }` | Set RTC internal, ACK |
| `get_state` | `{}` | Balas state lengkap via ACK (snapshot termasuk `reset_reason`) |

### 10.4 Payload Ack (device → platform, WAJIB untuk setiap command)
```json
{
  "command_id": "cmd-ed239f2b-f305-46e6-8998-4fa7a4492986",
  "result": "ok",
  "message": "feeding 2 portions",
  "ts": "2026-09-23T13:50:19Z"
}
```

Aturan:
- **`command_id` di-echo sama persis** — ini kunci korelasi di database.
- `result`: `"ok"` = sukses; nilai lain (`"error_low_level"`, `"error_stepper"`, `"error_busy"`, `"error_bad_payload"`, dst) = gagal → aplikasi mencatat `failed` + membuat notifikasi `feed_failed`.
- Khusus `stepper_test`: sukses → `message` = `stepper 0 deg` atau `stepper 45 deg`; `angle` selain 0/45 → `error_bad_payload`; device sibuk → `error_busy`; motor stepper belum siap → `error_stepper`. Gerakan non-blocking, ACK dikirim setelah command diterima.
- **Tanpa ack dalam 30 detik** → aplikasi menandai command `timeout` dan feeding_log `failed` (sudah otomatis).
- Ack dikirim meskipun perintah gagal dieksekusi (result error), bukan diam.

### 10.5 Checklist Firmware ESP32
- [ ] ClientId unik + stabil (`feeder01`)
- [ ] Birth `online` (retain) + LWT `offline` (retain) di topic `status`
- [ ] Subscribe `feeder/feeder01/command`
- [ ] **Abaikan pesan yang topic-nya bukan `feeder/feeder01/command`** (lihat catatan §10.1)
- [ ] Publish telemetry periodik dengan `distance_cm`
- [ ] Publish `ph`/`ph_mv` dari probe pH (opsional, dihilangkan saat probe invalid)
- [ ] Publish `tds_ppm`/`tds_mv` dari sensor TDS analog (SEN0244) di GPIO35 — AOUT 0–2,3 V langsung tanpa pembagi (opsional, dihilangkan saat pin invalid di luar 80–2300 mV; riwayat median dikosongkan dan ppm -1)
- [ ] Publish `water_temp_c` dari DS18B20 di GPIO4 (pull-up R3 ∥ R4 = 10 kΩ ∥ 10 kΩ = 5 kΩ ke 3V3; opsional, dihilangkan bila sensor tidak ada/invalid)
- [ ] Motor stepper 28BYJ-48 + driver ULN2003A: IN1–IN4 = GPIO25/26/27/32, pin 8 GND, pin 9 COM ke motor +5V, rel 5 V motor eksternal + GND bersama, bulk C1 470–1000 µF dekat driver, C4 100 nF di driver
- [ ] `hw::stepperReady()` false → ACK `error_stepper`; `stepperTick()` menggerakkan satu langkah tiap 2 ms via `millis()` tanpa `delay()`; kumparan di-de-energize di target
- [ ] **Echo `command_id`** di setiap ack, kirim untuk sukses MAUPUN gagal
- [ ] State `feeding` saat motor stepper berjalan
- [ ] Reconnect otomatis + publish birth ulang saat sambungan kembali
- [ ] Publish event `scheduled_feed` setelah mengeksekusi jadwal lokal (lihat §10.6)
- [ ] Catat alasan reset saat boot, sertakan `reset_reason` di snapshot `get_state`, dan publish event `boot` satu kali per boot setelah koneksi MQTT terbentuk (non-retained, lihat §10.6)
- [ ] Loop task terdaftar di task watchdog ESP-IDF (timeout 30 s, panic reset, idle task CPU0 tetap dipantau); socket timeout 5 s dan TLS handshake 10 s agar panggilan jaringan di bawah watchdog

### 10.6 Payload State / Event (device → platform)
Topic `feeder/feeder01/state` dipakai device untuk melaporkan **kejadian yang dipicu device sendiri**.
Ada dua event: jadwal harian yang dieksekusi firmware (platform tidak punya scheduler) dan event
`boot` yang dikirim sekali setiap boot. Keduanya non-retained.

```json
{
  "event": "scheduled_feed",
  "device": "feeder01",
  "portions": 2,
  "feed_time": "07:00:00",
  "distance_cm": 12.4,
  "ts": "2026-09-23T07:00:01Z"
}
```

- `distance_cm` diukur **setelah** pemberian pakan → aplikasi memakainya sebagai `feed_level_after_pct`,
  sedangkan `feed_level_before_pct` diambil dari baris telemetry terakhir.
- Handler: `handlers.handle_state()` → INSERT `feeding_logs` dengan `trigger_type='scheduled'`,
  `command_id = NULL`, `status='success'` → muncul di tab **History** sebagai "Terjadwal".

Event `boot` dikirim tepat sekali setiap boot, setelah koneksi MQTT pertama terbentuk, dan tidak
diulang saat koneksi tersambung ulang pada boot yang sama:

```json
{
  "event": "boot",
  "device": "feeder01",
  "reset_reason": "task_wdt",
  "ts": "2026-09-23T07:00:01Z"
}
```

- `reset_reason` berisi salah satu dari: `poweron`, `external`, `software`, `panic`, `int_wdt`,
  `task_wdt`, `wdt`, `deepsleep`, `brownout`, `sdio`, `usb`, `jtag`, `efuse`, `power_glitch`,
  `cpu_lockup`, `unknown`.
- `ts` hanya disertakan bila jam sudah valid.
- Nilai `reset_reason` yang sama disertakan di snapshot `get_state` (field `message`).
- Handler: `handlers.handle_state()` → `db.touch_device(online=true)` (perbarui `is_online` dan
  `last_seen_at`) lalu log `device <device_code> boot: reset_reason=<reason>`; tidak menambah baris
  tabel.
- Event `boot` dan `scheduled_feed` tidak butuh ack (tidak ada command yang dikorelasikan). Event lain
  di topic ini hanya dicatat ke log, bukan ke database.

---

## 11. DESAIN DATABASE — SQLite (feeder_db)

> **Engine: SQLite**, berjalan **di dalam proses aplikasi** (`dashboard/run.py`). Tidak ada server MySQL terpisah. Definisi lengkap + seed: `database/schema.sql`.

### 11.1 Keputusan Desain
| Aspek | Keputusan |
|---|---|
| Engine | **SQLite** (bawaan Python, tanpa server) — file `dashboard/feeder.db` |
| Kenapa bukan MySQL | MySQL tidak bisa di-embed di proses aplikasi (`libmysqld` dihapus sejak MySQL 8.0), jadi dia harus jadi service terpisah. SQLite bisa jalan di dalam aplikasi. |
| Pengukuran pakan | **Jarak sensor ultrasonik ke permukaan pakan (cm)** — disimpan mentah di `telemetry.distance_cm` |
| Konversi ke persen | `pct = (empty_cm − distance_cm) / (empty_cm − full_cm) × 100`, dibatasi 0–100; kalibrasi di `devices.sensor_full_cm` & `devices.sensor_empty_cm` |
| Satuan porsi | `portions` (jumlah porsi), konsisten dengan payload `manual_feed` MQTT |
| Jadwal | **Berlaku setiap hari** (tanpa kolom hari) — cukup `feed_time` + `portions` + `is_active` |
| Waktu | TEXT ISO `YYYY-MM-DD HH:MM:SS.SSS` (presisi milidetik, menggantikan `DATETIME(3)`) |
| Enum | `ENUM(...)` MySQL → `TEXT` + `CHECK (kolom IN (...))` |
| JSON | `JSON` MySQL → `TEXT` + `CHECK (json_valid(kolom))` |
| Konkurensi | `PRAGMA journal_mode=WAL`, `busy_timeout=5000`, `foreign_keys=ON` (default SQLite: OFF) |
| Transaksi | Operasi multi-statement (pakan manual, ack, sweep timeout) pakai `BEGIN IMMEDIATE` |

### 11.2 Skema — 6 Tabel

**`devices`** — perangkat + konfigurasi (FR-02 & FR-07)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK AI | |
| `device_code` | TEXT UNIQUE | Kode unik = bagian topik MQTT (mis. `feeder01`) |
| `name` | TEXT | Nama tampilan |
| `location` | TEXT NULL | Lokasi penempatan |
| `sensor_full_cm` | REAL | Jarak sensor saat hopper **penuh** (kalibrasi) |
| `sensor_empty_cm` | REAL | Jarak sensor saat hopper **kosong** (kalibrasi) |
| `low_feed_threshold_pct` | INTEGER | **Ambang notifikasi pakan menipis (%)** — default 20 |
| `ph_min` / `ph_max` | REAL | **Ambang pH** untuk notifikasi kualitas air — default 6.5 / 8.0 |
| `tds_max_ppm` | REAL NOT NULL DEFAULT 500.0 | **Ambang TDS** (ppm) untuk notifikasi `tds_high` |
| `is_online` | INTEGER 0/1 | Dari topik `status` (LWT/birth) |
| `last_seen_at` | TEXT NULL | Terakhir telemetry/status diterima |
| `created_at` / `updated_at` | TEXT | Diisi kode (SQLite tidak punya `ON UPDATE`) |
Constraint: `CHECK (sensor_full_cm < sensor_empty_cm)`.

**`telemetry`** — time-series level pakan (FR-01)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK AI | |
| `device_id` | FK → devices | ON DELETE CASCADE |
| `distance_cm` | REAL NULL | **Raw jarak ultrasonik** dari MQTT |
| `feed_level_pct` | REAL NULL | Persen sisa pakan (dari device atau konversi aplikasi) |
| `state` | TEXT NULL | `idle` / `feeding` / `error` |
| `ph` | REAL NULL | pH terkalibrasi dari probe |
| `ph_mv` | REAL NULL | Tegangan median probe pH (mV) |
| `tds_ppm` | REAL NULL | TDS terkalibrasi (ppm), median 5 sampel pada asumsi 25 °C |
| `tds_mv` | REAL NULL | Tegangan pin GPIO35 (mV, tanpa penskalaan) |
| `recorded_at` | TEXT | Waktu masuk (default `strftime(...)`) |
Index: `(device_id, recorded_at)`.

Catatan: migrasi `db.init_db()` bersifat idempoten untuk basis data lama: menambahkan kolom baru,
membangun ulang tabel `notifications` (baris tipe kualitas air lama dipetakan ke `tds_high`),
membuat ulang view `v_device_status`, lalu menghapus kolom kualitas air lama.

**`schedules`** — jadwal pakan, berlaku tiap hari (FR-05)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK AI | |
| `device_id` | FK → devices | |
| `name` | TEXT | Mis. "Pakan Pagi" |
| `feed_time` | TEXT | Jam pemberian, `'07:00:00'` |
| `portions` | INTEGER | Porsi per eksekusi, default 1 |
| `is_active` | INTEGER 0/1 | Aktif/nonaktif |
| `created_at` / `updated_at` | TEXT | |
Index: `(device_id, is_active, feed_time)`.

**`commands`** — log perintah MQTT keluar (FR-03/04/05/06, korelasi ack)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK AI | |
| `command_id` | TEXT UNIQUE | ID dari payload JSON (korelasi dengan `ack`) |
| `device_id` | FK → devices | |
| `type` | TEXT + CHECK | `manual_feed`, `stepper_test`, `set_schedule`, `set_threshold`, `set_rtc`, `get_state` |
| `payload` | TEXT + `json_valid` | Payload perintah apa adanya |
| `status` | TEXT + CHECK | `pending` → `sent` → `success` / `failed` / `timeout` |
| `result_message` | TEXT NULL | Pesan `message` dari ack |
| `created_at` | TEXT | |
| `acked_at` | TEXT NULL | Diisi saat ack diterima |
Index: `(device_id, created_at)`.

**`feeding_logs`** — history pemberian pakan (FR-08)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK AI | |
| `device_id` | FK → devices | |
| `command_id` | TEXT NULL | Korelasi commands/ack; NULL jika device eksekusi jadwal mandiri |
| `trigger_type` | TEXT + CHECK | `manual` / `scheduled` |
| `schedule_id` | FK → schedules NULL | Diisi jika trigger = `scheduled` |
| `portions` | INTEGER | Porsi yang diberikan |
| `status` | TEXT + CHECK | `pending` / `success` / `failed` |
| `message` | TEXT NULL | Pesan ack dari device |
| `distance_before_cm` / `distance_after_cm` | REAL NULL | Jarak sensor sebelum/sesudah |
| `feed_level_before_pct` / `feed_level_after_pct` | REAL NULL | Persen sebelum/sesudah |
| `requested_at` | TEXT | Waktu perintah/jadwal |
| `completed_at` | TEXT NULL | Diisi saat selesai (ack) |
Index: `(device_id, requested_at)`, `(status)`.

**`notifications`** — alert (FR-07)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK AI | |
| `device_id` | FK → devices | |
| `type` | TEXT + CHECK | `feed_low`, `feed_empty`, `feed_failed`, `device_offline`, `ph_low`, `ph_high`, `tds_high` |
| `severity` | TEXT + CHECK | `info` / `warning` / `critical` |
| `title` | TEXT NULL | |
| `message` | TEXT | |
| `feed_level_pct` | REAL NULL | Level pakan saat alert |
| `is_read` | INTEGER 0/1 | Default 0 |
| `created_at` | TEXT | |
Index: `(device_id, is_read, created_at)`.

> **Anti-spam alert (logika aplikasi, `dashboard/handlers.py`):** sebelum INSERT, cek notifikasi `type` yang sama pada device yang sama yang belum "selesai" (mis. level belum naik lagi di atas threshold untuk `feed_low`) — agar tidak berulang tiap telemetry masuk.

### 11.3 View `v_device_status`
Gabungan device + telemetry terbaru (window function `ROW_NUMBER`) + flag status:
- `feed_level_pct` — **persentase sisa pakan** (FR-01)
- `ph`, `ph_mv`, `tds_ppm`, `tds_mv`, `water_temp_c` — nilai kualitas air terbaru (FR-09/10)
- `ph_min`, `ph_max`, `tds_max_ppm` — ambang dari `devices`
- `is_empty` — 1 jika persen ≤ 0 (pakan habis)
- `is_low` — 1 jika 0 < persen ≤ `low_feed_threshold_pct` (pakan menipis)
- `is_ph_low` / `is_ph_high` / `is_tds_high` — 1 bila nilai air melewati ambang; 0 bila belum ada bacaan

### 11.4 Seed Data Awal
- Device `feeder01` — "Feeder Kolam 1", kalibrasi `full=3 cm`, `empty=17 cm`, threshold 20%,
  ambang kualitas air `pH 6.5–8.0` dan `TDS 500 ppm`
- 2 jadwal contoh: **Pakan Pagi 07:00** (2 porsi), **Pakan Sore 17:00** (2 porsi)

### 11.5 Alur Integrasi Aplikasi (MQTT → DB)
| Pesan MQTT | Aksi DB |
|---|---|
| `telemetry` masuk | INSERT `telemetry` (+ pH/TDS) + UPDATE `devices.last_seen_at` → evaluasi ambang pakan **dan** ambang kualitas air → INSERT `notifications` bila perlu |
| `status` online/offline | UPDATE `devices.is_online` (+ notif `device_offline` saat offline, tutup saat online) |
| Command dikirim | INSERT `commands` (`sent` setelah publish); jika `manual_feed` juga INSERT `feeding_logs` (`pending`) |
| `ack` masuk | UPDATE `commands` + `feeding_logs` berdasarkan `command_id`; gagal → INSERT notif `feed_failed` |
| Sweep berkala (10 s) | Command tanpa ack > 30 s → `timeout`, feeding_log → `failed` |

### 11.6 Contoh Query per Fitur
Semua contoh lengkap ada di `database/example_queries.sql`. Ringkasnya:
1. **Sisa pakan:** `SELECT device_code, feed_level_pct, is_low, is_empty FROM v_device_status;`
2. **Status pemberian terakhir:** `SELECT ... FROM feeding_logs ORDER BY requested_at DESC LIMIT 1;`
3. **Notifikasi aktif:** `SELECT * FROM notifications WHERE is_read = 0 ORDER BY created_at DESC;`
4. **Jadwal aktif:** `SELECT name, feed_time, portions FROM schedules WHERE device_id = ? AND is_active = 1 ORDER BY feed_time;`
5. **Manual feed (transaksi):** INSERT `commands` (`sent`) + INSERT `feeding_logs` (`manual`, `pending`) → saat ack, UPDATE keduanya `success`/`failed`.
6. **History:** `SELECT fl.*, s.name AS schedule_name FROM feeding_logs fl LEFT JOIN schedules s ON s.id = fl.schedule_id WHERE fl.requested_at BETWEEN ? AND ? ORDER BY fl.requested_at DESC;`

---

# BAGIAN C — FLOWS & DIAGRAMS

## 12. FLOWCHART PER INSTANCE

### 12.1 Startup & Pemilihan Broker (`runtime.py`)
```mermaid
flowchart TD
  A["python run.py"] --> B["db.init_db()<br/>buat skema + seed bila belum ada"]
  B --> C{"EMBED_BROKER?"}
  C -- "false" --> D["mode: external<br/>pakai MQTT_URL"]
  C -- "true" --> E{"port 1883<br/>sudah dipakai?"}
  E -- "ya" --> F["mode: existing<br/>pakai broker yang sudah jalan"]
  E -- "tidak" --> G["EmbeddedBroker.start()<br/>mode: embedded"]
  D --> H["Worker.start()<br/>subscribe feeder/+/..."]
  F --> H
  G --> H
  H --> I["Sweeper thread<br/>tiap SWEEP_INTERVAL_MS"]
  I --> J["serahkan proses ke Streamlit :8501"]
```

### 12.2 User Logic — Kerangka Utama (Web UI)
```mermaid
flowchart TD
  U["User buka http://localhost:8501"] --> SB["Sidebar"]
  SB --> SL["selectbox Device<br/>dari db.list_devices()"]
  SL --> EMPTY{"ada device?"}
  EMPTY -- "tidak" --> STOP["st.error + st.stop"]
  EMPTY -- "ya" --> INFO["tampilkan Broker / Worker / DB / Timeout ack"]
  INFO --> RELOAD{"klik 'Muat ulang data'?"}
  RELOAD -- "ya" --> CLR["clear_reads() + st.rerun()"]
  RELOAD -- "tidak" --> TABS
  CLR --> TABS

  TABS{"Pilih tab"} --> T1["Status"]
  TABS --> T2["Live"]
  TABS --> T3["Alerts"]
  TABS --> T4["History"]
  TABS --> T5["Schedules"]
  TABS --> T6["Control"]
```

### 12.3 Hardware / Device (ESP32 `loop()` & `sim.js`)
```mermaid
flowchart TD
  BOOT["setup()<br/>catat reset reason · loop WDT 30 s (panic reset)<br/>WiFi.begin · mqtt.setServer · mqtt.setCallback<br/>mqtt.setWill(status,'offline',retain=true)<br/>ClientId = device_code (unik & stabil)"] --> CONN["connect()<br/>PUBLISH status 'online' (retain) — birth<br/>SUBSCRIBE feeder/&lt;dev&gt;/command"]
  CONN --> FIRST{"koneksi pertama sejak boot?"}
  FIRST -- "ya" --> BOOTE["PUBLISH state event boot {reset_reason}<br/>non-retained, sekali per boot"]
  FIRST -- "tidak" --> LOOP["loop()  —  SUPER-LOOP non-blocking (tanpa delay)"]
  BOOTE --> LOOP

  LOOP --> ML["client.loop()<br/>proses RX/TX + jaga keepalive 60 s"]
  ML --> STEP["stepperTick() + feedTick() + checkLocalSchedule()<br/>(FSM pakan IDLE/OPENING/OPEN/CLOSING/SETTLE/GAP, pakai millis())"]
  STEP --> RECV{"ada pesan masuk?<br/>(callback, 1 thread)"}

  RECV -- "ya" --> TOPIC{"topic == feeder/&lt;dev&gt;/command?"}
  TOPIC -- "tidak" --> IGN["abaikan (mis. status retained)"]
  TOPIC -- "ya" --> TYPE{"type"}
  TYPE -- "manual_feed" --> FEED["startFeed(portions)<br/>state='feeding' (non-blocking)"]
  TYPE -- "stepper_test" --> STEST["gate 0°/45°<br/>ACK setelah diterima (non-blocking)"]
  TYPE -- "set_schedule" --> NVS["simpan jadwal ke NVS/RTC"]
  TYPE -- "set_threshold" --> THR["simpan threshold"]
  TYPE -- "set_rtc" --> RTC["set RTC internal"]
  TYPE -- "get_state" --> GS["susun state lengkap (termasuk reset_reason)"]
  FEED --> ACK
  STEST --> ACK
  NVS --> ACK
  THR --> ACK
  RTC --> ACK
  GS --> ACK
  ACK["publish ack {command_id (echo), result, message}"]
  IGN --> TICK
  ACK --> TICK

  RECV -- "tidak" --> TICK{"millis() - tTelemetry >= 10–30 s?"}
  TICK -- "ya" --> TEL["publishTelemetry() {device, state, distance_cm}<br/>tTelemetry = millis()"]
  TICK -- "tidak" --> LINK{"masih tersambung?"}
  TEL --> LINK
  LINK -- "tidak" --> CONN
  LINK -- "ya" --> LOOP

  LOOP -.->|"reset / kabel putus"| LWT["Broker menerbitkan LWT → status 'offline' (retain)"]
```

> **Dirancang single-threaded (Arduino IDE, `void loop()`).** ESP32 memang dual-core + FreeRTOS dan core Arduino sudah menjalankan task latar (WiFi/lwIP/TCP), tetapi sketch-nya cukup satu **super-loop**: tidak ada `xTaskCreate`, tidak ada thread buatan sendiri. Syarat: jangan `delay()` di jalur utama; pakai MQTT client sinkron (`PubSubClient`/`arduino-mqtt`); panggil `client.loop()` sesering mungkin; gerak motor stepper sebagai state machine (satu langkah tiap 2 ms via `stepperTick()`, FSM pakan non-blocking di `feedTick()`).
>
> **Watchdog:** loop task didaftarkan ke task watchdog ESP-IDF (timeout 30 s, panic reset aktif, idle task CPU0 tetap dipantau), sehingga hang memicu reset. Panggilan jaringan sinkron dibatasi socket timeout 5 s dan TLS handshake 10 s agar tetap di bawah watchdog. Reset menginisialisasi posisi motor stepper ke 0 saat boot (tanpa deteksi elektris), tetapi pemberian pakan yang sedang berjalan hilang dan penanda jadwal yang sudah dijalankan dapat sudah tersimpan di NVS; alasan reset dilaporkan lewat event `boot` (§10.6).
>
> **Selisih `sim.js` vs target firmware:** `sim.js` hanya menangani `manual_feed` (ACK `ok`, level −2 per porsi) dan `ping`. `set_schedule` / `set_threshold` / `set_rtc` / `get_state` **tidak di-ACK** oleh `sim.js` → akan `timeout` di platform. Firmware ESP32 wajib meng-ACK semua tipe (lihat §10.5).

**Kerangka firmware (ilustratif — bukan kode final):**
```cpp
#include <WiFi.h>
#include <PubSubClient.h>

const char* DEVICE_ID     = "feeder01";
const char* TOPIC_TELEM   = "feeder/feeder01/telemetry";
const char* TOPIC_CMD     = "feeder/feeder01/command";
const char* TOPIC_ACK     = "feeder/feeder01/ack";
const char* TOPIC_STATUS  = "feeder/feeder01/status";
const unsigned long TELEMETRY_MS = 15000;      // 10-30 s

WiFiClient net;
PubSubClient mqtt(net);
unsigned long tTelemetry = 0;
enum FeedPhase : uint8_t { FEED_IDLE, FEED_OPENING, FEED_OPEN, FEED_CLOSING, FEED_SETTLE, FEED_GAP };
FeedPhase phase = FEED_IDLE;
bool stepperBusy = false;                      // state='feeding' saat true

void connectMqtt() {
  mqtt.setServer(BROKER_IP, 1883);
  mqtt.setCallback(onMessage);                 // dijalankan di dalam mqtt.loop()
  if (mqtt.connect(DEVICE_ID, nullptr, nullptr,
                   TOPIC_STATUS, 1, true, "offline")) {   // LWT
    mqtt.publish(TOPIC_STATUS, "online", true);           // birth
    mqtt.subscribe(TOPIC_CMD);
  }
}

// callback sinkron = satu thread dengan loop()
void onMessage(char* topic, byte* payload, unsigned int len) {
  if (strcmp(topic, TOPIC_CMD) != 0) return;   // abaikan pesan non-command
  // parse JSON -> command_id, type, payload
  const char* result = "ok";
  if      (strcmp(type, "manual_feed")   == 0) startFeed(portions);   // set stepperBusy, bukan delay()
  else if (strcmp(type, "set_schedule")  == 0) saveSchedules(payload);
  else if (strcmp(type, "set_threshold") == 0) saveThreshold(payload);
  else if (strcmp(type, "set_rtc")       == 0) setRtc(payload);
  // ACK untuk SEMUA tipe (sukses maupun gagal)
  char ack[192];
  snprintf(ack, sizeof(ack),
           "{\"command_id\":\"%s\",\"result\":\"%s\",\"message\":\"%s\"}",
           command_id, result, msg);
  mqtt.publish(TOPIC_ACK, ack);
}

void loop() {
  if (!mqtt.connected()) connectMqtt();   // reconnect + publish birth lagi
  mqtt.loop();                            // RX/TX + keepalive
  stepperTick();                          // satu langkah tiap 2 ms via millis()
  feedTick();                             // FSM pakan IDLE/OPENING/OPEN/CLOSING/SETTLE/GAP
  checkLocalSchedule();                   // non-blocking (millis())
  if (millis() - tTelemetry >= TELEMETRY_MS) {
    tTelemetry = millis();
    publishTelemetry();                   // {device, state, distance_cm}
  }
}
```

**State machine pemberian pakan (stepper):**

```mermaid
stateDiagram-v2
  [*] --> FEED_IDLE
  FEED_IDLE --> FEED_OPENING: feedStart() memanggil stepperOpen()
  FEED_OPENING --> FEED_OPEN: stepperAtTarget()
  FEED_OPEN --> FEED_CLOSING: PORTION_OPEN_MS 1000 ms, memanggil stepperClose()
  FEED_CLOSING --> FEED_SETTLE: stepperAtTarget()
  FEED_SETTLE --> FEED_GAP: STEPPER_SETTLE_MS 300 ms dan jobRemaining masih tersisa setelah decrement
  FEED_SETTLE --> FEED_IDLE: jobRemaining habis, finishFeed() mengukur jarak dan publish
  FEED_GAP --> FEED_OPENING: PORTION_GAP_MS 200 ms, memanggil stepperOpen()
```

**Timing & konstanta stepper (target firmware):**

| Parameter | Nilai |
|---|---|
| Motor | 28BYJ-48 5VDC, gearbox 1:64, 2048 langkah penuh/rev (`STEPPER_STEPS_PER_REV`) |
| Buka penuh | 256 langkah = 45° (`STEPPER_OPEN_STEPS`, `STEPPER_OPEN_DEG`) |
| Langkah | 2 ms per langkah (`STEPPER_STEP_MS`), satu langkah per `hw::stepperTick()` via `millis()` tanpa `delay()` |
| Urutan full-step | Dua kumparan aktif, IN1..IN4 = `1100` → `0110` → `0011` → `1001` (1 = energized); maju 256 langkah membuka 45°, reverse menutup ke 0°; kumparan de-energized di target |
| Open travel | 256 × 2 ms = **512 ms** |
| Close travel | **512 ms** |
| Dwell open | **1000 ms** (`PORTION_OPEN_MS`) |
| Settle | **300 ms** (`STEPPER_SETTLE_MS`) |
| Gap | **200 ms** (`PORTION_GAP_MS`) |
| Siklus 1 porsi | 512 + 1000 + 512 + 300 = **2324 ms** |
| 2 porsi | 2324 + (200 + 512 + 1000 + 512 + 300) = **4848 ms** |
| 10 porsi | 2324 + 9 × 2524 = **25040 ms** (di bawah timeout ACK 30 s) |

- `FEED_SETTLE → FEED_GAP` bila `jobRemaining > 0` setelah decrement dan `STEPPER_SETTLE_MS` (300 ms) telah lewat; jika `jobRemaining` habis → `finishFeed()` (ukur jarak, publish) → `FEED_IDLE`.
- `setup()`/`begin()` menginisialisasi GPIO25/26/27/32 sebagai output LOW, `ready=true`, posisi 0, dan menulis serial `[stepper] siap (IN1=GPIO25 IN2=GPIO26 IN3=GPIO27 IN4=GPIO32)`; tanpa deteksi elektris; LCD `errorName` = `Stepper`.
- API `hw`: `bool stepperReady()`, `void stepperOpen()`, `void stepperClose()`, `void stepperMoveTo(int targetSteps)`, `bool stepperAtTarget()`, `void stepperTick()`; FSM pakan: `FEED_IDLE`, `FEED_OPENING`, `FEED_OPEN`, `FEED_CLOSING`, `FEED_SETTLE`, `FEED_GAP`.
- `finishFeed()` mengukur jarak dan mempublikasikan hasil seperti sebelumnya.

### 12.4 Broker MQTT (`broker.py` — amqtt tertanam, atau mosquitto eksternal)
```mermaid
flowchart TD
  B0["Broker start"] --> L["listen TCP :1883 (BROKER_BIND)"]
  L --> AUTH["anonymous auth (dev only)"]
  AUTH --> C["Client CONNECT (clientId)"]
  C --> SESS{"clean session?"}
  SESS -- "false" --> RETAIN_S["pertahankan sesi/subscription"]
  SESS -- "true" --> FRESH["sesi baru"]
  RETAIN_S --> OPS
  FRESH --> OPS

  OPS{"Operasi client"} --> SUBQ["SUBSCRIBE topik"] --> STORE_SUB["daftarkan subscription (dengan wildcard +)"]
  OPS --> PUBQ["PUBLISH pesan"]
  PUBQ --> FAN["fan-out ke semua subscriber yang topiknya cocok"]
  PUBQ --> RET{"retain=true?"}
  RET -- "ya" --> RETAINC["simpan sebagai pesan retained per topik"]
  RET -- "tidak" --> FAN
  RETAINC --> FAN
  STORE_SUB -.->|"saat client baru subscribe"| PUSH_RET["kirim pesan retained yang cocok"]
  C -.->|"koneksi putus"| LWT["terbitkan LWT client (status 'offline')"]
```

### 12.5 Platform Worker / Ingest (`mqtt.py` + `handlers.py`)
```mermaid
flowchart TD
  W0["Worker.start(): connect_async + loop_start"] --> OC{"on_connect?"}
  OC -- "gagal" --> FAIL["on_connect_fail → log, paho retry"] --> OC
  OC -- "sukses" --> SUB["subscribe feeder/+/telemetry, ack, status, state"]
  SUB --> MSG["on_message(topic, payload)"]
  MSG --> TAIL["tail.append(raw) → buffer tab Live"]
  TAIL --> SPLIT["split topic → prefix / device_code / kind"]
  SPLIT --> VAL{"3 bagian & prefix cocok?"}
  VAL -- "tidak" --> DROP["abaikan"]
  VAL -- "ya" --> J["json.loads; status boleh string biasa"]
  J --> KIND{"kind"}
  KIND -- "telemetry" --> HT["handle_telemetry()"]
  KIND -- "ack" --> HA["handle_ack()"]
  KIND -- "status" --> HS["handle_status()"]
  KIND -- "state" --> HST["handle_state()"]
  HT --> GUARD["try/except → log_err bila gagal"]
  HA --> GUARD
  HS --> GUARD
  HST --> GUARD
```

### 12.6 Database SQLite (`db.py`)
```mermaid
flowchart TD
  D0["db.init_db()"] --> EX{"tabel 'devices' ada?"}
  EX -- "tidak" --> SCH["executescript(schema.sql): tabel + view + seed"]
  EX -- "ya" --> SKIP["lewati"]
  SCH --> CONN["koneksi thread-local<br/>WAL · busy_timeout 5 s · FK on"]
  SKIP --> CONN
  CONN --> READ["READ (UI, cache 2 s)<br/>v_device_status, telemetry_series, list_*"]
  CONN --> TX["WRITE via transaction(): BEGIN IMMEDIATE"]
  TX --> INS["INSERT telemetry / commands / feeding_logs / notifications"]
  TX --> UPD["UPDATE ack · timeout · threshold · is_read · touch_device"]
```

### 12.7 Web UI — Streamlit (`app.py`)
```mermaid
flowchart TD
  U0["Sesi browser terhubung"] --> RT["runtime = get_runtime()<br/>(broker+worker+sweeper)"]
  RT --> SID["Sidebar: list_devices() → selectbox device"]
  SID --> GUARD{"device ada?"}
  GUARD -- "tidak" --> STOP["st.error + st.stop"]
  GUARD -- "ya" --> SIX["render 6 tab"]
  SIX --> ACT{"aksi user"}
  ACT -- "pilih device / muat ulang" --> CLR["clear_reads() + rerun"]
  ACT -- "lihat saja" --> CACHED["baca via st.cache_data ttl 2-5 s"]
  ACT -- "kirim perintah" --> SCMD["send_command(worker.client, ...)"]
  SCMD --> CLR
  CLR --> SIX
  CACHED --> SIX
```

### 12.8 CLI (`cli.py`)
```mermaid
flowchart TD
  C0["python cli.py type device json"] --> P["parse argumen + payload JSON"]
  P --> INIT["db.init_db()"]
  INIT --> CONN["mqtt connect + loop_start"]
  CONN --> RDY{"broker merespons < 5 s?"}
  RDY -- "tidak" --> ERR["stderr: broker tidak merespons"]
  RDY -- "ya" --> SC["send_command() → insert DB + publish"]
  SC --> OUT["print command_id"]
  OUT --> DISC["loop_stop + disconnect"]
```

### 12.9 Node-RED (legacy, opsional)
```mermaid
flowchart LR
  INJ["inject periodik"] --> FUN["function: bangun payload {level, state}"]
  FUN --> MOUT["mqtt out → feeder/&lt;dev&gt;/telemetry"]
  MIN["mqtt in ← feeder/&lt;dev&gt;/command"] --> DBG["debug / balas ack"]
```

### 12.10 Siklus Hidup Perintah (outbound → ack / timeout)
```mermaid
flowchart TD
  ACT["User klik aksi / cli.py"] --> SC["commands.send_command()"]
  SC --> TX[("BEGIN IMMEDIATE")]
  TX --> C1["INSERT commands (status='sent')"]
  C1 --> MF{"type == manual_feed?"}
  MF -- "ya" --> C2["INSERT feeding_logs (status='pending')"]
  MF -- "tidak" --> C3["publish feeder/&lt;dev&gt;/command (QoS 1)"]
  C2 --> C3
  C3 --> COMMIT[("COMMIT")]

  COMMIT --> ACK{"device balas ack?"}
  ACK -- "ya, result=ok" --> OK["apply_ack()<br/>command=success · log=success"]
  OK --> AFTER["attach_feed_level_after()"]
  ACK -- "ya, result!=ok" --> FAIL["command=failed · log=failed<br/>+ notifikasi feed_failed"]
  ACK -- "tidak ada ack" --> SW["Sweeper: > 30 s → status=timeout<br/>log gagal + 'timeout'"]
```

### 12.11 Ingest Telemetry & Logika Alert (`handlers.py`)
```mermaid
flowchart TD
  MSG["pesan masuk feeder/&lt;dev&gt;/telemetry"] --> T["tail.append() (untuk tab Live)"]
  T --> P["json.loads → dict"]
  P --> D["distance_cm?"]
  D -- "ada" --> PCT["compute_pct()<br/>(empty - d)/(empty - full)*100, clamp 0..100"]
  D -- "tidak" --> RAW["pakai feed_level_pct / level"]
  PCT --> INS["INSERT telemetry<br/>+ touch_device(online=true)"]
  RAW --> INS
  INS --> EV{"evaluate_feed_alerts(pct)"}
  EV --> E0{"pct <= 0?"}
  E0 -- "ya" --> E1["resolve feed_low<br/>insert feed_empty bila belum ada"]
  E0 -- "tidak" --> E2{"pct <= threshold?"}
  E2 -- "ya" --> E3["resolve feed_empty<br/>insert feed_low bila belum ada"]
  E2 -- "tidak" --> E4["resolve feed_low + feed_empty"]
  E4 --> WV["evaluate_water_alerts(ph, tds_ppm)"]
  E1 --> WV
  E3 --> WV
  WV --> W0{"ph < ph_min?"}
  W0 -- "ya" --> W1["resolve ph_high<br/>insert ph_low bila belum ada"]
  W0 -- "tidak" --> W2{"ph > ph_max?"}
  W2 -- "ya" --> W3["resolve ph_low<br/>insert ph_high bila belum ada"]
  W2 -- "tidak" --> W4["resolve ph_low + ph_high"]
  W1 --> W5{"tds_ppm > tds_max_ppm?"}
  W3 --> W5
  W4 --> W5
  W5 -- "ya" --> W6["insert tds_high bila belum ada"]
  W5 -- "tidak" --> W7["resolve tds_high"]
```

---

## 13. SKENARIO (Web → MQTT → DB)

### 13.1 Startup & Telemetry + Alert
```mermaid
sequenceDiagram
    participant D as ESP32 (feeder01)
    participant B as Broker MQTT
    participant P as Platform (Python)
    participant DB as SQLite feeder_db

    D->>B: CONNECT (clientId=feeder01, LWT offline)
    D->>B: PUBLISH status "online" (retain)
    B-->>P: status "online"
    P->>DB: devices.is_online=1 + tutup alert offline
    D->>B: SUBSCRIBE feeder/feeder01/command

    loop tiap 10-30 detik
        D->>B: PUBLISH telemetry {distance_cm, state, ph, tds_ppm}
        B-->>P: telemetry
        P->>DB: INSERT telemetry + hitung persen (kalibrasi)
        alt persen <= threshold
            P->>DB: INSERT notifications feed_low/feed_empty (anti-spam)
        else persen sehat
            P->>DB: tutup alert feed_low/feed_empty yang terbuka
        end
        alt pH di luar ph_min..ph_max atau TDS > tds_max_ppm
            P->>DB: INSERT notifications ph_low/ph_high/tds_high (anti-spam)
        else kualitas air normal
            P->>DB: tutup alert kualitas air yang terbuka
        end
    end
```

### 13.2 Manual Feed (sukses)
```mermaid
sequenceDiagram
    participant U as User (Dashboard/CLI)
    participant P as Platform
    participant DB as SQLite
    participant B as Broker
    participant D as ESP32

    U->>P: minta feed manual (2 porsi)
    P->>DB: INSERT commands (sent) + feeding_logs (pending)
    P->>B: PUBLISH command {command_id, manual_feed, {portions:2}}
    B-->>D: command
    D->>D: buka gate/motor stepper (2 porsi)
    D->>B: PUBLISH telemetry {state:"feeding"} (opsional)
    D->>B: PUBLISH ack {command_id sama, result:"ok"}
    B-->>P: ack
    P->>DB: commands -> success, feeding_logs -> success + level after
    P-->>U: status: berhasil
```

### 13.3 Gagal / Timeout / Device Mati
```mermaid
sequenceDiagram
    participant P as Platform
    participant DB as SQLite
    participant B as Broker
    participant D as ESP32

    alt ack result != ok
        D->>B: ack {result:"error_stepper"}
        P->>DB: commands -> failed + notifikasi feed_failed (critical)
    else tidak ada ack 30 detik
        P->>DB: commands -> timeout, feeding_logs -> failed
    else device mati/putus (LWT)
        B-->>P: status "offline" (retained, otomatis dari broker)
        P->>DB: devices.is_online=0 + notifikasi device_offline
    end
```

### 13.4 Skenario per Fitur (S1–S17)

**S1. Buka dashboard & pilih device (read-only)**
```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant W as Web (app.py)
    participant DB as SQLite
    U->>W: GET /
    W->>DB: list_devices()
    DB-->>W: daftar device
    W-->>U: sidebar: selectbox device + Broker/Worker/DB/Timeout
    U->>W: pilih device
    W-->>U: render 6 tab (Status aktif)
```

**S2. Monitor Status (auto-refresh 2 s)**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    loop tiap 2 detik (st.fragment)
        W->>DB: device_status(id) → v_device_status
        DB-->>W: level, jarak, state, online, kalibrasi
        W-->>U: 4 metric + badge alert (habis/menipis/sehat)
    end
```

**S3. Monitor Live (grafik + pesan MQTT)**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    participant WK as Worker (in-memory)
    U->>W: pilih rentang 1/6/24 jam
    W->>DB: telemetry_series(id, utcnow - rentang)
    DB-->>W: baris telemetry
    W-->>U: line chart (sisa pakan %, jarak cm)
    W->>WK: tail_snapshot()
    WK-->>W: 200 pesan MQTT terakhir
    W-->>U: tabel pesan terbaru
```

**S4. Alerts — baca / tandai dibaca**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    W->>DB: list_notifications(id, unread_only)
    DB-->>W: daftar notifikasi
    W-->>U: kartu alert + tombol 'Baca'
    alt klik 'Baca' satu item
        U->>W: mark_notification_read(note_id)
    else klik 'Tandai semua dibaca'
        U->>W: mark_all_notifications_read(id)
    end
    W->>DB: UPDATE notifications SET is_read=1
    W->>W: clear_reads() + rerun
```

**S5. History pemberian pakan**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    U->>W: pilih periode 1/7/30 hari
    W->>DB: list_feeding_logs(id, since UTC, until UTC)
    DB-->>W: baris + join nama jadwal
    W-->>U: tabel + ringkasan (sukses / gagal-tertunda)
```

**S6. Schedules — tambah & aktif/nonaktif (lokal, tanpa device)**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    alt tambah jadwal
        U->>W: submit form (nama, jam, porsi)
        W->>DB: insert_schedule(id, ...)
    else toggle
        U->>W: klik Aktif/Nonaktif
        W->>DB: set_schedule_active(schedule_id, not is_active)
    end
    W->>W: clear_reads() + rerun
    W-->>U: tabel jadwal ter-update
```

**S7. Schedules — kirim `set_schedule` ke device**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    participant B as Broker
    participant D as Device
    U->>W: klik 'Kirim jadwal aktif ke device'
    W->>DB: active_schedules(id)
    DB-->>W: jadwal aktif
    W->>B: PUBLISH command set_schedule {schedules}
    Note over W,DB: send_command() lebih dulu INSERT commands(sent)
    B-->>D: command
    D->>B: ACK {command_id, result}
    B-->>W: ack
    W->>DB: commands → success/failed
    W-->>U: command_id
```

**S8. Control — Pakan manual (sukses)**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    participant B as Broker
    participant D as Device
    U->>W: klik 'Beri pakan sekarang' (portions)
    W->>DB: BEGIN IMMEDIATE: INSERT commands(sent) + feeding_logs(pending)
    W->>B: PUBLISH manual_feed {command_id, portions}
    B-->>D: command
    D->>D: stepper × portions
    D->>B: ACK {command_id sama, result:'ok'}
    B-->>W: ack
    W->>DB: commands=success, feeding_logs=success + feed_level_after
    W-->>U: sukses (menunggu ack terpenuhi)
```

**S9. Control — Pakan manual (gagal / ack error)**
```mermaid
sequenceDiagram
    participant W as Web/Platform
    participant DB as SQLite
    participant B as Broker
    participant D as Device
    D->>B: ACK {command_id, result:'error_stepper'}
    B-->>W: ack
    W->>DB: commands=failed, feeding_logs=failed
    W->>DB: INSERT notifications (feed_failed, critical)
```

**S10. Control — Pakan manual (tidak ada ack → timeout)**
```mermaid
sequenceDiagram
    participant W as Web/Platform
    participant DB as SQLite
    participant SW as Sweeper (10 s)
    Note over W,DB: command tersimpan status 'sent'
    SW->>DB: tiap 10 s cek created_at < now - 30 s
    DB-->>SW: 1 command stale
    SW->>DB: commands=timeout, feeding_logs=failed 'timeout'
```

**S11. Control — `set_threshold`**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    participant B as Broker
    participant D as Device
    U->>W: ubah threshold + klik set_threshold
    W->>DB: set_low_feed_threshold(id, pct)
    W->>B: PUBLISH set_threshold {threshold_pct}
    B-->>D: command
    D->>B: ACK {command_id, result}
    B-->>W: ack
    W->>DB: commands → success/failed
```

**S12. Control — `get_state`**
```mermaid
sequenceDiagram
    participant W as Web
    participant DB as SQLite
    participant B as Broker
    participant D as Device
    W->>DB: INSERT commands(get_state, sent)
    W->>B: PUBLISH get_state {}
    B-->>D: command
    D->>B: ACK {command_id, result:'ok', message:state lengkap}
    B-->>W: ack
    W->>DB: commands=success
```

**S13. Control — `set_rtc`**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    participant DB as SQLite
    participant B as Broker
    participant D as Device
    U->>W: pilih tanggal + jam → set_rtc
    W->>DB: INSERT commands(set_rtc)
    W->>B: PUBLISH set_rtc {datetime}
    B-->>D: command
    D->>D: set RTC internal
    D->>B: ACK
    B-->>W: ack
    W->>DB: commands=success
```

**S14. Device online (birth)**
```mermaid
sequenceDiagram
    participant D as Device
    participant B as Broker
    participant W as Worker
    participant DB as SQLite
    D->>B: CONNECT + PUBLISH status 'online' (retain)
    B-->>W: status 'online'
    W->>DB: ensure_device() + touch_device(online=1)
    W->>DB: resolve_notifications(['device_offline'])
```

**S15. Device offline (LWT)**
```mermaid
sequenceDiagram
    participant D as Device
    participant B as Broker
    participant W as Worker
    participant DB as SQLite
    D--xB: koneksi putus
    B-->>W: status 'offline' (LWT, retain)
    W->>DB: touch_device(online=0)
    W->>DB: INSERT notifications (device_offline) bila belum ada
```

**S16. Telemetry — alert level pakan & kualitas air**
```mermaid
sequenceDiagram
    participant D as Device
    participant B as Broker
    participant W as Worker
    participant DB as SQLite
    participant U as User
    D->>B: PUBLISH telemetry {distance_cm, ph, tds_ppm}
    B-->>W: telemetry
    W->>DB: INSERT telemetry (+ hitung % dari kalibrasi)
    alt pct <= 0
        W->>DB: resolve feed_low; INSERT feed_empty (bila belum ada)
    else pct <= threshold
        W->>DB: resolve feed_empty; INSERT feed_low (bila belum ada)
    else pct sehat
        W->>DB: resolve feed_low + feed_empty
    end
    alt pH < ph_min atau pH > ph_max
        W->>DB: INSERT ph_low / ph_high (bila belum ada)
    else pH normal
        W->>DB: resolve ph_low + ph_high
    end
    alt tds_ppm > tds_max_ppm
        W->>DB: INSERT tds_high (bila belum ada)
    else TDS normal
        W->>DB: resolve tds_high
    end
    Note over U,DB: User melihat hasilnya di tab Status/Live/Alerts
```

**S17. Muat ulang data (clear cache)**
```mermaid
sequenceDiagram
    participant U as User
    participant W as Web
    U->>W: klik 'Muat ulang data'
    W->>W: clear_reads() (kosongkan st.cache_data)
    W->>W: st.rerun()
    W-->>U: data terbaru dari DB (worker sudah menulis di belakang)
```

### 13.5 Matriks Skenario → Instance
| Skenario | Web | MQTT | DB | Hardware |
|---|---|---|---|---|
| S1 Buka & pilih device | ✅ | – | ✅ | – |
| S2 Status | ✅ | – | ✅ | – |
| S3 Live | ✅ | ✅ (tail) | ✅ | – |
| S4 Alerts | ✅ | – | ✅ | – |
| S5 History | ✅ | – | ✅ | – |
| S6 Jadwal (lokal) | ✅ | – | ✅ | – |
| S7 set_schedule | ✅ | ✅ | ✅ | ✅ |
| S8 manual_feed sukses | ✅ | ✅ | ✅ | ✅ |
| S9 manual_feed gagal | ✅ | ✅ | ✅ | ✅ |
| S10 timeout | ✅ | ✅ | ✅ | ✅ |
| S11 set_threshold | ✅ | ✅ | ✅ | ✅ |
| S12 get_state | ✅ | ✅ | ✅ | ✅ |
| S13 set_rtc | ✅ | ✅ | ✅ | ✅ |
| S14 device online | ✅* | ✅ | ✅ | ✅ |
| S15 device offline | ✅* | ✅ | ✅ | ✅ |
| S16 telemetry alert | ✅* | ✅ | ✅ | ✅ |
| S17 muat ulang | ✅ | – | ✅ | – |

\* Terlihat oleh user melalui tab Status / Live / Alerts (bukan aksi langsung).

---

# BAGIAN D — TRACEABILITY & TESTING

## 14. KRITERIA PENERIMAAN (ACCEPTANCE CRITERIA)
| Req | Kriteria penerimaan | Metode uji |
|---|---|---|
| FR-01 | Grafik menampilkan titik telemetry untuk rentang 1/6/24 jam | Visual + hitung jumlah titik (S3) |
| FR-02 | 4 metric (level, jarak, state, online) + badge alert tampil & ter-refresh ≤ 2 s | Visual, ukur interval refresh (S2) |
| FR-03 | Klik feed → device menerima `manual_feed`, ack `ok` → status `success`; gagal/timeout tercatat | S8 / S9 / S10 |
| FR-04 | Klik `get_state` → ack berisi state lengkap → command `success` | S12 |
| FR-05 | Jadwal tersimpan di DB & terkirim via `set_schedule`; aktif/nonaktif bekerja | S6 / S7 |
| FR-06 | Threshold berubah di DB & device menerima `set_threshold` | S11 |
| FR-07 | Keempat tipe notifikasi muncul; anti-spam (tidak berulang tiap telemetry); bisa ditandai dibaca | S4 / S16 / S15 |
| FR-08 | Tabel riwayat + ringkasan sukses/gagal tampil untuk 1/7/30 hari | S5 |
| FR-09 | Nilai pH terakhir tampil di Status dan grafiknya di Live; setiap sampel tersimpan di `telemetry` | Visual + query DB (S2/S3/S16) |
| FR-10 | Nilai TDS terakhir tampil di Status dan grafiknya di Live; setiap sampel tersimpan | Visual + query DB (S2/S3/S16) |
| FR-11 | `ph_low`/`ph_high`/`tds_high` muncul saat melewati ambang dan tertutup saat normal; ambang bisa diubah dari Control (input TDS 0–1000 ppm, default 500, langkah 10) | S4/S16 |
| NFR-01 | Tidak ada pesan hilang pada rantai device→MQTT→DB→Web | Uji transmisi berulang (S14–S16) |
| NFR-02 | Round-trip manual feed ≤ 2 s; command tanpa ack → `timeout` pada 30 s | Ukur waktu (S8 / S10) |
| NFR-03 | Deviasi persen sisa pakan ≤ 5% vs pengukuran manual | Bandingkan nilai (S16) |
| NFR-04 | Eksekusi jadwal menyimpang ≤ 60 s dari jam terjadwal | Catat waktu eksekusi device (firmware) |
| NFR-05 | Broker berjalan tanpa auth/TLS; hanya di jaringan lokal | Konfigurasi (A2) |
| NFR-06 | Sistem valid untuk 1 device `feeder01` | Konfigurasi (A4) |
| NFR-07 | Galat konversi pH dan TDS terhadap titik kalibrasi tercatat di sheet uji (`TDS`: 0/100/250/500 ppm ×3; rata-rata error ≤ 10%, galat absolut maks ≤ 100 ppm, respons 500 ppm ± 50 ppm/120 s, stabil 10 bacaan) | Bandingkan nilai (`Data Uji Excel.xlsx`) |

## 15. MATRIKS TRACEABILITY
| Req | Fitur / Kebutuhan | Skenario | Implementasi (berkas) | Dokumen sumber |
|---|---|---|---|---|
| FR-01 | Grafik sensor periodik | S3 | `app.py::render_live`, `db.py::telemetry_series`, `handlers.py` | DASHBOARD_FLOWCHART §5 |
| FR-02 | Data terakhir + badge | S2 | `app.py::render_status`, `database/schema.sql::v_device_status` | DASHBOARD_FLOWCHART §4 |
| FR-03 | Pakan manual | S8–S10 | `app.py::render_control`, `commands.py::send_command/apply_ack`, `handlers.py::handle_ack`, sweeper `runtime.py` | DEVICE_PROTOCOL §3/§5.2–5.3 |
| FR-04 | get_state | S12 | `app.py::render_control`, `commands.py` | DEVICE_PROTOCOL §3 |
| FR-05 | Schedules | S6 / S7 | `app.py::render_schedules`, `db.py::insert_schedule/set_schedule_active/active_schedules` | DASHBOARD_FLOWCHART §8 |
| FR-06 | Threshold | S11 | `app.py::render_control`, `db.py::set_low_feed_threshold`, `commands.py` | DASHBOARD_FLOWCHART §9 |
| FR-07 | Alerts/notifikasi | S4 / S9 / S15 / S16 | `app.py::render_alerts`, `handlers.py`, `db.py` (notifications) | DATABASE_PLAN §3.6 |
| FR-08 | History | S5 | `app.py::render_history`, `db.py::list_feeding_logs` | DASHBOARD_FLOWCHART §7 |
| FR-09/10 | Monitoring pH & TDS | S2 / S3 / S16 | `app_pages/status.py`, `app_pages/live.py`, `ui.py::water_charts` / `ui.py::fmt_tds`, `handlers.py::handle_telemetry`, `db.py::telemetry_series` | — |
| FR-11 | Alert kualitas air + ambang lokal | S4 / S16 | `handlers.py::evaluate_water_alerts`, `app_pages/control.py`, `db.py::set_water_thresholds`, `schema.sql` | — |
| NFR-01 | Keandalan | S14–S16 | `mqtt.py`, `handlers.py`, `db.py` | — |
| NFR-02 | Latensi & timeout | S8 / S10 | `runtime.py` (sweeper), `config.COMMAND_TIMEOUT_SEC` | DATABASE_PLAN §7 |
| NFR-03 | Akurasi sensor | S16 | `handlers.py::compute_pct`, `devices.sensor_full_cm/empty_cm` | DATABASE_PLAN §2 |
| NFR-04 | Akurasi penjadwalan | — | firmware `checkLocalSchedule()` | FLOWCHART_PER_INSTANCE A1 |
| NFR-05 | Keamanan (constraint) | A2 | `broker.py` (anonymous) | MQTT_FOUNDATION_PLAN |
| NFR-06 | Skala (constraint) | A4 | seed `feeder01` | schema.sql §8 |
| NFR-07 | Akurasi kualitas air | — | `firmware/esp32_feeder` (`measureTds`, polinomial TDS 25 °C), `config.h` (`TDS_CAL_*`, `TDS_*`), `hw.cpp` (`tdsFromMv`, `phFromMv`) | — |

---

# BAGIAN E — PROYEK

## 16. TIMELINE & MILESTONES (Sept 2026 - Jan 2027)
- **Tahap 1 (Sept 2026) — SELESAI:** Infrastruktur Simulasi & Jaringan (Studi Literatur, MQTT Broker, integrasi MQTT ke simulator JS).
- **Tahap 2 (Okt 2026) — SEDANG BERJALAN:** Web Dashboard & Database SQLite, integrasi penuh simulator <-> MQTT <-> DB <-> Dashboard.
- **Tahap 3 (Nov 2026):** Perancangan Perangkat Keras (PCB, program ESP32, tes publish & subscribe fisik).
- **Tahap 4 (Des 2026):** Finalisasi (Perakitan fisik akuaponik, ambil data uji coba, analisis, penyusunan laporan).
- **Tahap 5 (Jan 2027):** Persiapan dan Sidang Tugas Akhir 2.

## 17. ASSUMPTIONS & DEPENDENCIES
- Broker MQTT dan SQLite berjalan di dalam satu proses Python yang sama; Mac lokal berperan sebagai host.
- Device (ESP32) dan host berada pada jaringan lokal yang sama dan stabil.
- Firmware device **wajib** meng-ACK semua tipe command (§10.5).
- Runtime: Python 3.14 + Pipenv (aplikasi), Node **v22** (`sim.js`).
- `sim.js` saat ini hanya meng-ACK `manual_feed` (+ `ping`); tipe lain akan `timeout` sampai firmware ESP32 menggantikannya.
- Kalibrasi pH tiga titik (buffer nominal 4,01/6,86/9,18; pH referensi meter 4,00/6,85/9,09 pada buffer 9,18 baru) memakai hasil capture 2026-12-26 di sheet `Kalibrasi pH` (`Data Uji Excel.xlsx`); status kecocokan model KONSISTEN. TDS memakai polinomial 25 °C yang dipetakan piecewise-linear melalui tiga titik kalibrasi (`TDS_CAL_RAW_A/B/C` → `TDS_CAL_PPM_A/B/C`: 58,486→0 [aquades 142,00 mV]; 323,667507→353,0 [larutan nominal 359 ppm 880,07 mV, kalibrasi ulang 16:40 dengan TDS meter 353 ppm]; 393,600837→486,0 [larutan nominal 500 ppm 1069,07 mV, kalibrasi ulang 17:06 dengan TDS meter 486 ppm; larutan masih valid, bacaan meter sesi sebelumnya 465–487]; 30-12-2026) dengan acuan TDS meter; titik B lama 338,004→351,14 [919,83 mV] dan titik C lama 377,474597→480,444 [1026,67 mV] historis/pre-rekalibrasi. Status uji: kalibrasi ulang B 16:40 (15 bacaan 880,07 mV, SD 0,96); validasi pasca-flash 16:42:11–16:42:38 10 bacaan rata-rata 352,22 ppm terhadap 353 ppm, SD 1,20, galat rerata bertanda -0,78 ppm (-0,221%), MAE 0,312%, galat maksimum 0,822% (lulus 5%); aquades 142 mV → 0,0 ppm; kalibrasi ulang C 17:06 (larutan 500 ppm valid; TDS meter 486 ppm); validasi pasca-flash 17:09:13–17:09:40 10 bacaan 486,0/485,2/484,5/485,2/483,0/483,0/484,5/484,5/481,6/481,6 ppm rata-rata 483,91 ppm terhadap 486 ppm, SD 1,53, galat rerata bertanda -2,09 ppm (-0,430%), MAE 0,430%, galat maksimum 0,905% (lulus 5%); window 500 ppm 15:54/16:22 dan data statis 359 ppm 14:49/15:10 historis/pre-rekalibrasi; konflik historis 14:06 500 ppm (971,33 mV/480,60 ppm) terprediksi 416,09 ppm (-13,42%), belum terselesaikan dan perlu sesi suhu terkontrol; suhu larutan tidak tercatat dan tanpa kompensasi; validasi 0/100/250/500 ppm belum lengkap (bukan validasi multi-titik final; sheet `TDS`, `Data Uji Excel.xlsx`). Audit konsistensi 30-12-2026: konstanta kalibrasi aktif tidak diubah; bacaan live 359 ppm 1013 mV → 445,7 ppm terhadap acuan 353 ppm tidak dapat diperbaiki dengan kalibrasi statis; verifikasi suhu/probe/referensi masih tertunda dan sensor belum dinyatakan konsisten/tervalidasi.

## 18. RISKS & MITIGATIONS
| Risiko | Mitigasi |
|---|---|
| Port 1883 sudah dipakai mosquitto | Aplikasi mendeteksi dan memakai broker yang sudah jalan (mode `existing`). |
| Pesan *retained* (`status`) terkirim ke subscriber tanpa memedulikan filter topik | Firmware wajib mengabaikan pesan yang topiknya bukan `feeder/<device>/command`. |
| `clientId` duplikat → sesi saling tendang | Gunakan clientId unik & stabil (`feeder01`); jangan jalankan dua proses dengan id sama. |
| `sim.js` tidak meng-ACK `set_schedule`/`set_threshold`/`set_rtc`/`get_state` | Diketahui & didokumentasikan; firmware ESP32 harus meng-ACK semua tipe. |
| Ketergantungan instalasi eksternal (brew/mosquitto) pernah terblokir | Broker tertanam (amqtt) menghilangkan ketergantungan pada service eksternal. |
| Kehilangan data saat reset | Data uji dapat dibuat ulang dari seed `database/schema.sql`. |
| Akurasi TDS ±10% F.S. dan tanpa kompensasi suhu (firmware asumsi 25 °C) | Kalibrasi piecewise-linear 3 titik `TDS_CAL_*` di `config.h` (titik B dikalibrasi ulang 16:40 30-12-2026; titik C 17:06 30-12-2026 pada larutan 500 ppm yang masih valid, TDS meter 486 ppm); aquades 0 ppm; validasi pasca-flash 16:42 10 bacaan rata-rata 352,22 ppm terhadap 353 ppm, SD 1,20, galat rerata bertanda -0,78 ppm (-0,221%), MAE 0,312%, galat maksimum 0,822% (lulus 5%); validasi pasca-flash 17:09 10 bacaan rata-rata 483,91 ppm terhadap 486 ppm, SD 1,53, galat rerata bertanda -2,09 ppm (-0,430%), MAE 0,430%, galat maksimum 0,905% (lulus 5%); window 500 ppm 15:54/16:22 dan data statis 359 ppm 14:49/15:10 dengan kalibrasi lama historis/pre-rekalibrasi; titik B lama 351,14 ppm dan C lama 480,444 ppm historis/pre-rekalibrasi; konflik 14:06 500 ppm (971,33 mV/480,60 ppm) terprediksi 416,09 ppm (-13,42%) dan belum terselesaikan; validasi 0/100/250/500 ppm belum lengkap; suhu tidak tercatat dan tanpa kompensasi; tren tetap terpakai untuk demo. Audit konsistensi 30-12-2026: konstanta kalibrasi aktif tidak diubah; bacaan live 359 ppm 1013 mV → 445,7 ppm terhadap acuan 353 ppm tidak dapat diperbaiki dengan kalibrasi statis; verifikasi suhu/probe/referensi tertunda dan sensor belum dinyatakan konsisten/tervalidasi. |
| Lonjakan arus motor stepper mengganggu ADC | Rel 5 V motor terpisah (catu 5 V eksternal, GND bersama) + kapasitor bulk C1 470–1000 µF dekat driver, C4 100 nF di driver, C2/C3 100 nF di modul pH/TDS; motor stepper dikendalikan state machine non-blocking; pembacaan pH/TDS memakai median 5 sampel. |
| DB lama tanpa kolom air | `db.init_db()` menambah kolom, membangun ulang `notifications`, dan membuat ulang view secara idempoten (kolom dan tipe lama dibersihkan). |

## 19. OPERASIONAL (STARTUP, VERIFIKASI, CHEATSHEET)

### 19.1 Yang perlu jalan
Hanya **dua** hal: (1) aplikasi platform — broker MQTT + SQLite + dashboard, satu proses Python (`dashboard/run.py`); (2) simulator device (`sim.js`). Tidak ada mosquitto/MySQL/service yang perlu di-start lebih dulu.

### 19.2 Start (2 terminal)
```bash
# Terminal 1 — platform
cd /Users/macbookpro/Documents/TA-UPH/dashboard
pipenv install          # hanya pertama kali / setelah Pipfile berubah
pipenv shell
python run.py           # -> http://localhost:8501

# Terminal 2 — simulator (butuh Node v22)
nvm use 22
node /Users/macbookpro/Documents/TA-UPH/sim.js
```

Log yang diharapkan saat start:
```
[feeder] broker tertanam berjalan di 0.0.0.0:1883
[feeder] worker terhubung & subscribe: feeder/+/telemetry  feeder/+/ack  feeder/+/status  feeder/+/state
[feeder] runtime siap — broker: embedded (0.0.0.0:1883), db: .../dashboard/feeder.db
[feeder] platform siap — broker: embedded (0.0.0.0:1883)
```

### 19.3 Verifikasi
Buka dashboard -> tab **Status** (sisa pakan bergerak tiap 3 detik) dan **Live**. Atau lewat CLI:
```bash
cd /Users/macbookpro/Documents/TA-UPH
sqlite3 -header -column dashboard/feeder.db "SELECT * FROM v_device_status;"

cd dashboard
pipenv run python cli.py manual_feed feeder01 '{"portions":2}'
```

### 19.4 Command CLI lain
```bash
pipenv run python cli.py get_state feeder01
pipenv run python cli.py set_threshold feeder01 '{"threshold_pct":25}'
pipenv run python cli.py stepper_test feeder01 '{"angle":45}'   # 0 = tertutup, 45 = terbuka
```

### 19.5 Inspeksi DB langsung (tanpa server)
```bash
sqlite3 dashboard/feeder.db "SELECT * FROM v_device_status;"
sqlite3 -header -column dashboard/feeder.db \
  "SELECT type, severity, message, created_at FROM notifications ORDER BY created_at DESC LIMIT 5;"
sqlite3 -header -column dashboard/feeder.db \
  "SELECT requested_at, trigger_type, portions, status, message FROM feeding_logs ORDER BY requested_at DESC LIMIT 10;"
sqlite3 -header -column dashboard/feeder.db \
  "SELECT name, feed_time, portions, is_active FROM schedules WHERE is_active = 1 ORDER BY feed_time;"
```

### 19.6 Live-stream transaksi MQTT (`mosquitto_sub`)
```bash
mosquitto_sub -h localhost -t 'feeder/#' -F '%I %t | %p'
mosquitto_sub -h localhost -t 'feeder/+/telemetry' -F '%I %t | %p'
mosquitto_sub -h localhost -t 'feeder/+/command' -F '%I %t | %p'
mosquitto_sub -h localhost -t 'feeder/#' -F '%I %t | %p' | tee mqtt.log
```
Catatan: `-F` mendukung `%I %U %t %p %j %q %r %l` (bukan `%H/%M/%S`); `-R` melewati pesan retained; broker tertanam (amqtt) tidak menulis log per-paket. Alternatif GUI: MQTT Explorer / MQTTX. Dashboard juga punya tail sendiri: tab **Live → "Pesan MQTT terbaru"** (200 pesan terakhir, in-memory).

### 19.7 Konfigurasi umum
| Kegiatan | Perintah |
|---|---|
| Ubah threshold alert | `sqlite3 dashboard/feeder.db "UPDATE devices SET low_feed_threshold_pct = 25 WHERE device_code = 'feeder01';"` |
| Ubah ambang kualitas air | `sqlite3 dashboard/feeder.db "UPDATE devices SET ph_min = 6.5, ph_max = 8.0, tds_max_ppm = 500 WHERE device_code = 'feeder01';"` |
| Kalibrasi sensor | `sqlite3 dashboard/feeder.db "UPDATE devices SET sensor_full_cm = 4.00, sensor_empty_cm = 20.00 WHERE device_code = 'feeder01';"` |
| Tambah jadwal | `sqlite3 dashboard/feeder.db "INSERT INTO schedules (device_id, name, feed_time, portions) SELECT id, 'Pakan Malam', '21:00:00', 1 FROM devices WHERE device_code = 'feeder01';"` |
| Ubah port / broker eksternal | `dashboard/.env` → `EMBED_BROKER`, `BROKER_BIND`, `MQTT_URL` |

### 19.8 Shut down & reset
`Ctrl+C` di kedua terminal (tidak ada service yang perlu dimatikan). Reset total data uji:
```bash
rm -f dashboard/feeder.db dashboard/feeder.db-wal dashboard/feeder.db-shm
# start ulang: skema + seed dibuat otomatis dari database/schema.sql
```

### 19.9 Troubleshooting
| Symptom | Fix |
|---|---|
| `pipenv: command not found` | `pip3 install --user pipenv` |
| Dashboard "terputus" | Broker tidak jalan; cek log terminal 1 / pastikan port 1883 tidak dipakai proses lain |
| `port 1883 sudah terpakai` | Ada mosquitto/broker lain — aplikasi memakainya (tidak masalah); untuk mode tertanam: `brew services stop mosquitto` |
| `sim.js` crash `Cannot find module ...mqtt` | Node versi salah; `nvm use 22` |
| `nvm: command not found` | Buka terminal baru / `source ~/.nvm/nvm.sh` |
| Data lama/aneh | Reset: `rm -f dashboard/feeder.db*` lalu start ulang |
| Perintah nyangkut `sent` | Device tidak membalas; setelah 30 s ditandai `timeout` (sweep tiap 10 s) |

### 19.10 Menjaga broker tertanam sebagai default (mosquitto dimatikan)
Tujuan: aplikasi **selalu** menjalankan **broker tertanam (amqtt)** di dalam proses Streamlit,
bukan memakai mosquitto yang mungkin terpasang di mesin. Kuncinya: port `1883` harus kosong saat
`python run.py` dijalankan (lihat logika pemilihan broker di §12.1).

Mosquitto dari Homebrew berjalan sebagai service yang auto-start saat login. Matikan sekaligus
lepaskan dari startup:

```bash
brew services stop mosquitto        # stop + unregister dari startup (tak kembali saat reboot/login)
brew services list | grep mosquitto # harus menampilkan status "none"
lsof -nP -iTCP:1883 -sTCP:LISTEN    # harus kosong
```

Setelah itu `python run.py` akan menulis:

```
[feeder] broker tertanam berjalan di 0.0.0.0:1883
[feeder] runtime siap — broker: embedded (0.0.0.0:1883), ...   # bukan "port 1883 sudah terpakai"
```

Catatan:
- Mosquitto **tetap terpasang** — `mosquitto_sub` / `mosquitto_pub` masih bisa dipakai sebagai
  klien untuk debug ke broker tertanam (lihat §19.6). Untuk melepas sepenuhnya:
  `brew uninstall mosquitto` (kehilangan CLI debug tersebut).
- Mengembalikan ke broker eksternal: `brew services start mosquitto` (aplikasi lalu mendeteksi
  port terpakai dan memakai broker itu, mode `existing`).
- Verifikasi proses: `lsof -nP -iTCP:1883 -sTCP:LISTEN` harus menunjuk ke proses **Python**,
  bukan `mosquitto`.

## 20. GLOSSARY
| Istilah | Arti |
|---|---|
| **MQTT** | Protokol messaging publish/subscribe yang dipakai device ↔ platform. |
| **Broker** | Server MQTT yang meneruskan pesan antar client (amqtt tertanam / Mosquitto). |
| **Retained** | Pesan terakhir yang disimpan broker dan langsung dikirim ke subscriber baru. |
| **LWT** | *Last Will and Testament* — pesan `offline` yang dipublish broker otomatis saat device mati. |
| **command_id** | ID unik command, di-echo di ack untuk korelasi. |
| **ack** | Balasan device atas sebuah command (sukses/gagal). |
| **Telemetry** | Data berkala dari device (jarak sensor, state, pH, TDS). |
| **TDS** | *Total Dissolved Solids* — padatan terlarut total air, diukur `sensor TDS analog (SEN0244)` di GPIO35; satuan ppm. |
| **ppm** | *Parts per million* (mg/L) — satuan TDS; hasil polinomial 25 °C yang dipetakan piecewise-linear 3 titik, dibatasi 0–1000 ppm. |
| **sensor TDS analog (SEN0244)** | Modul DFRobot Gravity Analog TDS Sensor SEN0244: 3,3–5,5 V, AOUT 0–2,3 V (0–1000 ppm, ±10% F.S. pada 25 °C, tanpa sensor suhu) yang masuk langsung ke GPIO35 (ADC1_CH7) tanpa pembagi tegangan; tegangan valid 80–2300 mV. |
| **TDS_CAL_*** | Titik kalibrasi TDS di `config.h` (`RAW_A/B/C` → `PPM_A/B/C`): 58,486→0 (aquades, 142,00 mV); 323,667507→353,0 (larutan nominal 359 ppm, 880,07 mV, kalibrasi ulang 16:40 dengan TDS meter 353 ppm); 393,600837→486,0 (larutan nominal 500 ppm, 1069,07 mV, kalibrasi ulang 17:06 dengan TDS meter 486 ppm); 30-12-2026, piecewise-linear. Titik B lama 338,004→351,14 (919,83 mV) dan titik C lama 377,474597→480,444 (1026,67 mV) historis/pre-rekalibrasi. Titik historis 14:06 (971,33 mV/480,6 ppm) digantikan; dengan B/C baru terprediksi 416,09 ppm (-13,42%), konflik belum terselesaikan. Audit konsistensi 30-12-2026: konstanta kalibrasi aktif tidak diubah; live 359 ppm 1013 mV → 445,7 ppm vs acuan 353 ppm tidak dapat diperbaiki dengan kalibrasi statis; verifikasi suhu/probe/referensi tertunda. |
| **State** | Snapshot kondisi lengkap device (jadwal, RTC, level pakan) dari topik `state`. |
| **Motor stepper 28BYJ-48** | Motor stepper 5VDC 4 fase unipolar (5 kabel: merah common ke motor +5V, 4 kumparan ke OUT1–OUT4), gearbox internal 1:64, 2048 langkah penuh/rev; 256 langkah = 45° buka. |
| **ULN2003A/ULN2003APG** | Driver Darlington array (board stepper ULN2003 5V): IN1–IN4 dari ESP32 GPIO25/26/27/32, OUT1–OUT4 ke kumparan motor, pin 8 GND, pin 9 COM ke motor +5V; logika 3,3 V diterima. |
| **Portion** | Satuan porsi pakan yang diberikan stepper. |
| **Hopper** | Wadah/penampung pakan yang diukur levelnya oleh sensor ultrasonik. |
| **Kalibrasi full/empty** | Jarak sensor saat hopper penuh dan kosong, untuk konversi jarak ke persen. |
| **WAL** | *Write-Ahead Logging* — mode SQLite yang mengizinkan baca & tulis bersamaan. |
| **Sweeper** | Thread berkala (10 s) yang menandai command tanpa ack sebagai `timeout`. |

## 21. DEPLOYMENT — STREAMLIT COMMUNITY CLOUD

Arsitektur deploy: `device / sim.js → broker MQTT eksternal → app Streamlit (worker) → SQLite`.
Streamlit Community Cloud hanya menerima HTTP, jadi **broker tidak berjalan di Cloud**; app dan
device bertemu di broker eksternal yang sama. App tidak menerima koneksi MQTT masuk.

Konfigurasi Cloud (panel **Secrets**):
- `EMBED_BROKER="false"`
- `MQTT_URL="mqtt://broker.hivemq.com:1883"` — atau broker ber-auth `mqtts://<host>:8883`
- `MQTT_TOPIC_PREFIX="feeder-ayurahmaw"` (harus sama dengan firmware/simulator)
- Opsional auth/TLS: `MQTT_USERNAME`, `MQTT_PASSWORD`, `MQTT_TLS="true"`

Konfigurasi device:
- `firmware/esp32_feeder/secrets.h`: `MQTT_HOST`, dan bila ber-auth juga
  `MQTT_PORT 8883`, `MQTT_USE_TLS 1`, `MQTT_USER`, `MQTT_PASS`.
- `TOPIC_PREFIX` di `config.h` harus sama dengan `MQTT_TOPIC_PREFIX` app.

Berkas deploy: main file path `dashboard/app.py`, dependensi `requirements.txt` di root,
tema `.streamlit/config.toml` di root (Cloud menjalankan app dengan CWD di root repo).

Batasan:
- **Filesystem ephemeral.** `feeder.db` dibuat ulang + di-seed saat restart/redeploy. Riwayat
  dipertahankan manual lewat sidebar **Data & backup** (unduh/unggah `feeder.db`); restore
  memakai SQLite backup API sehingga koneksi UI dan worker tetap valid.
- **Broker publik anonim.** Minimal gunakan prefix unik; lebih baik broker auth + TLS karena
  siapa pun yang tahu topic dapat mengirim `manual_feed`.
- Device id dari MAC (mis. `feeder-64008c`) otomatis dibuat di tabel `devices` saat kontak
  pertama; seed `feeder01` tetap ada tetapi akan tampak offline bila tidak ada device-nya.
