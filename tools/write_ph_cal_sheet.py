#!/usr/bin/env python3
"""Tambah/ganti sheet "Kalibrasi pH" (tiga titik) tanpa menyentuh sheet lain.

Data mV mentah dibaca dari sheet "pH" kolom B:D baris 75:84 (10 bacaan
terakhir per buffer). Jalankan dari mana saja:

    python3 tools/write_ph_cal_sheet.py [path-workbook]

Sel kuning = input manual, sel hijau = formula.
"""

from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font

sys.path.insert(0, str(Path(__file__).resolve().parent))
from write_ph_sheet import (  # noqa: E402
    BORDER,
    DARK,
    FORMULA,
    INPUT,
    WHITE,
    fill,
    headers,
    num,
    put,
    section,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "Data Uji" / "Data Uji Excel.xlsx"
SHEET_NAME = "Kalibrasi pH"
REPORT_SHEET = "Laporan Kalibrasi"
RAW_SHEET = "pH"
RAW_ROWS = range(75, 85)  # 10 bacaan terakhir per buffer
LAST_COL = 8

FIRST_RAW_ROW = 20
LAST_RAW_ROW = 29
SUM_FIRST = 10
SUM_MID = 11
SUM_LAST = 12


def formula(ws, row: int, col: int, value: str, fmt: str = "0.000"):
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = fill(FORMULA)
    cell.border = BORDER
    cell.number_format = fmt
    cell.alignment = Alignment(horizontal="center", vertical="center")
    return cell


def note(ws, row: int, text: str, *, height: float | None = None) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=LAST_COL)
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(italic=True, size=9)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    if height:
        ws.row_dimensions[row].height = height


def read_cols(ws, cols, rows) -> list[list[int]] | None:
    data = [[ws.cell(row=r, column=c).value for r in rows] for c in cols]
    if all(isinstance(v, (int, float)) for values in data for v in values):
        return [[int(v) for v in values] for values in data]
    return None


DEFAULT_DATE = "26/12/2026"
DEFAULT_POINTS = [
    {
        "nominal": 4.01,
        "reference_ph": 4.00,
        "label": "Buffer 4,01 (asam)",
        "used": "PH_CAL_PH_B / PH_CAL_MV_B",
        "remark": "Titik asam; 16 bacaan capture, 10 terakhir dipakai; stabil (std 7,7 mV)",
    },
    {
        "nominal": 6.86,
        "reference_ph": 6.85,
        "label": "Buffer 6,86 (netral)",
        "used": "PH_CAL_PH_A / PH_CAL_MV_A",
        "remark": "Titik tengah; 16 bacaan capture, 10 terakhir dipakai; stabil (std 3,8 mV)",
    },
    {
        "nominal": 9.18,
        "reference_ph": 9.09,
        "label": "Buffer 9,18 (basa)",
        "used": "PH_CAL_PH_C / PH_CAL_MV_C",
        "remark": "Buffer 9,18 baru; 30 bacaan stabil (std 3,5 mV, range 12 mV), 10 terakhir dipakai",
    },
]


def raw_readings(wb) -> tuple[list[int], list[int], list[int]]:
    # Regenerating must not discard readings edited directly in the calibration
    # sheet; fall back to the historical capture in sheet "pH" on first build.
    if SHEET_NAME in wb.sheetnames:
        data = read_cols(wb[SHEET_NAME], (2, 3, 4), range(FIRST_RAW_ROW, LAST_RAW_ROW + 1))
        if data is not None:
            return tuple(data)
    if RAW_SHEET not in wb.sheetnames:
        raise SystemExit(f"Sheet {RAW_SHEET!r} tidak ditemukan untuk sumber mV")
    data = read_cols(wb[RAW_SHEET], (2, 3, 4), RAW_ROWS)  # pH 4,00 / 6,86 / 9,18
    if data is None:
        raise SystemExit(f"Data mV di {RAW_SHEET}!B75:D84 tidak lengkap")
    return tuple(data)


