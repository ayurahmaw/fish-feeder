#!/usr/bin/env python3
"""Tambah/ganti sheet "TDS" pada Data Uji Excel tanpa mengubah sheet lain.

Jalankan dari mana saja:
    python3 tools/write_tds_sheet.py [path-workbook]

Sel kuning = diisi manual saat pengujian, sel hijau = formula.
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "Data Uji" / "Data Uji Excel.xlsx"

DARK = "1F4E78"
SECTION = "DDEBF7"
INPUT = "FFF2CC"
FORMULA = "E2EFDA"
WHITE = "FFFFFF"

THIN = Side(style="thin", color="9E9E9E")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

CAL_A = 17  # baris titik kalibrasi A (air jernih)
CAL_B = 18  # baris titik kalibrasi B (sampel referensi)
CAL_VERIFY = 19  # baris titik verifikasi
CAL_FACTOR = 20  # baris faktor koreksi
ACC_FIRST = 24  # baris pertama uji akurasi (23 = header)
ACC_COUNT = 12
ACC_LAST = ACC_FIRST + ACC_COUNT - 1


def fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def section(ws, row: int, text: str, last_col: int = 8) -> None:
    start = ws.cell(row=row, column=1, value=text)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    for col in range(1, last_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = fill(SECTION)
        cell.border = BORDER
    start.font = Font(bold=True, size=11, color=DARK)
    start.alignment = Alignment(vertical="center")


def headers(ws, row: int, values: list[str], start_col: int = 1) -> None:
    for i, value in enumerate(values):
        cell = ws.cell(row=row, column=start_col + i, value=value)
        cell.font = Font(bold=True, color=WHITE, size=10)
        cell.fill = fill(DARK)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = 30


def put(ws, row: int, col: int, value=None, *, formula: bool = False, fmt: str | None = None):
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = fill(FORMULA if formula else INPUT)
    cell.border = BORDER
    cell.alignment = Alignment(vertical="center", wrap_text=True)
    if fmt:
        cell.number_format = fmt
    return cell


def num(ws, row: int, col: int, value, fmt: str = "0.0"):
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = fill(INPUT)
    cell.border = BORDER
    cell.number_format = fmt
    cell.alignment = Alignment(horizontal="center", vertical="center")
    return cell


def calc(ws, row: int, col: int, value, fmt: str = "0.00", bold: bool = False):
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = fill(FORMULA)
    cell.border = BORDER
    cell.number_format = fmt
    if bold:
        cell.font = Font(bold=True)
    return cell


def poly(mv_ref: str) -> str:
    """Rumus polinomial TDS 25 °C dengan mV/1000 dan faktor koreksi $C$20."""
    v = f"({mv_ref}/1000)"
    return f"(133.42*{v}^3-255.86*{v}^2+857.39*{v})*0.5*$C${CAL_FACTOR}"


def build(ws) -> None:
    widths = {"A": 18, "B": 18, "C": 20, "D": 20, "E": 18, "F": 16, "G": 14, "H": 28}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws.merge_cells("A1:H1")
    title = ws["A1"]
    title.value = "LAPORAN PENGUJIAN SENSOR TDS — Modul Analog 3,3–5,5 V (SEN0171)"
    title.font = Font(bold=True, size=14, color=WHITE)
    title.fill = fill(DARK)
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    sub = ws["A2"]
    sub.value = (
        "ESP32-WROOM-32 • Pin ADC GPIO35 • Tanpa pembagi (AOUT 0–2,3 V) • "
        "Konversi polinomial + faktor koreksi"
    )
    sub.font = Font(italic=True, size=9)
    sub.alignment = Alignment(horizontal="center", vertical="center")

    # A. Identitas ---------------------------------------------------------
    section(ws, 4, "A. IDENTITAS PENGUJIAN")
    headers(
        ws,
        5,
        ["Tanggal", "Jam", "Device ID", "FW", "Modul", "Pin ADC", "Pembagi", "Kondisi"],
    )
    put(ws, 6, 1)
    put(ws, 6, 2, fmt="HH:MM")
    put(ws, 6, 3)
    put(ws, 6, 4, "1.0.0")
    put(ws, 6, 5, "TDS analog (SEN0171)")
    put(ws, 6, 6, "GPIO35")
    put(ws, 6, 7, "Tidak ada")
    put(ws, 6, 8)
    ws.row_dimensions[6].height = 30

    # B. Rentang kelistrikan ----------------------------------------------
    section(ws, 8, "B. RENTANG KELUARAN & ADC (TANPA PEMBAGI: AOUT 0–2,3 V → GPIO35)")
    headers(ws, 9, ["Parameter", "Nilai", "Satuan", "Catatan"])
    put(ws, 10, 1, "Tegangan suplai (VCC)")
    put(ws, 10, 2, "3,3–5,5")
    put(ws, 10, 3, "V")
    put(ws, 10, 4, "SEN0171: 3,3–5,5 V")
    put(ws, 11, 1, "AOUT maksimum sensor")
    num(ws, 11, 2, 2.3, "0.0")
    put(ws, 11, 3, "V")
    put(ws, 11, 4, "Rentang 0–2,3 V → langsung ke GPIO35")
    put(ws, 12, 1, "Batas valid firmware (TDS_ADC_MAX_MV)")
    num(ws, 12, 2, 2500, "0")
    put(ws, 12, 3, "mV")
    put(ws, 12, 4, "TDS_ADC_MAX_MV; TDS_ADC_MIN_MV = 0")
    put(ws, 13, 1, "ADC ESP32 maksimum")
    num(ws, 13, 2, 3.3, "0.0")
    put(ws, 13, 3, "V")
    put(ws, 13, 4, "Tidak ada pembagi — pembagi 10 kΩ/20 kΩ lama dihapus")
    for row in (10, 11, 12, 13):
        ws.row_dimensions[row].height = 30

    # C. Kalibrasi faktor koreksi -----------------------------------------
    section(ws, 15, "C. KALIBRASI FAKTOR KOREKSI (KONVERSI POLINOMIAL 25 °C)")
    headers(
        ws,
        16,
        ["Titik", "ppm Referensi", "mV rata-rata (10 bacaan)", "TDS terukur (ppm)", "Faktor disarankan"],
    )
    cal = [
        ("Air jernih (A)", 0.0),
        ("Sampel referensi (B)", 500.0),
        ("Verifikasi", 250.0),
    ]
    for offset, (name, ppm_ref) in enumerate(cal):
        row = CAL_A + offset
        put(ws, row, 1, name)
        num(ws, row, 2, ppm_ref, "0.0")
        num(ws, row, 3, None, "0")
        calc(ws, row, 4, f'=IF(C{row}="","",{poly(f"C{row}")})', "0.0")
        if row == CAL_B:
            calc(ws, row, 5, f'=IF(OR(C{row}="",D{row}=0),"",B{row}/D{row}*$C${CAL_FACTOR})', "0.0000")
        else:
            calc(ws, row, 5, None, "0.0000")

    ws.merge_cells("A20:B20")
    ws["A20"].value = "Faktor koreksi dipakai (TDS_CAL_FACTOR)"
    ws["A20"].font = Font(bold=True)
    ws["A20"].alignment = Alignment(vertical="center", wrap_text=True)
    num(ws, CAL_FACTOR, 3, 1.0, "0.0000")

    ws.merge_cells("A21:H21")
    note = ws["A21"]
    note.value = (
        "Rumus firmware 25 °C: V = mV/1000; raw = 133,42·V³ − 255,86·V² + 857,39·V; "
        "TDS (ppm) = raw × 0,5 × TDS_CAL_FACTOR, clamp 0–1000 ppm. Tanpa kompensasi suhu. "
        "Isi kolom C dari median Serial ±10 baris, lalu salin faktor ke config.h + facts.tex."
    )
    note.font = Font(italic=True, size=9)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[21].height = 42

    # D. Akurasi -----------------------------------------------------------
    section(ws, 22, "D. UJI AKURASI")
    headers(
        ws,
        23,
        [
            "No",
            "ppm Referensi",
            "mV rata-rata",
            "TDS terukur (ppm)",
            "Error Absolut (ppm)",
            "Error Rate (%)",
            "Status",
        ],
    )
    refs = [0.0, 0.0, 0.0, 100.0, 100.0, 100.0, 250.0, 250.0, 250.0, 500.0, 500.0, 500.0]
    for i, ref in enumerate(refs):
        row = ACC_FIRST + i
        put(ws, row, 1, i + 1)
        num(ws, row, 2, ref, "0.0")
        num(ws, row, 3, None, "0")
        calc(ws, row, 4, f'=IF(C{row}="","",{poly(f"C{row}")})', "0.0")
        calc(ws, row, 5, f'=IF(D{row}="","",ABS(D{row}-B{row}))', "0.0")
        calc(ws, row, 6, f'=IF(OR(D{row}="",B{row}=0),"",E{row}/B{row}*100)', "0.00")
        calc(
            ws,
            row,
            7,
            f'=IF(D{row}="","",IF(B{row}=0,IF(E{row}<=100,"OK","CEK"),'
            f'IF(F{row}<=10,"OK","CEK")))',
            "General",
        )

    rows_summary = ACC_LAST + 2
    ws.merge_cells(start_row=rows_summary, start_column=1, end_row=rows_summary, end_column=3)
    ws.cell(row=rows_summary, column=1, value="Rata-rata error rate keseluruhan (%)").font = Font(bold=True)
    calc(
        ws,
        rows_summary,
        4,
        f'=IF(COUNT(F{ACC_FIRST}:F{ACC_LAST})=0,"",AVERAGE(F{ACC_FIRST}:F{ACC_LAST}))',
        "0.00",
    )

    ws.merge_cells(start_row=rows_summary + 1, start_column=1, end_row=rows_summary + 1, end_column=3)
    ws.cell(row=rows_summary + 1, column=1, value="Error absolut maksimum (ppm)").font = Font(bold=True)
    calc(
        ws,
        rows_summary + 1,
        4,
        f'=IF(COUNT(E{ACC_FIRST}:E{ACC_LAST})=0,"",MAX(E{ACC_FIRST}:E{ACC_LAST}))',
        "0.0",
    )

    ws.merge_cells(start_row=rows_summary + 2, start_column=1, end_row=rows_summary + 2, end_column=3)
    ws.cell(row=rows_summary + 2, column=1, value="Status keseluruhan").font = Font(bold=True)
    calc(
        ws,
        rows_summary + 2,
        4,
        f'=IF(D{rows_summary}="","",IF(AND(D{rows_summary}<=10,D{rows_summary + 1}<=100),'
        f'"LULUS","TIDAK LULUS"))',
        "General",
        bold=True,
    )

    ws.merge_cells(start_row=rows_summary + 3, start_column=1, end_row=rows_summary + 3, end_column=8)
    ws.cell(row=rows_summary + 3, column=1).value = (
        "Ambang lulus: rata-rata error rate ≤ 10% dan error absolut maksimum ≤ 100 ppm. "
        "Titik 0 ppm dinilai dari error absolut karena error rate tidak terdefinisi."
    )
    ws.cell(row=rows_summary + 3, column=1).font = Font(italic=True, size=9)
    ws.cell(row=rows_summary + 3, column=1).alignment = Alignment(wrap_text=True)
    ws.row_dimensions[rows_summary + 3].height = 30

    # Ringkasan per titik referensi
    summary_row = rows_summary + 5
    headers(ws, summary_row, ["ppm Referensi", "Rata-rata TDS Terukur", "Rata-rata Error Rate (%)", "Jumlah data"])
    for i, ref in enumerate((0.0, 100.0, 250.0, 500.0)):
        row = summary_row + 1 + i
        num(ws, row, 1, ref, "0.0")
        calc(
            ws,
            row,
            2,
            f'=IFERROR(AVERAGEIF($B${ACC_FIRST}:$B${ACC_LAST},A{row},$D${ACC_FIRST}:$D${ACC_LAST}),"")',
            "0.0",
        )
        calc(
            ws,
            row,
            3,
            f'=IFERROR(AVERAGEIF($B${ACC_FIRST}:$B${ACC_LAST},A{row},$F${ACC_FIRST}:$F${ACC_LAST}),"")',
            "0.00",
        )
        calc(ws, row, 4, f'=COUNTIF($B${ACC_FIRST}:$B${ACC_LAST},A{row})', "0")

    # E. Stabilitas --------------------------------------------------------
    stab_section = summary_row + 6
    section(ws, stab_section, "E. STABILITAS PADA SAMPEL TETAP (10 BACAAN)")
    headers(ws, stab_section + 1, ["No", "TDS Terukur (ppm)", "Deviasi dari rata-rata", "Keterangan"])
    stab_first = stab_section + 2
    stab_last = stab_first + 9
    for i in range(10):
        row = stab_first + i
        put(ws, row, 1, i + 1)
        num(ws, row, 2, None, "0.0")
        calc(
            ws,
            row,
            3,
            f'=IF(B{row}="","",B{row}-AVERAGE($B${stab_first}:$B${stab_last}))',
            "0.00",
        )
        put(ws, row, 4)

    for offset, (label_text, formula, fmt) in enumerate(
        [
            ("Rata-rata", f'=IF(COUNT(B{stab_first}:B{stab_last})=0,"",AVERAGE(B{stab_first}:B{stab_last}))', "0.0"),
            ("Std Dev", f'=IF(COUNT(B{stab_first}:B{stab_last})<2,"",STDEV(B{stab_first}:B{stab_last}))', "0.00"),
            (
                "Range (maks − min)",
                f'=IF(COUNT(B{stab_first}:B{stab_last})=0,"",MAX(B{stab_first}:B{stab_last})-MIN(B{stab_first}:B{stab_last}))',
                "0.00",
            ),
        ]
    ):
        row = stab_last + 2 + offset
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        ws.cell(row=row, column=1, value=label_text).font = Font(bold=True)
        calc(ws, row, 3, formula, fmt)

    # F. Respons -----------------------------------------------------------
    resp_section = stab_last + 6
    section(ws, resp_section, "F. WAKTU RESPONS (AIR JERNIH → SAMPEL 500 ppm)")
    headers(ws, resp_section + 1, ["Detik", "TDS Terukur (ppm)", "Mencapai ±50 ppm?"])
    resp_first = resp_section + 2
    for i in range(13):
        row = resp_first + i
        put(ws, row, 1, i * 10)
        num(ws, row, 2, None, "0.0")
        calc(ws, row, 3, f'=IF(B{row}="","",IF(ABS(B{row}-500)<=50,"Ya","Belum"))', "General")

    footer = resp_first + 14
    ws.merge_cells(start_row=footer, start_column=1, end_row=footer, end_column=8)
    foot = ws.cell(row=footer, column=1)
    foot.value = (
        "Sel kuning = input manual; sel hijau = formula otomatis. "
        "Faktor koreksi 1.0 berarti belum terkalibrasi; ukur sampel referensi B lalu "
        "salin TDS_CAL_FACTOR ke config.h + facts.tex."
    )
    foot.font = Font(italic=True, size=9)
    foot.alignment = Alignment(wrap_text=True)
    ws.row_dimensions[footer].height = 30

    ws.freeze_panes = "A3"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    if not path.is_file():
        print(f"Workbook tidak ditemukan: {path}", file=sys.stderr)
        return 1

    wb = load_workbook(path)
    before = list(wb.sheetnames)
    if "TDS" in wb.sheetnames:
        del wb["TDS"]
    ws = wb.create_sheet("TDS")
    build(ws)
    wb.save(path)

    check = load_workbook(path, read_only=True)
    after = list(check.sheetnames)
    print(f"Workbook : {path}")
    print(f"Sebelum  : {before}")
    print(f"Sesudah  : {after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
