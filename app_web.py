#!/usr/bin/env python3
"""
app_web.py: aplikasi web demo Model Penanda Kohesi (server lokal).

Jalankan:
  export ANTHROPIC_API_KEY="sk-ant-..."      (Windows PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-...")
  python app_web.py
lalu buka http://127.0.0.1:5000 di browser.
"""

from __future__ import annotations

import os
from pathlib import Path

import anthropic
from flask import Flask, Response, jsonify, request

from ekspor import ke_xlsx_bytes
from model_kohesi import MODEL_BAWAAN, EFFORT_BAWAAN, GalatModel, analisis

FOLDER = Path(__file__).resolve().parent
HALAMAN = (FOLDER / "web" / "index.html").read_text(encoding="utf-8").replace("__PROMPT_JSON__", "null")
MAKS_KALIMAT = 200

app = Flask(__name__)


@app.get("/")
def beranda() -> Response:
    return Response(HALAMAN, mimetype="text/html")


@app.post("/api/analisis")
def api_analisis():
    data = request.get_json(silent=True) or {}
    kalimat = [str(k).strip() for k in data.get("kalimat", []) if str(k).strip()]
    awal = [str(k) for k in data.get("terjemahan_awal", [])] or None
    if not kalimat:
        return jsonify(galat="Tidak ada kalimat untuk dianalisis."), 400
    if len(kalimat) > MAKS_KALIMAT:
        return jsonify(galat=f"Maksimal {MAKS_KALIMAT} kalimat per analisis di demo web. "
                             "Gunakan terjemah_kohesi.py untuk korpus besar."), 400
    try:
        hasil = analisis(kalimat, awal,
                         model=os.environ.get("MODEL_KOHESI", MODEL_BAWAAN),
                         effort=os.environ.get("EFFORT_KOHESI", EFFORT_BAWAAN))
    except anthropic.AuthenticationError:
        return jsonify(galat="Kunci API belum diatur atau tidak valid (ANTHROPIC_API_KEY)."), 401
    except anthropic.RateLimitError:
        return jsonify(galat="Batas laju API tercapai. Coba lagi sebentar lagi."), 429
    except anthropic.APIStatusError as e:
        return jsonify(galat=f"Galat API ({e.status_code}): {e.message}"), 502
    except anthropic.APIConnectionError:
        return jsonify(galat="Tidak dapat terhubung ke API. Periksa koneksi internet."), 502
    except GalatModel as e:
        return jsonify(galat=str(e)), 502
    return jsonify(hasil=hasil)


@app.post("/api/unduh/xlsx")
def unduh_xlsx():
    hasil = (request.get_json(silent=True) or {}).get("hasil", [])
    return Response(ke_xlsx_bytes(hasil),
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=hasil_kohesi.xlsx"})


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Peringatan: ANTHROPIC_API_KEY belum diatur. Analisis akan gagal sampai kunci diatur.")
    print("Buka http://127.0.0.1:5000 di browser.")
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
