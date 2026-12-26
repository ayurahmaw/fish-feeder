# Laporan Hasil Kalibrasi dan Data Uji Sensor pH

## 1. Ringkasan

Kalibrasi tiga titik sensor pH DFRobot Gravity Analog pH V2 pada ESP32-WROOM-32
(GPIO34) selesai dilakukan pada **26 Desember 2026** dengan buffer nominal
**4,01 / 6,86 / 9,18**. Nilai acuan diambil dari pH meter pada masing-masing
buffer: **4,00 / 6,85 / 9,09**. Data mentah berupa 10 bacaan serial terakhir per
buffer; median mV masing-masing titik menjadi konstanta kalibrasi firmware.

Hasil utama:

- Konstanta firmware: `PH_CAL_PH_A = 6.85`, `PH_CAL_MV_A = 1698.0`;
  `PH_CAL_PH_B = 4.00`, `PH_CAL_MV_B = 2087.0`;
  `PH_CAL_PH_C = 9.09`, `PH_CAL_MV_C = 1275.0`.
- Slope segmen asam (4,00–6,85): **−136,49 mV/pH**.
- Slope segmen basa (6,85–9,09): **−188,84 mV/pH**.
- Kecocokan model tiga titik: rata-rata error rate **0,47%**, error absolut
  maksimum **0,081 pH** → status **KONSISTEN** (ambang rata-rata ≤ 2% dan
  maksimum ≤ 0,1 pH).
- Verifikasi pasca-flash pada buffer 9,18 baru: **9,11–9,13 pH** terhadap pH
  meter **9,09** (selisih +0,02 s.d. +0,04 pH; masih dalam toleransi ±0,10 pH).
- Nilai dan data mentah yang sama tersedia di `Data Uji/Data Uji Excel.xlsx` pada
  sheet **`Kalibrasi pH`** (data + formula) dan **`Laporan Kalibrasi`**
  (ringkasan siap cetak).

## 2. Identitas dan Kondisi Pengujian

| Parameter | Nilai |
|---|---|
| Tanggal | 26/12/2026 |
| Device ID | `feeder-64008c` |
| Firmware | 1.0.0 |
| Mikrokontroler | ESP32-WROOM-32 |
| Modul sensor | DFRobot Gravity Analog pH V2 (SEN0161-V2) |
| Probe | Probe BNC bawaan kit |
| Pin ADC | GPIO34 (ADC1) |
| Suplai | VCC 5 V, GND bersama, tanpa kapasitor bypass |
| Suhu | ±25 °C (asumsi; tanpa kompensasi suhu) |
| Buffer | Nominal 4,01 / 6,86 / 9,18; pH referensi pH meter 4,00 / 6,85 / 9,09 |

## 3. Metode

### 3.1 Pengambilan data kalibrasi

1. Probe dibilas dengan aquades suling lalu dikeringkan dengan tisu bebas serat.
2. Probe direndam dalam buffer, ditunggu hingga bacaan stabil, kemudian serial
   monitor 115200 mencatat baris `[ph] <mV> mV -> <pH> pH` setiap 3 detik.
3. Dari capture serial diambil **10 bacaan terakhir** per buffer; median mV
   dijadikan nilai kalibrasi titik tersebut.
4. pH referensi diambil dari pH meter pada buffer yang sama, bukan angka nominal
   botol.

### 3.2 Konversi firmware

Firmware memakai median 5 sampel (15 detik perataan) lalu mengonversi mV secara
piecewise-linear dengan titik tengah A = buffer nominal 6,86 sebagai batas:

- Jika `mV >= 1698`:
  `pH = 6,85 + (mV − 1698) × (4,00 − 6,85) / (2087 − 1698)`
- Jika `mV < 1698`:
  `pH = 6,85 + (mV − 1698) × (9,09 − 6,85) / (1275 − 1698)`

Bacaan di luar ketiga buffer diekstrapolasi memakai segmen terdekat. Tegangan
ADC valid 100–3200 mV; pH hasil dibatasi 0–14. Tidak ada kompensasi suhu.

## 4. Hasil Kalibrasi Tiga Titik

| Buffer | pH referensi (meter) | mV rata-rata | mV median | Std dev mV | Range mV | Konstanta firmware |
|---|---:|---:|---:|---:|---:|---|
| Buffer 4,01 (asam) | 4,00 | 2088,20 | 2087 | 7,67 | 19 | `PH_CAL_PH_B` / `PH_CAL_MV_B` |
| Buffer 6,86 (netral) | 6,85 | 1698,00 | 1698 | 3,83 | 13 | `PH_CAL_PH_A` / `PH_CAL_MV_A` |
| Buffer 9,18 (basa, baru) | 9,09 | 1275,50 | 1275 | 3,66 | 11 | `PH_CAL_PH_C` / `PH_CAL_MV_C` |

| Segmen | Rentang pH | Slope |
|---|---|---:|
| Asam | 4,00–6,85 | −136,49 mV/pH |
| Basa | 6,85–9,09 | −188,84 mV/pH |

Catatan pengambilan data:

- Buffer 4,01 dan 6,86: 16 bacaan capture, 10 bacaan terakhir dipakai; stabil.
- Buffer 9,18: buffer awal tidak stabil (std 26,7 mV, range 92 mV); setelah
  diganti buffer baru, 30 bacaan stabil (std 3,5 mV, range 12 mV) dan 10 bacaan
  terakhir dipakai.

## 5. Data Mentah 10 Bacaan per Buffer

| No | mV pH 4,01 | mV pH 6,86 | mV pH 9,18 | pH 4,01 | pH 6,86 | pH 9,18 |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2089 | 1707 | 1283 | 3,985 | 6,784 | 9,048 |
| 2 | 2080 | 1698 | 1281 | 4,051 | 6,850 | 9,058 |
| 3 | 2087 | 1698 | 1275 | 4,000 | 6,850 | 9,090 |
| 4 | 2087 | 1694 | 1275 | 4,000 | 6,871 | 9,090 |
| 5 | 2087 | 1694 | 1275 | 4,000 | 6,871 | 9,090 |
| 6 | 2098 | 1694 | 1275 | 3,919 | 6,871 | 9,090 |
| 7 | 2098 | 1699 | 1274 | 3,919 | 6,843 | 9,095 |
| 8 | 2098 | 1699 | 1273 | 3,919 | 6,843 | 9,101 |
| 9 | 2079 | 1699 | 1272 | 4,059 | 6,843 | 9,106 |
| 10 | 2079 | 1698 | 1272 | 4,059 | 6,850 | 9,106 |

Nilai pH pada tabel dihitung dengan konstanta kalibrasi final. Sumber data:
capture serial 26/12/2026 (10 bacaan terakhir per buffer).

## 6. Uji Kecocokan Model

| Buffer | pH referensi | Rata-rata pH | Std dev pH | Range pH | Error abs rata-rata (pH) | Error rate (%) | Error abs maks (pH) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Buffer 4,01 | 4,00 | 3,991 | 0,0562 | 0,1392 | 0,0425 | 1,06 | 0,081 |
| Buffer 6,86 | 6,85 | 6,848 | 0,0254 | 0,0871 | 0,0151 | 0,22 | 0,066 |
| Buffer 9,18 | 9,09 | 9,087 | 0,0194 | 0,0583 | 0,0122 | 0,13 | 0,042 |

| Ringkasan | Nilai |
|---|---:|
| Rata-rata error rate keseluruhan | **0,47%** |
| Error absolut maksimum | **0,081 pH** |
| Status kecocokan model | **KONSISTEN** |

Definisi: error absolut = `|pH terukur − pH referensi|`; error rate = error
absolut rata-rata / pH referensi × 100%; ambang lulus rata-rata error rate ≤ 2%
dan error absolut maksimum ≤ 0,1 pH. Nilai dihitung dari 10 bacaan kalibrasi
yang sama, sehingga mengukur kecocokan model dan kestabilan bacaan, bukan uji
akurasi independen terhadap sampel lain.

## 7. Verifikasi Pasca-Flash

Setelah konstanta baru di-flash (26/12/2026), probe diverifikasi ulang pada
buffer 9,18 baru yang sama:

| Parameter | Nilai |
|---|---:|
| pH referensi pH meter | 9,09 |
| Tegangan serial | 1268–1271 mV |
| pH terukur serial | 9,11–9,13 pH |
| Rata-rata pH (9 bacaan, 26 s) | 9,12 pH |
| Selisih terhadap pH meter | +0,02 s.d. +0,04 pH |
| Koneksi MQTT | tersambung (`[mqtt] tersambung`) |

## 8. Kesimpulan dan Catatan

1. Kalibrasi tiga titik berhasil diterapkan pada firmware; semua 10 bacaan per
   buffer stabil dan nilai pH sesudah flash sesuai pH meter dalam toleransi
   ±0,10 pH.
2. Kecocokan model **KONSISTEN** dengan rata-rata error rate 0,47% dan error
   absolut maksimum 0,081 pH.
3. Buffer 9,18 awal tidak stabil; penggantian buffer baru menurunkan std dari
   26,7 mV menjadi 3,5 mV. pH meter sempat membaca 9,29 pada percobaan sebelum
   buffer baru dan 9,09 pada buffer baru; sebaiknya pH meter dicek/kalibrasi
   ulang sebelum pengukuran berikutnya.
4. Sensor TDS belum dikalibrasi; data dan faktor koreksi TDS belum diisi pada
   sheet `TDS`.

## 9. Berkas Terkait

- `Data Uji/Data Uji Excel.xlsx`
  - sheet `Kalibrasi pH`: data mentah dan formula konversi/uji
  - sheet `Laporan Kalibrasi`: versi ringkas laporan ini di dalam Excel
- `firmware/esp32_feeder/config.h`: konstanta `PH_CAL_PH_A/B/C` dan
  `PH_CAL_MV_A/B/C`
- `firmware/esp32_feeder/hw.cpp`: fungsi `phFromMv`
- `tools/write_ph_cal_sheet.py`: generator sheet kalibrasi dan laporan
