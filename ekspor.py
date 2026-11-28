"""ekspor.py: menyimpan hasil analisis kohesi ke XLSX, CSV, Markdown, DOCX, atau JSON."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from model_kohesi import KOLOM_TABEL, SUBKATEGORI, ke_baris_tabel, rekap

URUTAN_KOLOM = ["No", "Kalimat Sumber", "Kalimat Sasaran", "Hasil Suntingan", "Subkategori",
                "Alasan", "Teknik Penerjemahan", "Jenis Kohesi", "Penanda BSu", "Penanda BSa",
                "Jalur Keputusan", "Diubah"]


def ke_markdown(hasil: list[dict]) -> str:
    """Tabel Markdown dengan enam kolom persis seperti format pada prompt."""
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    baris = ["| " + " | ".join(KOLOM_TABEL) + " |", "|" + "---|" * len(KOLOM_TABEL)]
    for r in ke_baris_tabel(hasil, lengkap=False):
        baris.append("| " + " | ".join(esc(r[k]) for k in KOLOM_TABEL) + " |")
    return "\n".join(baris)


def ke_csv_bytes(hasil: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=URUTAN_KOLOM)
    w.writeheader()
    w.writerows(ke_baris_tabel(hasil))
    return ("\ufeff" + buf.getvalue()).encode("utf-8")  # BOM agar Excel membaca UTF-8


def ke_xlsx_bytes(hasil: list[dict]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Tabel Model Kohesi"
    ws.append(URUTAN_KOLOM)
    for r in ke_baris_tabel(hasil):
        ws.append([r[k] for k in URUTAN_KOLOM])
    lebar = [5, 45, 45, 45, 14, 55, 22, 12, 18, 18, 40, 8]
    for i, w in enumerate(lebar):
        ws.column_dimensions[chr(65 + i)].width = w
    for sel in ws[1]:
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = PatternFill("solid", fgColor="2E6F8E")
    for baris in ws.iter_rows(min_row=2):
        for sel in baris:
            sel.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"

    rk = rekap(hasil)
    ws2 = wb.create_sheet("Rekap")
    ws2.append(["Jumlah kalimat", rk["jumlah_kalimat"]])
    ws2.append(["Kalimat yang disunting", rk["kalimat_disunting"]])
    ws2.append(["Jumlah penanda kohesi", rk["jumlah_penanda"]])
    ws2.append(["Penanda yang diubah", rk["penanda_diubah"]])
    ws2.append([])
    ws2.append(["Subkategori", "Jumlah"])
    for s in SUBKATEGORI:
        ws2.append([s, rk["per_subkategori"][s]])
    ws2.append([])
    ws2.append(["Teknik penerjemahan", "Jumlah"])
    for t, n in rk["per_teknik"].items():
        ws2.append([t, n])
    ws2.column_dimensions["A"].width = 28
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ke_docx_bytes(hasil: list[dict]) -> bytes:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Pt

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    doc.add_heading("Hasil Analisis Model Penanda Kohesi (EN → ID)", level=1)
    baris = ke_baris_tabel(hasil, lengkap=False)
    t = doc.add_table(rows=1, cols=len(KOLOM_TABEL))
    t.style = "Table Grid"
    for i, k in enumerate(KOLOM_TABEL):
        t.rows[0].cells[i].text = k
        t.rows[0].cells[i].paragraphs[0].runs[0].bold = True
    for r in baris:
        sel = t.add_row().cells
        for i, k in enumerate(KOLOM_TABEL):
            sel[i].text = str(r[k])
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def simpan(hasil: list[dict], jalur: Path) -> Path:
    ext = jalur.suffix.lower()
    if ext == ".xlsx":
        jalur.write_bytes(ke_xlsx_bytes(hasil))
    elif ext == ".csv":
        jalur.write_bytes(ke_csv_bytes(hasil))
    elif ext == ".md":
        jalur.write_text(ke_markdown(hasil), encoding="utf-8")
    elif ext == ".docx":
        jalur.write_bytes(ke_docx_bytes(hasil))
    elif ext == ".json":
        jalur.write_text(json.dumps({"hasil": hasil, "rekap": rekap(hasil)},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        raise ValueError(f"Format keluaran tidak dikenal: {ext} (pakai .xlsx, .csv, .md, .docx, .json)")
    return jalur
