#!/usr/bin/env python3
"""Tambah/ganti sheet "pH" pada Data Uji Excel tanpa menyentuh sheet lain.

Jalankan dari mana saja:
    python3 tools/write_ph_sheet.py [path-workbook]

Sel kuning = diisi manual saat pengujian, sel hijau = formula.
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "Data Uji" / "Data Uji Excel.xlsx"

DARK = "1F4E78"
SECTION = "DDEBF7"
INPUT = "FFF2CC"
FORMULA = "E2EFDA"
WHITE = "FFFFFF"

THIN = Side(style="thin", color="9E9E9E")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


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


def num(ws, row: int, col: int, value, fmt: str = "0.00"):
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = fill(INPUT)
    cell.border = BORDER
    cell.number_format = fmt
    cell.alignment = Alignment(horizontal="center", vertical="center")
    return cell


def build(ws) -> None:
    widths = {
        "A": 16,
        "B": 16,
        "C": 18,
        "D": 18,
        "E": 20,
        "F": 18,
        "G": 14,
        "H": 26,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws.merge_cells("A1:H1")
    title = ws["A1"]
    title.value = "LAPORAN PENGUJIAN SENSOR pH — DFRobot Gravity Analog pH V2"
    title.font = Font(bold=True, size=14, color=WHITE)
    title.fill = fill(DARK)
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    sub = ws["A2"]
    sub.value = (
        "ESP32-WROOM-32 • Pin ADC GPIO34 • Kalibrasi dua titik (pH 6,86 dan 4,00) • "
        "Tanpa pengukuran suhu"
    )
    sub.font = Font(italic=True, size=9)
    sub.alignment = Alignment(horizontal="center", vertical="center")

    # A. Identitas ---------------------------------------------------------
    section(ws, 4, "A. IDENTITAS PENGUJIAN")
    headers(
        ws,
        5,
        ["Tanggal", "Jam", "Device ID", "FW", "Modul", "Probe", "Pin ADC", "Kondisi"],
    )
    put(ws, 6, 1)
    put(ws, 6, 2, fmt="HH:MM")
    put(ws, 6, 3)
    put(ws, 6, 4, "1.0.0")
    put(ws, 6, 5, "DFRobot Gravity pH V2 (SEN0161-V2)")
    put(ws, 6, 6, "Probe BNC bawaan kit")
    put(ws, 6, 7, "GPIO34")
    put(ws, 6, 8)
    ws.row_dimensions[6].height = 30

    # B. Kalibrasi ---------------------------------------------------------
    section(ws, 8, "B. KALIBRASI DUA TITIK")
    headers(ws, 9, ["Buffer", "pH Referensi", "mV rata-rata (10 bacaan)", "Dipakai sebagai", "Catatan"])
    cal = [
        ("Buffer A", 6.86, "PH_CAL_MV_A", "Buffer pH 6,86"),
        ("Buffer B", 4.00, "PH_CAL_MV_B", "Buffer pH 4,00"),
        ("Verifikasi", 9.18, "—", "Opsional, cek rentang"),
    ]
    for offset, (name, ph_ref, used, note) in enumerate(cal):
        row = 10 + offset
        put(ws, row, 1, name)
        num(ws, row, 2, ph_ref)
        num(ws, row, 3, None, "0")
        put(ws, row, 4, used)
        put(ws, row, 5, note)

    ws.merge_cells("A13:B13")
    label = ws["A13"]
    label.value = "Ekuivalen slope (mV per 1 pH)"
    label.font = Font(bold=True)
    ws.cell(row=13, column=3, value='=IF(C11="","",(C11-C10)/(B11-B10))').number_format = "0.0"
    ws.cell(row=13, column=3).fill = fill(FORMULA)
    ws.cell(row=13, column=3).border = BORDER
    put(ws, 13, 4, "mV/pH", formula=True)

    ws.merge_cells("A14:H14")
    note = ws["A14"]
    note.value = (
        "Rumus firmware: pH = pH_A + (mV − mV_A) × (pH_B − pH_A) / (mV_B − mV_A). "
        "Isi kolom C dari median Serial ±10 baris, lalu salin ke config.h dan reflash."
    )
    note.font = Font(italic=True, size=9)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[14].height = 30

    # C. Akurasi -----------------------------------------------------------
    section(ws, 16, "C. UJI AKURASI")
    headers(
        ws,
        17,
        ["No", "pH Referensi", "mV rata-rata", "pH Terukur", "Error Absolut", "Error Rate (%)", "Status"],
    )
    refs = [4.00, 4.00, 4.00, 6.86, 6.86, 6.86, 9.18, 9.18, 9.18]
    for i, ref in enumerate(refs):
        row = 18 + i
        put(ws, row, 1, i + 1)
        num(ws, row, 2, ref)
        num(ws, row, 3, None, "0")
        num(ws, row, 4, None)
        ws.cell(row=row, column=5, value=f'=IF(D{row}="","",ABS(D{row}-B{row}))').fill = fill(FORMULA)
        ws.cell(row=row, column=5).number_format = "0.000"
        ws.cell(row=row, column=5).border = BORDER
        ws.cell(row=row, column=6,
                value=f'=IF(OR(D{row}="",B{row}=0),"",E{row}/B{row}*100)').fill = fill(FORMULA)
        ws.cell(row=row, column=6).number_format = "0.00"
        ws.cell(row=row, column=6).border = BORDER
        ws.cell(row=row, column=7,
                value=f'=IF(F{row}="","",IF(F{row}<=2,"OK","CEK"))').fill = fill(FORMULA)
        ws.cell(row=row, column=7).border = BORDER

    ws.merge_cells("A28:C28")
    ws["A28"].value = "Rata-rata error rate keseluruhan (%)"
    ws["A28"].font = Font(bold=True)
    ws["D28"] = '=IF(COUNT(F18:F23)=0,"",AVERAGE(F18:F23))'
    ws["D28"].number_format = "0.00"
    ws["D28"].fill = fill(FORMULA)
    ws["D28"].border = BORDER

    ws.merge_cells("A29:C29")
    ws["A29"].value = "Error absolut maksimum (pH)"
    ws["A29"].font = Font(bold=True)
    ws["D29"] = '=IF(COUNT(E18:E23)=0,"",MAX(E18:E23))'
    ws["D29"].number_format = "0.000"
    ws["D29"].fill = fill(FORMULA)
    ws["D29"].border = BORDER

    ws.merge_cells("A30:C30")
    ws["A30"].value = "Status keseluruhan"
    ws["A30"].font = Font(bold=True)
    ws["D30"] = '=IF(D28="","",IF(AND(D28<=2,D29<=0.1),"LULUS","TIDAK LULUS"))'
    ws["D30"].fill = fill(FORMULA)
    ws["D30"].border = BORDER
    ws["D30"].font = Font(bold=True)

    ws.merge_cells("A31:H31")
    ws["A31"].value = (
        "Ambang lulus yang dipakai: rata-rata error rate ≤ 2% dan error maksimum ≤ 0,1 pH, dihitung "
        "dari buffer dalam rentang kalibrasi (4,00 dan 6,86). Buffer 9,18 hanya titik verifikasi."
    )
    ws["A31"].font = Font(italic=True, size=9)
    ws["A31"].alignment = Alignment(wrap_text=True)

    # Ringkasan per buffer
    headers(ws, 33, ["Buffer", "Rata-rata pH Terukur", "Rata-rata Error Rate (%)", "Jumlah data"])
    for i, ref in enumerate((4.00, 6.86, 9.18)):
        row = 34 + i
        num(ws, row, 1, ref)
        ws.cell(row=row, column=2,
                value=f'=IFERROR(AVERAGEIF($B$18:$B$26,A{row},$D$18:$D$26),"")').fill = fill(FORMULA)
        ws.cell(row=row, column=2).number_format = "0.00"
        ws.cell(row=row, column=2).border = BORDER
        ws.cell(row=row, column=3,
                value=f'=IFERROR(AVERAGEIF($B$18:$B$26,A{row},$F$18:$F$26),"")').fill = fill(FORMULA)
        ws.cell(row=row, column=3).number_format = "0.00"
        ws.cell(row=row, column=3).border = BORDER
        ws.cell(row=row, column=4,
                value=f'=COUNTIF($B$18:$B$26,A{row})').fill = fill(FORMULA)
        ws.cell(row=row, column=4).border = BORDER

    # D. Stabilitas --------------------------------------------------------
    section(ws, 38, "D. STABILITAS PADA BUFFER pH 6,86 (10 BACAAN)")
    headers(ws, 39, ["No", "pH Terukur", "Deviasi dari rata-rata", "Keterangan"])
    for i in range(10):
        row = 40 + i
        put(ws, row, 1, i + 1)
        num(ws, row, 2, None)
        ws.cell(row=row, column=3,
                value=f'=IF(B{row}="","",B{row}-AVERAGE($B$40:$B$49))').fill = fill(FORMULA)
        ws.cell(row=row, column=3).number_format = "0.000"
        ws.cell(row=row, column=3).border = BORDER
        put(ws, row, 4)

    for offset, (label_text, formula, fmt) in enumerate(
        [
            ("Rata-rata", '=IF(COUNT(B40:B49)=0,"",AVERAGE(B40:B49))', "0.00"),
            ("Std Dev", '=IF(COUNT(B40:B49)<2,"",STDEV(B40:B49))', "0.000"),
            ("Range (maks − min)", '=IF(COUNT(B40:B49)=0,"",MAX(B40:B49)-MIN(B40:B49))', "0.000"),
        ]
    ):
        row = 51 + offset
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        ws.cell(row=row, column=1, value=label_text).font = Font(bold=True)
        ws.cell(row=row, column=3, value=formula).fill = fill(FORMULA)
        ws.cell(row=row, column=3).number_format = fmt
        ws.cell(row=row, column=3).border = BORDER

    # E. Respons -----------------------------------------------------------
    section(ws, 56, "E. WAKTU RESPONS (pH 7 → pH 4)")
    headers(ws, 57, ["Detik", "pH Terukur", "Mencapai ±0,1?"])
    for i in range(13):
        row = 58 + i
        put(ws, row, 1, i * 10)
        num(ws, row, 2, None)
        ws.cell(row=row, column=3,
                value=f'=IF(B{row}="","",IF(ABS(B{row}-4)<=0.1,"Ya","Belum"))').fill = fill(FORMULA)
        ws.cell(row=row, column=3).border = BORDER

    ws.merge_cells("A72:H72")
    foot = ws["A72"]
    foot.value = (
        "Sel kuning = input manual; sel hijau = formula otomatis. "
        "Tidak ada pengukuran/pemantauan suhu pada pengujian ini."
    )
    foot.font = Font(italic=True, size=9)
    foot.alignment = Alignment(wrap_text=True)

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
    if "pH" in wb.sheetnames:
        del wb["pH"]
    ws = wb.create_sheet("pH")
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