def load_data(wb, session_path: Path | None) -> dict:
    """Data kalibrasi: dari sesi JSON bila diberi, selain itu dari workbook."""
    if session_path is not None:
        raw = json.loads(session_path.read_text(encoding="utf-8"))
        points = raw["points"]
        if isinstance(points, dict):
            points = [points[k] for k in sorted(points, key=float)]
        for point, default in zip(points, DEFAULT_POINTS):
            for key, value in default.items():
                point.setdefault(key, value)
        raw["points"] = points
        return raw

    existing_refs = []
    if SHEET_NAME in wb.sheetnames:
        ws = wb[SHEET_NAME]
        existing_refs = [ws.cell(row=SUM_FIRST + i, column=2).value for i in range(3)]
    readings = raw_readings(wb)
    points = []
    for i, (default, values) in enumerate(zip(DEFAULT_POINTS, readings)):
        point = dict(default)
        ref = existing_refs[i] if i < len(existing_refs) else None
        if isinstance(ref, (int, float)):
            point["reference_ph"] = float(ref)
        point["readings"] = list(values)
        points.append(point)
    return {
        "date": DEFAULT_DATE,
        "points": points,
        "notes": [],
    }


def build(ws, data: dict) -> None:
    points = data["points"]
    date = data.get("date", DEFAULT_DATE)
    condition = data.get(
        "condition",
        "VCC 5 V; tanpa kapasitor; buffer nominal 4,01/6,86/9,18; pH referensi pH meter "
        "4,00/6,85/9,09 (buffer 9,18 baru)",
    )
    widths = {"A": 22, "B": 14, "C": 14, "D": 14, "E": 14, "F": 16, "G": 22, "H": 44}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws.merge_cells("A1:H1")
    title = ws["A1"]
    title.value = "KALIBRASI TIGA TITIK SENSOR pH — DFRobot Gravity Analog pH V2"
    title.font = Font(bold=True, size=14, color=WHITE)
    title.fill = fill(DARK)
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    sub = ws["A2"]
    sub.value = (
        "ESP32-WROOM-32 • Pin ADC GPIO34 • Buffer nominal pH 4,01 / 6,86 / 9,18 • "
        "pH referensi dari pH meter • Median 10 bacaan per buffer • Tanpa kompensasi suhu"
    )
    sub.font = Font(italic=True, size=9)
    sub.alignment = Alignment(horizontal="center", vertical="center")

    # A. Identitas ---------------------------------------------------------
    section(ws, 4, "A. IDENTITAS KALIBRASI")
    headers(
        ws,
        5,
        ["Tanggal", "Device ID", "FW", "Modul", "Probe", "Pin ADC", "Suhu", "Kondisi"],
    )
    put(ws, 6, 1, date)
    put(ws, 6, 2, "feeder-64008c")
    put(ws, 6, 3, "1.0.0")
    put(ws, 6, 4, "DFRobot Gravity pH V2 (SEN0161-V2)")
    put(ws, 6, 5, "Probe BNC bawaan kit")
    put(ws, 6, 6, "GPIO34")
    put(ws, 6, 7, "25 °C (asumsi)")
    put(ws, 6, 8, condition)
    ws.row_dimensions[6].height = 32

    # B. Hasil kalibrasi ---------------------------------------------------
    section(ws, 8, "B. HASIL KALIBRASI TIGA TITIK (MEDIAN 10 BACAAN PER BUFFER)")
    headers(
        ws,
        9,
        [
            "Buffer",
            "pH Referensi",
            "mV Rata-rata",
            "mV Median",
            "Std Dev mV",
            "Range mV",
            "Dipakai sebagai",
            "Catatan",
        ],
    )
    raw_cols = ("B", "C", "D")
    for offset, (point, raw_col) in enumerate(zip(points, raw_cols)):
        row = SUM_FIRST + offset
        rng = f"{raw_col}{FIRST_RAW_ROW}:{raw_col}{LAST_RAW_ROW}"
        put(ws, row, 1, point["label"])
        num(ws, row, 2, float(point["reference_ph"]))
        formula(ws, row, 3, f'=IF(COUNT({rng})=0,"",AVERAGE({rng}))', "0.00")
        formula(ws, row, 4, f'=IF(COUNT({rng})=0,"",MEDIAN({rng}))', "0.00")
        formula(ws, row, 5, f'=IF(COUNT({rng})<2,"",STDEV({rng}))', "0.00")
        formula(ws, row, 6, f'=IF(COUNT({rng})=0,"",MAX({rng})-MIN({rng}))', "0.00")
        put(ws, row, 7, point["used"])
        put(ws, row, 8, point["remark"])
        ws.row_dimensions[row].height = 28

    ws.merge_cells("A14:C14")
    ws["A14"].value = "Ekuivalen slope segmen asam (pH 4,01–6,86)"
    ws["A14"].font = Font(bold=True)
    formula(ws, 14, 4, '=IF(OR(D10="",D11="",B11=B10),"",(D11-D10)/(B11-B10))', "0.00")
    put(ws, 14, 7, "mV/pH")

    ws.merge_cells("A15:C15")
    ws["A15"].value = "Ekuivalen slope segmen basa (pH 6,86–9,18)"
    ws["A15"].font = Font(bold=True)
    formula(ws, 15, 4, '=IF(OR(D11="",D12="",B12=B11),"",(D12-D11)/(B12-B11))', "0.00")
    put(ws, 15, 7, "mV/pH")

    ws.merge_cells("A16:H16")
    mech = ws["A16"]
    mech.value = (
        "Mekanisme konversi (piecewise linear di titik tengah A = buffer 6,86): "
        "mV_B/A/C = median mV dari 10 bacaan; pH_A/B/C = pH referensi pH meter. "
        "Untuk mV ≥ mV_A → pH = pH_A + (mV − mV_A)·(pH_B − pH_A)/(mV_B − mV_A); "
        "untuk mV < mV_A → pH = pH_A + (mV − mV_A)·(pH_C − pH_A)/(mV_C − mV_A). "
        "Bacaan di luar ketiga buffer diekstrapolasi memakai segmen terdekat."
    )
    mech.font = Font(size=9)
    mech.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[16].height = 36

    # C. Data mentah + pH terkonversi -------------------------------------
    section(ws, 18, "C. DATA MENTAH 10 BACAAN PER BUFFER & pH TERKONVERSI")
    headers(
        ws,
        19,
        [
            "No",
            f"mV pH {points[0]['nominal']:.2f}".replace(".", ","),
            f"mV pH {points[1]['nominal']:.2f}".replace(".", ","),
            f"mV pH {points[2]['nominal']:.2f}".replace(".", ","),
            f"pH {points[0]['nominal']:.2f}".replace(".", ","),
            f"pH {points[1]['nominal']:.2f}".replace(".", ","),
            f"pH {points[2]['nominal']:.2f}".replace(".", ","),
            "Keterangan",
        ],
    )
    ws.merge_cells("H20:H29")
    ws["H20"].value = f"10 bacaan terakhir capture serial {date} (pH referensi dari pH meter)"
    ws["H20"].font = Font(italic=True, size=9)
    ws["H20"].alignment = Alignment(wrap_text=True, vertical="center")
    for i in range(10):
        row = FIRST_RAW_ROW + i
        put(ws, row, 1, i + 1)
        num(ws, row, 2, points[0]["readings"][i], "0")
        num(ws, row, 3, points[1]["readings"][i], "0")
        num(ws, row, 4, points[2]["readings"][i], "0")
        # pH = pH_A + (mV - mV_A) * (pH_segmen - pH_A) / (mV_segmen - mV_A)
        formula(
            ws, row, 5,
            f'=IF(B{row}="","",$B$11+IF(B{row}>=$D$11,'
            f'(B{row}-$D$11)*($B$10-$B$11)/($D$10-$D$11),'
            f'(B{row}-$D$11)*($B$12-$B$11)/($D$12-$D$11)))',
        )
        formula(
            ws, row, 6,
            f'=IF(C{row}="","",$B$11+IF(C{row}>=$D$11,'
            f'(C{row}-$D$11)*($B$10-$B$11)/($D$10-$D$11),'
            f'(C{row}-$D$11)*($B$12-$B$11)/($D$12-$D$11)))',
        )
        formula(
            ws, row, 7,
            f'=IF(D{row}="","",$B$11+IF(D{row}>=$D$11,'
            f'(D{row}-$D$11)*($B$10-$B$11)/($D$10-$D$11),'
            f'(D{row}-$D$11)*($B$12-$B$11)/($D$12-$D$11)))',
        )

    # D. Uji kecocokan model ----------------------------------------------
    section(ws, 31, "D. UJI KECOCOKAN MODEL (10 BACAAN KALIBRASI PER BUFFER)")
    headers(
        ws,
        32,
        [
            "Buffer",
            "pH Referensi",
            "Rata-rata pH",
            "Std Dev pH",
            "Range pH",
            "Error Abs Rata-rata (pH)",
            "Error Rate (%)",
            "Error Abs Maks (pH)",
        ],
    )
    checks = [
        (points[0]["label"], float(points[0]["reference_ph"]), "E"),
        (points[1]["label"], float(points[1]["reference_ph"]), "F"),
        (points[2]["label"], float(points[2]["reference_ph"]), "G"),
    ]
    for offset, (label, ref, ph_col) in enumerate(checks):
        row = 33 + offset
        rng = f"{ph_col}{FIRST_RAW_ROW}:{ph_col}{LAST_RAW_ROW}"
        put(ws, row, 1, label)
        num(ws, row, 2, ref)
        formula(ws, row, 3, f'=IF(COUNT({rng})=0,"",AVERAGE({rng}))', "0.000")
        formula(ws, row, 4, f'=IF(COUNT({rng})<2,"",STDEV({rng}))', "0.000")
        formula(ws, row, 5, f'=IF(COUNT({rng})=0,"",MAX({rng})-MIN({rng}))', "0.000")
        formula(
            ws, row, 6,
            f'=IF(COUNT({rng})=0,"",SUMPRODUCT(ABS({rng}-B{row}))/COUNT({rng}))',
            "0.000",
        )
        formula(ws, row, 7, f'=IF(OR(F{row}="",B{row}=0),"",F{row}/B{row}*100)', "0.00")
        formula(
            ws, row, 8,
            f'=IF(COUNT({rng})=0,"",MAX(ABS(MAX({rng})-B{row}),ABS(MIN({rng})-B{row})))',
            "0.000",
        )

    ws.merge_cells("A37:C37")
    ws["A37"].value = "Rata-rata error rate keseluruhan (%)"
    ws["A37"].font = Font(bold=True)
    formula(ws, 37, 4, '=IF(COUNT(G33:G35)=0,"",AVERAGE(G33:G35))', "0.00")

    ws.merge_cells("A38:C38")
    ws["A38"].value = "Error absolut maksimum (pH)"
    ws["A38"].font = Font(bold=True)
    formula(ws, 38, 4, '=IF(COUNT(H33:H35)=0,"",MAX(H33:H35))', "0.000")

    ws.merge_cells("A39:C39")
    ws["A39"].value = "Kecocokan model"
    ws["A39"].font = Font(bold=True)
    formula(
        ws, 39, 4,
        '=IF(D37="","",IF(AND(D37<=2,D38<=0.1),"KONSISTEN","CEK"))',
        "General",
    ).font = Font(bold=True)

    note(
        ws,
        40,
        "Error rata-rata = rata-rata |pH terukur − pH referensi|; error rate = error rata-rata / "
        "pH referensi × 100%. Ambang: rata-rata error rate ≤ 2% dan error absolut maksimum ≤ 0,1 pH. "
        "Nilai dihitung dari 10 bacaan kalibrasi yang sama, sehingga mengukur kecocokan model "
        "dan kestabilan bacaan — bukan uji akurasi independen.",
        height=42,
    )

    # E. Langkah kalibrasi -------------------------------------------------
    section(ws, 42, "E. LANGKAH KALIBRASI TIGA TITIK")
    steps = [
        "1. Siapkan buffer pH 4,01; 6,86; 9,18 dalam tiga wadah bersih pada suhu ruang (±25 °C); "
        "siapkan aquades suling dan tisu bebas serat. Firmware tidak memakai kompensasi suhu.",
        "2. Pastikan probe terpasang di BNC, VCC 5 V, dan GND bersama ESP32. Flash firmware, buka "
        "Serial Monitor 115200, pastikan baris '[ph] ADC siap di GPIO34' muncul dan '[ph] <mV> mV -> "
        "<pH> pH' tercetak tiap 3 detik.",
        "3. Bilas probe dengan aquades suling lalu keringkan dengan tisu (jangan digosok). Celupkan "
        "bulb dan sambungan referensi ke buffer pH 6,86, tunggu 60–90 detik sampai bacaan stabil.",
        "4. Catat 10 baris '[ph]' berturut-turut pada buffer 6,86; ambil median mV-nya sebagai "
        "PH_CAL_MV_A. Ulangi langkah 3–4 untuk buffer pH 4,01 (PH_CAL_MV_B) lalu pH 9,18 "
        "(PH_CAL_MV_C). Bilas dan keringkan probe di antara buffer; jangan mengembalikan buffer bekas "
        "ke botol.",
        "5. Salin ketiga median mV ke firmware/esp32_feeder/config.h: PH_CAL_PH_A 6.86 / PH_CAL_MV_A, "
        "PH_CAL_PH_B 4.01 / PH_CAL_MV_B, PH_CAL_PH_C 9.18 / PH_CAL_MV_C. Compile dan flash ulang.",
        "6. Verifikasi: celup ulang ke tiap buffer dan pastikan '[ph]' sesuai label dalam ±0,10 pH. "
        "Catat 10 bacaan per buffer di bagian C; perbarui bagian B–D.",
        "7. Jika di luar ±0,10 pH: cek kesegaran buffer, kebersihan probe, gelembung udara, dan "
        "kondisi probe, lalu ulangi. Simpan probe basah dalam larutan KCl, jangan dibiarkan kering.",
    ]
    for offset, text in enumerate(steps):
        row = 43 + offset
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=LAST_COL)
        cell = ws.cell(row=row, column=1, value=text)
        cell.font = Font(size=9)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[row].height = 30

    notes = data.get("notes") or [
        "Sel kuning = input manual; sel hijau = formula. Capture 26/12/2026 (buffer 9,18 baru): "
        "ketiga buffer stabil; pH referensi dari pH meter 4,00/6,85/9,09. Hasil: rata-rata error "
        "rate 0,47%, error absolut maksimum 0,081 pH → KONSISTEN.",
        "Sheet ini terpisah dari sheet pH (riwayat kalibrasi dua titik 07/12/2026); nilai bagian B "
        "adalah kalibrasi tiga titik yang dipakai firmware saat ini (config.h, flash 26/12/2026).",
    ]
    for offset, text in enumerate(notes[:2]):
        note(ws, 51 + offset, text, height=30 if offset == 0 else 20)

    ws.freeze_panes = "A3"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def _summary(points: list[dict]) -> dict:
    med = [st.median(p["readings"]) for p in points]
    refs = [float(p["reference_ph"]) for p in points]

    def to_ph(mv: float) -> float:
        if mv >= med[1]:
            return refs[1] + (mv - med[1]) * (refs[0] - refs[1]) / (med[0] - med[1])
        return refs[1] + (mv - med[1]) * (refs[2] - refs[1]) / (med[2] - med[1])

    rows = []
    for i, point in enumerate(points):
        values = point["readings"]
        phs = [to_ph(mv) for mv in values]
        errs = [abs(ph - refs[i]) for ph in phs]
        rows.append(
            {
                "mean_mv": st.mean(values),
                "median_mv": med[i],
                "std_mv": st.stdev(values),
                "range_mv": max(values) - min(values),
                "mean_ph": st.mean(phs),
                "std_ph": st.stdev(phs),
                "range_ph": max(phs) - min(phs),
                "mae": st.mean(errs),
                "max_err": max(errs),
                "rate": st.mean(e / refs[i] * 100 for e in errs),
                "phs": phs,
            }
        )
    return {
        "rows": rows,
        "overall_rate": st.mean(row["rate"] for row in rows),
        "overall_max": max(row["max_err"] for row in rows),
        "slope_acid": (med[1] - med[0]) / (refs[1] - refs[0]),
        "slope_base": (med[2] - med[1]) / (refs[2] - refs[1]),
    }


