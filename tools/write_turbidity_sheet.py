#!/usr/bin/env python3
"""Tambah/ganti sheet "Turbidity" pada Data Uji Excel tanpa menyentuh sheet lain.

Jalankan dari mana saja:
    python3 tools/write_turbidity_sheet.py [path-workbook]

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


def build(ws) -> None:
    widths = {"A": 18, "B": 18, "C": 20, "D": 20, "E": 18, "F": 16, "G": 14, "H": 28}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws.merge_cells("A1:H1")
    title = ws["A1"]
    title.value = "LAPORAN PENGUJIAN SENSOR TURBIDITY — Modul Analog 5 V (SEN0189)"
    title.font = Font(bold=True, size=14, color=WHITE)
    title.fill = fill(DARK)
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    sub = ws["A2"]
    sub.value = (
        "ESP32-WROOM-32 • Pin ADC GPIO35 • Pembagi 10 kΩ / 20 kΩ • "
        "Kalibrasi dua titik (air jernih + sampel referensi)"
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
    put(ws, 6, 5, "Turbidity analog 5 V (SEN0189-compatible)")
    put(ws, 6, 6, "GPIO35")
    put(ws, 6, 7, "10 kΩ / 20 kΩ")
    put(ws, 6, 8)
    ws.row_dimensions[6].height = 30

    # B. Wiring / pembagi --------------------------------------------------
    section(ws, 8, "B. PEMBAGI TEGANGAN (WAJIB: AOUT 0–4,5 V → PIN ≤ 3,3 V)")
    headers(ws, 9, ["Parameter", "Nilai", "Satuan", "Catatan"])
    put(ws, 10, 1, "R1 seri dari AOUT")
    num(ws, 10, 2, 10000, "0")
    put(ws, 10, 3, "Ω")
    put(ws, 10, 4, "TURB_DIVIDER_R1")
    put(ws, 11, 1, "R2 ke GND")
    num(ws, 11, 2, 20000, "0")
    put(ws, 11, 3, "Ω")
    put(ws, 11, 4, "TURB_DIVIDER_R2")
    put(ws, 12, 1, "Rasio pembagi (Vpin/Vs)")
    calc(ws, 12, 2, "=B11/(B10+B11)", "0.0000")
    put(ws, 12, 3, "–")
    put(ws, 12, 4, "Firmware mengalikan mV pin dengan 1/rasio (≈1,5)")
    put(ws, 13, 1, "Tegangan pin saat Vs = 4,5 V")
    calc(ws, 13, 2, "=4.5*B12", "0.00")
    put(ws, 13, 3, "V")
    put(ws, 13, 4, "Harus ≤ 3,3 V — jika lebih, periksa nilai resistor")
    ws.row_dimensions[13].height = 30

    # C. Kalibrasi ---------------------------------------------------------
    section(ws, 15, "C. KALIBRASI DUA TITIK (mV sisi sensor, sudah lepas pembagi)")
    headers(
        ws,
        16,
        ["Titik", "NTU Referensi", "mV rata-rata (10 bacaan)", "Dipakai sebagai", "Catatan"],
    )
    cal = [
        ("Air jernih (A)", 0.0, "TURB_CAL_MV_A", "Datasheet: 4,1 ± 0,3 V pada air jernih"),
        ("Sampel referensi (B)", 100.0, "TURB_CAL_MV_B", "Isi NTU sebenarnya dari larutan/sampel"),
        ("Verifikasi", 50.0, "—", "Opsional, cek titik tengah"),
    ]
    for offset, (name, ntu_ref, used, note) in enumerate(cal):
        row = CAL_A + offset
        put(ws, row, 1, name)
        num(ws, row, 2, ntu_ref, "0.0")
        num(ws, row, 3, None, "0")
        put(ws, row, 4, used)
        put(ws, row, 5, note)

    ws.merge_cells("A20:B20")
    ws["A20"].value = "Slope (NTU per mV)"
    ws["A20"].font = Font(bold=True)
    calc(ws, 20, 3, f"=IF(C18=C17,\"\",(B18-B17)/(C18-C17))", "0.0000")

    ws.merge_cells("A21:H21")
    note = ws["A21"]
    note.value = (
        "Rumus firmware: NTU = NTU_A + (mV − mV_A) × (NTU_B − NTU_A) / (mV_B − mV_A). "
        "Isi kolom C dari median Serial ±10 baris, lalu salin ke config.h + facts.tex."
    )
    note.font = Font(italic=True, size=9)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[21].height = 30

    # D. Akurasi -----------------------------------------------------------
    section(ws, 22, "D. UJI AKURASI")
    headers(
        ws,
        23,
        ["No", "NTU Referensi", "mV rata-rata", "NTU Terukur", "Error Absolut", "Error Rate (%)", "Status"],
    )
    refs = [0.0, 0.0, 0.0, 50.0, 50.0, 50.0, 100.0, 100.0, 100.0, 200.0, 200.0, 200.0]
    for i, ref in enumerate(refs):
        row = ACC_FIRST + i
        put(ws, row, 1, i + 1)
        num(ws, row, 2, ref, "0.0")
        num(ws, row, 3, None, "0")
        calc(
            ws,
            row,
            4,
            f'=IF(C{row}="","",$B${CAL_A}+(C{row}-$C${CAL_A})*'
            f'($B${CAL_B}-$B${CAL_A})/($C${CAL_B}-$C${CAL_A}))',
            "0.0",
        )
        calc(ws, row, 5, f'=IF(D{row}="","",ABS(D{row}-B{row}))', "0.0")
        calc(ws, row, 6, f'=IF(OR(D{row}="",B{row}=0),"",E{row}/B{row}*100)', "0.00")
        calc(
            ws,
            row,
            7,
            f'=IF(D{row}="","",IF(B{row}=0,IF(E{row}<=10,"OK","CEK"),'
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
    ws.cell(row=rows_summary + 1, column=1, value="Error absolut maksimum (NTU)").font = Font(bold=True)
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
        f'=IF(D{rows_summary}="","",IF(AND(D{rows_summary}<=10,D{rows_summary + 1}<=20),'
        f'"LULUS","TIDAK LULUS"))',
        "General",
        bold=True,
    )

    ws.merge_cells(start_row=rows_summary + 3, start_column=1, end_row=rows_summary + 3, end_column=8)
    ws.cell(row=rows_summary + 3, column=1).value = (
        "Ambang lulus: rata-rata error rate ≤ 10% dan error absolut maksimum ≤ 20 NTU. "
        "Titik 0 NTU dinilai dari error absolut karena error rate tidak terdefinisi."
    )
    ws.cell(row=rows_summary + 3, column=1).font = Font(italic=True, size=9)
    ws.cell(row=rows_summary + 3, column=1).alignment = Alignment(wrap_text=True)

    # Ringkasan per titik referensi
    summary_row = rows_summary + 5
    headers(ws, summary_row, ["NTU Referensi", "Rata-rata NTU Terukur", "Rata-rata Error Rate (%)", "Jumlah data"])
    for i, ref in enumerate((0.0, 50.0, 100.0, 200.0)):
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
    headers(ws, stab_section + 1, ["No", "NTU Terukur", "Deviasi dari rata-rata", "Keterangan"])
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
    section(ws, resp_section, "F. WAKTU RESPONS (AIR JERNIH → SAMPEL 100 NTU)")
    headers(ws, resp_section + 1, ["Detik", "NTU Terukur", "Mencapai ±10 NTU?"])
    resp_first = resp_section + 2
    for i in range(13):
        row = resp_first + i
        put(ws, row, 1, i * 10)
        num(ws, row, 2, None, "0.0")
        calc(ws, row, 3, f'=IF(B{row}="","",IF(ABS(B{row}-100)<=10,"Ya","Belum"))', "General")

    footer = resp_first + 14
    ws.merge_cells(start_row=footer, start_column=1, end_row=footer, end_column=8)
    foot = ws.cell(row=footer, column=1)
    foot.value = (
        "Sel kuning = input manual; sel hijau = formula otomatis. "
        "Nilai titik B wajib diukur; konstanta bawaan config.h hanya placeholder."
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
    if "Turbidity" in wb.sheetnames:
        del wb["Turbidity"]
    ws = wb.create_sheet("Turbidity")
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
