"""
model_kohesi.py
Inti prototipe LLM untuk 8 Model Penanda Kohesi (Model Lina, 2026)
dalam penerjemahan Inggris -> Indonesia berbasis AI.

Modul ini dipakai bersama oleh skrip baris perintah (terjemah_kohesi.py)
dan aplikasi web (app_web.py).

Kunci API dibaca dari variabel lingkungan ANTHROPIC_API_KEY (tidak pernah
ditulis di dalam kode).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable, Optional

import anthropic

MODEL_BAWAAN = "claude-opus-5-5"
EFFORT_BAWAAN = "high"
UKURAN_BATCH_BAWAAN = 15     # jumlah kalimat per panggilan API
KONTEKS_SEBELUMNYA = 3       # kalimat sebelumnya yang dikirim sebagai konteks

FOLDER = Path(__file__).resolve().parent
BERKAS_PROMPT = FOLDER / "prompt_model_kohesi.md"

SUBKATEGORI = [
    "Referensi", "Konjungsi", "Elipsis", "Substitusi",   # kohesi gramatikal
    "Repetisi", "Sinonim", "Hiponim", "Meronim",         # kohesi leksikal
]
JENIS_KOHESI = {s: ("Gramatikal" if i < 4 else "Leksikal") for i, s in enumerate(SUBKATEGORI)}

TEKNIK = [
    "Padanan lazim", "Partikularisasi", "Transposisi", "Modulasi",
    "Omisi + restrukturisasi", "Reduksi", "Kompresi linguistik",
    "Amplifikasi", "Generalisasi", "Lainnya",
]

KOLOM_TABEL = [
    "Kalimat Sumber", "Kalimat Sasaran", "Hasil Suntingan",
    "Subkategori", "Alasan", "Teknik Penerjemahan",
]
KOLOM_TAMBAHAN = ["No", "Jenis Kohesi", "Penanda BSu", "Penanda BSa", "Jalur Keputusan", "Diubah"]

# Skema JSON untuk structured outputs: menjamin keluaran model selalu
# dapat diproses menjadi tabel.
SKEMA = {
    "type": "object",
    "properties": {
        "kalimat": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "no": {"type": "integer"},
                    "kalimat_sumber": {"type": "string"},
                    "kalimat_sasaran": {"type": "string"},
                    "hasil_suntingan": {"type": "string"},
                    "penanda": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "subkategori": {"type": "string", "enum": SUBKATEGORI},
                                "penanda_bsu": {"type": "string"},
                                "penanda_bsa": {"type": "string"},
                                "jalur_keputusan": {"type": "string"},
                                "teknik": {"type": "string", "enum": TEKNIK},
                                "alasan": {"type": "string"},
                                "diubah": {"type": "boolean"},
                            },
                            "required": ["subkategori", "penanda_bsu", "penanda_bsa",
                                         "jalur_keputusan", "teknik", "alasan", "diubah"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["no", "kalimat_sumber", "kalimat_sasaran",
                             "hasil_suntingan", "penanda"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["kalimat"],
    "additionalProperties": False,
}


class GalatModel(RuntimeError):
    """Galat yang pesannya aman ditampilkan ke pengguna."""


def muat_prompt() -> str:
    return BERKAS_PROMPT.read_text(encoding="utf-8")


# ---------------------------------------------------------------- pemecah kalimat
_SINGKATAN = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e",
              "no", "fig", "inc", "ltd", "co", "mt", "u.s", "u.k", "a.m", "p.m"}
_POLA_AKHIR = re.compile(r'([.!?]+["\'”’)\]]*)\s+(?=["\'“‘(\[]?[A-Z0-9])')


def pecah_kalimat(teks: str) -> list[str]:
    """Memecah teks bahasa Inggris menjadi kalimat (sederhana, tanpa dependensi)."""
    hasil: list[str] = []
    for paragraf in re.split(r"\n\s*\n|\r\n\s*\r\n", teks.strip()):
        paragraf = " ".join(paragraf.split())
        if not paragraf:
            continue
        awal = 0
        for m in _POLA_AKHIR.finditer(paragraf):
            potongan = paragraf[awal:m.end(1)]
            kata_akhir = potongan.rstrip('.!?"\'”’)]').split()[-1:] or [""]
            if kata_akhir[0].lower().rstrip(".") in _SINGKATAN or re.fullmatch(r"[A-Z]", kata_akhir[0]):
                continue
            hasil.append(potongan.strip())
            awal = m.end()
        sisa = paragraf[awal:].strip()
        if sisa:
            hasil.append(sisa)
    return hasil


# ---------------------------------------------------------------- panggilan API
def _pesan_pengguna(sumber: list[str], awal: Optional[list[str]], mulai_no: int,
                    konteks: list[str]) -> str:
    baris = []
    if konteks:
        baris.append("KONTEKS SEBELUMNYA (jangan dianalisis, hanya untuk menjaga rantai kohesi):")
        baris += [f"- {k}" for k in konteks]
        baris.append("")
    baris.append("KERJAKAN. Bahasa Sumber (Inggris), satu kalimat per nomor:")
    for i, s in enumerate(sumber):
        baris.append(f"[{mulai_no + i}] {s}")
        if awal and i < len(awal) and awal[i].strip():
            baris.append(f"    Terjemahan awal yang diberikan pengguna: {awal[i].strip()}")
    baris.append("")
    if awal and any(a.strip() for a in awal):
        baris.append("Gunakan terjemahan awal yang diberikan sebagai kalimat sasaran apa adanya; "
                     "buat terjemahan awal sendiri hanya untuk kalimat yang tidak memilikinya.")
    baris.append(f"Kembalikan tepat {len(sumber)} entri, bernomor {mulai_no} sampai "
                 f"{mulai_no + len(sumber) - 1}.")
    return "\n".join(baris)


def buat_klien() -> anthropic.Anthropic:
    # Klien membaca ANTHROPIC_API_KEY (atau profil `ant auth login`) secara otomatis.
    return anthropic.Anthropic(max_retries=4)


def _panggil(klien: anthropic.Anthropic, prompt: str, pesan: str, model: str,
             effort: str, fallback: bool) -> dict:
    argumen = dict(
        model=model,
        max_tokens=64000,
        system=[{"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": pesan}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": SKEMA}},
    )
    if fallback:
        # Jika model utama menolak permintaan, server otomatis melanjutkan di model cadangan.
        argumen["betas"] = ["server-side-fallback-2026-07-01"]
        argumen["fallbacks"] = "default"
    with klien.beta.messages.stream(**argumen) as aliran:
        respons = aliran.get_final_message()

    if respons.stop_reason == "refusal":
        raise GalatModel("Model menolak memproses teks ini.")
    if respons.stop_reason == "max_tokens":
        raise GalatModel("Keluaran terpotong (batas token). Perkecil ukuran batch.")
    teks = next((b.text for b in respons.content if b.type == "text"), "")
    try:
        return json.loads(teks)
    except json.JSONDecodeError as e:
        raise GalatModel(f"Keluaran model bukan JSON yang valid: {e}") from e


def analisis(
    kalimat_sumber: list[str],
    terjemahan_awal: Optional[list[str]] = None,
    *,
    model: str = MODEL_BAWAAN,
    effort: str = EFFORT_BAWAAN,
    ukuran_batch: int = UKURAN_BATCH_BAWAAN,
    fallback: bool = True,
    klien: Optional[anthropic.Anthropic] = None,
    saat_progres: Optional[Callable[[int, int], None]] = None,
) -> list[dict]:
    """Menjalankan 8 model kohesi pada daftar kalimat sumber.

    terjemahan_awal (opsional): daftar terjemahan mesin yang sejajar dengan
    kalimat_sumber. Bila kosong, model membuat terjemahan awalnya sendiri.
    Mengembalikan daftar entri per kalimat (lihat SKEMA).
    """
    if not kalimat_sumber:
        return []
    klien = klien or buat_klien()
    prompt = muat_prompt()
    hasil: list[dict] = []
    total = len(kalimat_sumber)
    for mulai in range(0, total, ukuran_batch):
        bagian = kalimat_sumber[mulai:mulai + ukuran_batch]
        awal = terjemahan_awal[mulai:mulai + ukuran_batch] if terjemahan_awal else None
        konteks = kalimat_sumber[max(0, mulai - KONTEKS_SEBELUMNYA):mulai]
        pesan = _pesan_pengguna(bagian, awal, mulai + 1, konteks)
        data = _panggil(klien, prompt, pesan, model, effort, fallback)
        entri = sorted(data.get("kalimat", []), key=lambda e: e.get("no", 0))
        # Selalu gunakan kalimat sumber asli agar tabel sejajar dengan masukan.
        for i, s in enumerate(bagian):
            e = entri[i] if i < len(entri) else {
                "kalimat_sasaran": "", "hasil_suntingan": "", "penanda": []}
            e["no"] = mulai + i + 1
            e["kalimat_sumber"] = s
            hasil.append(e)
        if saat_progres:
            saat_progres(min(mulai + ukuran_batch, total), total)
    return hasil


# ---------------------------------------------------------------- tabel & rekap
def ke_baris_tabel(hasil: Iterable[dict], lengkap: bool = True) -> list[dict]:
    """Meratakan hasil menjadi baris tabel: satu baris per penanda kohesi.

    Kolom utama mengikuti format pada prompt: Kalimat Sumber | Kalimat Sasaran |
    Hasil Suntingan | Subkategori | Alasan | Teknik Penerjemahan.
    """
    baris = []
    for e in hasil:
        daftar = e.get("penanda") or [None]
        for p in daftar:
            r = {
                "No": e.get("no"),
                "Kalimat Sumber": e.get("kalimat_sumber", ""),
                "Kalimat Sasaran": e.get("kalimat_sasaran", ""),
                "Hasil Suntingan": e.get("hasil_suntingan", ""),
                "Subkategori": p["subkategori"] if p else "-",
                "Alasan": p["alasan"] if p else "Tidak ditemukan penanda kohesi yang perlu dianalisis.",
                "Teknik Penerjemahan": p["teknik"] if p else "-",
            }
            if lengkap:
                r.update({
                    "Jenis Kohesi": JENIS_KOHESI.get(p["subkategori"], "-") if p else "-",
                    "Penanda BSu": p["penanda_bsu"] if p else "",
                    "Penanda BSa": p["penanda_bsa"] if p else "",
                    "Jalur Keputusan": p["jalur_keputusan"] if p else "",
                    "Diubah": ("Ya" if p["diubah"] else "Tidak") if p else "",
                })
            baris.append(r)
    return baris


def rekap(hasil: Iterable[dict]) -> dict:
    hasil = list(hasil)
    semua = [p for e in hasil for p in e.get("penanda", [])]
    return {
        "jumlah_kalimat": len(hasil),
        "jumlah_penanda": len(semua),
        "kalimat_disunting": sum(1 for e in hasil
                                 if e.get("hasil_suntingan", "").strip() != e.get("kalimat_sasaran", "").strip()),
        "per_subkategori": {s: sum(1 for p in semua if p["subkategori"] == s) for s in SUBKATEGORI},
        "per_teknik": dict(Counter(p["teknik"] for p in semua).most_common()),
        "penanda_diubah": sum(1 for p in semua if p.get("diubah")),
    }
