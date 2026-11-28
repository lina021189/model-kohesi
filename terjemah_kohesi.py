#!/usr/bin/env python3
"""
terjemah_kohesi.py: menjalankan 8 Model Penanda Kohesi secara otomatis via Claude API.

Contoh pemakaian:
  # teks langsung
  python terjemah_kohesi.py --teks "It stood on the low cliff. It wasn't really a cottage."

  # berkas .txt / .docx (dipecah per kalimat otomatis)
  python terjemah_kohesi.py --berkas novel_bab1.txt --keluaran hasil_bab1.xlsx

  # berkas .csv / .xlsx berisi kolom "sumber" dan (opsional) "sasaran"
  #   (kolom "sasaran" = terjemahan mesin yang ingin disunting)
  python terjemah_kohesi.py --berkas korpus.xlsx --keluaran hasil_korpus.xlsx

Kunci API: atur variabel lingkungan ANTHROPIC_API_KEY sebelum menjalankan.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import anthropic

from ekspor import ke_markdown, simpan
from model_kohesi import (EFFORT_BAWAAN, MODEL_BAWAAN, UKURAN_BATCH_BAWAAN, GalatModel,
                          analisis, pecah_kalimat, rekap)


def baca_masukan(berkas: Path) -> tuple[list[str], list[str] | None]:
    ext = berkas.suffix.lower()
    if ext == ".txt" or ext == ".md":
        return pecah_kalimat(berkas.read_text(encoding="utf-8")), None
    if ext == ".docx":
        from docx import Document
        teks = "\n\n".join(p.text for p in Document(str(berkas)).paragraphs if p.text.strip())
        return pecah_kalimat(teks), None
    if ext in (".csv", ".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_csv(berkas) if ext == ".csv" else pd.read_excel(berkas)
        kolom = {c.lower().strip(): c for c in df.columns}
        k_sumber = kolom.get("sumber") or kolom.get("kalimat sumber") or kolom.get("source")
        if not k_sumber:
            sys.exit(f"Berkas {berkas.name} harus memiliki kolom 'sumber'. Kolom yang ada: {list(df.columns)}")
        k_sasaran = kolom.get("sasaran") or kolom.get("kalimat sasaran") or kolom.get("target")
        df = df[df[k_sumber].notna() & (df[k_sumber].astype(str).str.strip() != "")]
        sumber = df[k_sumber].astype(str).str.strip().tolist()
        sasaran = df[k_sasaran].fillna("").astype(str).tolist() if k_sasaran else None
        return sumber, sasaran
    sys.exit(f"Format masukan tidak didukung: {ext} (pakai .txt, .docx, .csv, .xlsx)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Model Penanda Kohesi EN→ID berbasis LLM (Claude API)")
    sumber = ap.add_mutually_exclusive_group(required=True)
    sumber.add_argument("--teks", help="teks bahasa Inggris langsung")
    sumber.add_argument("--berkas", type=Path, help="berkas masukan: .txt, .docx, .csv, .xlsx")
    ap.add_argument("--terjemahan-awal", help="(opsional, dengan --teks) terjemahan mesin untuk disunting; "
                    "pisahkan per kalimat dengan baris baru")
    ap.add_argument("--keluaran", type=Path,
                    help="berkas hasil: .xlsx (bawaan), .csv, .md, .docx, atau .json")
    ap.add_argument("--model", default=MODEL_BAWAAN, help=f"model Claude (bawaan: {MODEL_BAWAAN})")
    ap.add_argument("--effort", default=EFFORT_BAWAAN, choices=["low", "medium", "high", "xhigh", "max"],
                    help=f"kedalaman penalaran (bawaan: {EFFORT_BAWAAN})")
    ap.add_argument("--ukuran-batch", type=int, default=UKURAN_BATCH_BAWAAN,
                    help=f"kalimat per panggilan API (bawaan: {UKURAN_BATCH_BAWAAN})")
    ap.add_argument("--tanpa-fallback", action="store_true",
                    help="matikan model cadangan otomatis bila model utama menolak")
    a = ap.parse_args()

    if a.teks:
        kalimat, awal = pecah_kalimat(a.teks), None
        if a.terjemahan_awal:
            awal = [b for b in a.terjemahan_awal.splitlines() if b.strip()]
    else:
        if not a.berkas.exists():
            sys.exit(f"Berkas tidak ditemukan: {a.berkas}")
        kalimat, awal = baca_masukan(a.berkas)
    if not kalimat:
        sys.exit("Tidak ada kalimat untuk dianalisis.")

    keluaran = a.keluaran or Path(f"hasil_kohesi_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    print(f"Menganalisis {len(kalimat)} kalimat dengan {a.model} (effort {a.effort})...", file=sys.stderr)

    try:
        hasil = analisis(
            kalimat, awal, model=a.model, effort=a.effort, ukuran_batch=a.ukuran_batch,
            fallback=not a.tanpa_fallback,
            saat_progres=lambda n, t: print(f"  {n}/{t} kalimat selesai", file=sys.stderr),
        )
    except anthropic.AuthenticationError:
        sys.exit("Kunci API tidak valid atau belum diatur. Atur variabel lingkungan ANTHROPIC_API_KEY.")
    except anthropic.RateLimitError:
        sys.exit("Batas laju API tercapai. Tunggu sebentar lalu jalankan lagi.")
    except anthropic.BadRequestError as e:
        sys.exit(f"Permintaan ditolak API: {e.message}")
    except anthropic.APIStatusError as e:
        sys.exit(f"Galat API ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        sys.exit("Tidak dapat terhubung ke API. Periksa koneksi internet.")
    except GalatModel as e:
        sys.exit(str(e))

    simpan(hasil, keluaran)
    print()
    print(ke_markdown(hasil))
    rk = rekap(hasil)
    print(f"\n{rk['jumlah_kalimat']} kalimat, {rk['jumlah_penanda']} penanda kohesi, "
          f"{rk['kalimat_disunting']} kalimat disunting.", file=sys.stderr)
    print(f"Hasil disimpan ke: {keluaran.resolve()}", file=sys.stderr)


if __name__ == "__main__":
    main()