def cell_value(ws, row: int, col: int, value, fmt: str | None = None, *, derived=False, bold=False):
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = fill(FORMULA if derived else INPUT)
    cell.border = BORDER
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if fmt:
        cell.number_format = fmt
    if bold:
        cell.font = Font(bold=True)
    return cell


def text_row(ws, row: int, text: str, *, height: float | None = None, bold=False):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=LAST_COL)
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(bold=bold, size=9)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    if height:
        ws.row_dimensions[row].height = height


def build_report(ws, data: dict) -> None:
    points = data["points"]
    date = data.get("date", DEFAULT_DATE)
    summary = _summary(points)
    rows = summary["rows"]
    status = "KONSISTEN" if summary["overall_rate"] <= 2 and summary["overall_max"] <= 0.1 else "CEK"

    widths = {"A": 25, "B": 16, "C": 15, "D": 15, "E": 15, "F": 17, "G": 17, "H": 34}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws.merge_cells("A1:H1")
    title = ws["A1"]
    title.value = "LAPORAN HASIL KALIBRASI DAN DATA UJI — SENSOR pH"
    title.font = Font(bold=True, size=14, color=WHITE)
    title.fill = fill(DARK)
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    sub = ws["A2"]
    sub.value = (
        "ESP32-WROOM-32 • DFRobot Gravity Analog pH V2 (SEN0161-V2) • GPIO34 • "
        "Kalibrasi tiga titik (buffer 4,01 / 6,86 / 9,18) • Tanpa kompensasi suhu"
    )
    sub.font = Font(italic=True, size=9)
    sub.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 22

    section(ws, 4, "A. IDENTITAS PENGUJIAN")
    headers(ws, 5, ["Tanggal", "Device ID", "FW", "Modul", "Probe", "Pin ADC", "Suhu", "Kondisi"])
    vals = [
        date, "feeder-64008c", "1.0.0", "DFRobot Gravity pH V2 (SEN0161-V2)",
        "Probe BNC bawaan kit", "GPIO34", "25 °C (asumsi)",
        "VCC 5 V; tanpa kapasitor; buffer nominal 4,01/6,86/9,18; pH referensi pH meter "
        "4,00/6,85/9,09 (buffer 9,18 baru)",
    ]
    for col, value in enumerate(vals, start=1):
        cell_value(ws, 6, col, value)
    ws.row_dimensions[6].height = 34

    section(ws, 8, "B. METODE KALIBRASI DAN PENGUJIAN")
    methods = [
        "1. Kalibrasi tiga titik piecewise-linear: buffer nominal 6,86 (pH referensi 6,85) menjadi "
        "batas segmen; segmen asam memakai buffer 4,01 dan segmen basa memakai buffer 9,18 baru.",
        "2. Setiap titik: probe dibilas aquades, dikeringkan, direndam pada buffer; 10 bacaan serial "
        "terakhir ([ph] <mV> mV -> <pH> pH; sampling 3 s, median 5 sampel) diambil median mV-nya.",
        "3. pH referensi diambil dari pH meter pada buffer yang sama: 4,00 (nominal 4,01); 6,85 "
        "(nominal 6,86); 9,09 (nominal 9,18, buffer baru).",
        "4. Tidak ada kompensasi suhu; pengukuran pada suhu ruang ±25 °C. Bacaan di luar ketiga "
        "buffer diekstrapolasi memakai segmen terdekat; ADC valid 100–3200 mV.",
    ]
    for offset, text in enumerate(methods):
        text_row(ws, 9 + offset, text, height=24)

    section(ws, 14, "C. HASIL KALIBRASI TIGA TITIK")
    headers(
        ws, 15,
        ["Buffer", "pH Referensi (meter)", "mV Rata-rata", "mV Median", "Std Dev mV",
         "Range mV", "Konstanta Firmware", "Catatan"],
    )
    for offset, (point, row_data) in enumerate(zip(points, rows)):
        row = 16 + offset
        cell_value(ws, row, 1, point["label"])
        cell_value(ws, row, 2, float(point["reference_ph"]), "0.00")
        cell_value(ws, row, 3, row_data["mean_mv"], "0.00", derived=True)
        cell_value(ws, row, 4, row_data["median_mv"], "0.00", derived=True)
        cell_value(ws, row, 5, row_data["std_mv"], "0.00", derived=True)
        cell_value(ws, row, 6, row_data["range_mv"], "0.00", derived=True)
        cell_value(ws, row, 7, point["used"], derived=True)
        cell_value(ws, row, 8, point["remark"])
        ws.row_dimensions[row].height = 28

    for offset, (label, key) in enumerate(
        [("Slope segmen asam (pH 4,00–6,85)", "slope_acid"),
         ("Slope segmen basa (pH 6,85–9,09)", "slope_base")]
    ):
        row = 19 + offset
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        cell_value(ws, row, 4, summary[key], "0.00", derived=True)
        ws.merge_cells(start_row=row, start_column=5, end_row=row, end_column=8)
        ws.cell(row=row, column=5, value="mV/pH")

    text_row(
        ws, 22,
        "Rumus konversi (piecewise-linear pada titik tengah A = buffer nominal 6,86):",
        height=18, bold=True,
    )
    text_row(
        ws, 23,
        "mV ≥ 1698: pH = 6,85 + (mV − 1698) × (4,00 − 6,85) / (2087 − 1698)",
        height=18,
    )
    text_row(
        ws, 24,
        "mV < 1698:  pH = 6,85 + (mV − 1698) × (9,09 − 6,85) / (1275 − 1698)",
        height=18,
    )
    text_row(
        ws, 25,
        "Nilai konstanta aktual di firmware (config.h, flash 26/12/2026): "
        "PH_CAL_PH_A 6.85 / PH_CAL_MV_A 1698.0; PH_CAL_PH_B 4.00 / PH_CAL_MV_B 2087.0; "
        "PH_CAL_PH_C 9.09 / PH_CAL_MV_C 1275.0.",
        height=24,
    )

    section(ws, 27, "D. DATA MENTAH 10 BACAAN PER BUFFER")
    headers(
        ws, 28,
        ["No", "mV pH 4,01", "mV pH 6,86", "mV pH 9,18",
         "pH 4,01", "pH 6,86", "pH 9,18", "Keterangan"],
    )
    ws.merge_cells("H29:H38")
    ws["H29"].value = f"10 bacaan terakhir capture serial {date} (pH referensi dari pH meter)"
    ws["H29"].font = Font(italic=True, size=9)
    ws["H29"].alignment = Alignment(wrap_text=True, vertical="center")
    for i in range(10):
        row = 29 + i
        cell_value(ws, row, 1, i + 1)
        for col, point in zip((2, 3, 4), points):
            cell_value(ws, row, col, point["readings"][i], "0")
        for col, row_data in zip((5, 6, 7), rows):
            cell_value(ws, row, col, round(row_data["phs"][i], 3), "0.000", derived=True)

    section(ws, 40, "E. UJI KECOCOKAN MODEL (10 BACAAN KALIBRASI PER BUFFER)")
    headers(
        ws, 41,
        ["Buffer", "pH Referensi", "Rata-rata pH", "Std Dev pH", "Range pH",
         "Error Abs Rata-rata (pH)", "Error Rate (%)", "Error Abs Maks (pH)"],
    )
    for offset, (point, row_data) in enumerate(zip(points, rows)):
        row = 42 + offset
        cell_value(ws, row, 1, point["label"])
        cell_value(ws, row, 2, float(point["reference_ph"]), "0.00")
        cell_value(ws, row, 3, row_data["mean_ph"], "0.000", derived=True)
        cell_value(ws, row, 4, row_data["std_ph"], "0.000", derived=True)
        cell_value(ws, row, 5, row_data["range_ph"], "0.000", derived=True)
        cell_value(ws, row, 6, row_data["mae"], "0.000", derived=True)
        cell_value(ws, row, 7, row_data["rate"], "0.00", derived=True)
        cell_value(ws, row, 8, row_data["max_err"], "0.000", derived=True)
    for row, label, value, fmt in [
        (45, "Rata-rata error rate keseluruhan (%)", summary["overall_rate"], "0.00"),
        (46, "Error absolut maksimum (pH)", summary["overall_max"], "0.000"),
        (47, "Status kecocokan model", status, None),
    ]:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        cell_value(ws, row, 4, value, fmt, derived=True, bold=True)
    text_row(
        ws, 48,
        "Error rata-rata = rata-rata |pH terukur − pH referensi|; error rate = error rata-rata / "
        "pH referensi × 100%. Ambang: rata-rata error rate ≤ 2% dan error absolut maksimum ≤ 0,1 pH. "
        "Nilai dihitung dari 10 bacaan kalibrasi yang sama sehingga mengukur kecocokan model dan "
        "kestabilan bacaan, bukan uji akurasi independen.",
        height=32,
    )

    section(ws, 50, "F. VERIFIKASI SETELAH FLASH (BUFFER 9,18 BARU)")
    headers(
        ws, 51,
        ["Buffer", "pH Referensi (meter)", "mV min", "mV maks", "pH min", "pH maks",
         "Rata-rata pH", "Keterangan"],
    )
    verify = [
        "Buffer 9,18 baru (pasca-flash)", 9.09, 1268, 1271, 9.11, 9.13, 9.12,
        "9 bacaan berturut-turut (26 s); selisih +0,02 s.d. +0,04 pH; MQTT tersambung",
    ]
    for col, value in enumerate(verify, start=1):
        fmt = "0.00" if col in (2, 5, 6, 7) else None
        cell_value(ws, 52, col, value, fmt)
    ws.row_dimensions[52].height = 30
    text_row(ws, 53, "Serial pasca-flash: [ph] 1268–1271 mV -> 9,11–9,13 pH; [mqtt] tersambung. "
                     "Verifikasi terhadap pH meter pada buffer yang sama (9,09).", height=20)

    section(ws, 55, "G. KESIMPULAN DAN TINDAK LANJUT")
    conclusions = [
        f"1. Kalibrasi tiga titik selesai; seluruh 10 bacaan per buffer stabil. Median mV: "
        f"4,01→{rows[0]['median_mv']:.0f} mV; 6,86→{rows[1]['median_mv']:.0f} mV; "
        f"9,18→{rows[2]['median_mv']:.0f} mV.",
        f"2. Kecocokan model {status}: rata-rata error rate {summary['overall_rate']:.2f}% dan "
        f"error absolut maksimum {summary['overall_max']:.3f} pH (ambang ≤2% dan ≤0,1 pH).",
        "3. Verifikasi pasca-flash pada buffer 9,18 baru: 9,11–9,13 pH vs pH meter 9,09 "
        "(selisih +0,02 s.d. +0,04 pH; dalam toleransi ±0,10 pH).",
        "4. Catatan: buffer 9,18 awal tidak stabil (std 26,7 mV) dan pH meter sempat membaca 9,29; "
        "buffer baru stabil (std 3,5 mV) dengan pH meter 9,09. Cek/kalibrasi ulang pH meter sebelum "
        "pengujian berikutnya.",
        "5. TDS belum dikalibrasi; data dan faktor koreksi TDS belum diisi pada sheet TDS.",
        "Sumber data: sheet Kalibrasi pH (data mentah & formula) dan config.h; capture serial 26/12/2026.",
        "Dokumen Markdown: docs/laporan-hasil-kalibrasi-dan-data-uji.md",
    ]
    for offset, text in enumerate(conclusions):
        text_row(ws, 56 + offset, text, height=24)

    ws.freeze_panes = "A3"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    session = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if not path.is_file():
        print(f"Workbook tidak ditemukan: {path}", file=sys.stderr)
        return 1

    wb = load_workbook(path)
    before = list(wb.sheetnames)
    data = load_data(wb, session)
    for name in (REPORT_SHEET, SHEET_NAME):
        if name in wb.sheetnames:
            del wb[name]
    index = wb.sheetnames.index(RAW_SHEET) + 1 if RAW_SHEET in wb.sheetnames else None
    ws = wb.create_sheet(SHEET_NAME, index)
    build(ws, data)
    report_index = wb.sheetnames.index(SHEET_NAME) + 1
    report = wb.create_sheet(REPORT_SHEET, report_index)
    build_report(report, data)
    wb.save(path)

    check = load_workbook(path, read_only=True)
    summary = _summary(data["points"])
    print(f"Workbook : {path}")
    print(f"Sebelum  : {before}")
    print(f"Sesudah  : {list(check.sheetnames)}")
    print(
        f"Status   : {'KONSISTEN' if summary['overall_rate'] <= 2 and summary['overall_max'] <= 0.1 else 'CEK'}"
        f" (rate {summary['overall_rate']:.2f}%, max {summary['overall_max']:.3f} pH)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
