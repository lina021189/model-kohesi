"""
streamlit_app.py: aplikasi web Model Penanda Kohesi (EN → ID) untuk Streamlit Community Cloud.

Lokal:   streamlit run streamlit_app.py
Online:  lihat PANDUAN_DEPLOY_STREAMLIT.md

Kunci API dibaca dari st.secrets["ANTHROPIC_API_KEY"] (atau variabel lingkungan
ANTHROPIC_API_KEY); tidak pernah ditulis di dalam kode.
Opsional: st.secrets["APP_PASSWORD"] untuk membatasi siapa yang boleh menjalankan analisis.
"""

from __future__ import annotations

import difflib
import html
import os
import re

import anthropic
import pandas as pd
import streamlit as st

from ekspor import ke_csv_bytes, ke_docx_bytes, ke_xlsx_bytes
from model_kohesi import (EFFORT_BAWAAN, JENIS_KOHESI, MODEL_BAWAAN, SUBKATEGORI, GalatModel,
                          analisis, ke_baris_tabel, pecah_kalimat, rekap)

MAKS_KALIMAT = 60

WARNA = {"Referensi": "#c2410c", "Konjungsi": "#b7791f", "Elipsis": "#be123c", "Substitusi": "#a21caf",
         "Repetisi": "#2e6f8e", "Sinonim": "#0f8a80", "Hiponim": "#4f46e5", "Meronim": "#15803d"}

CONTOH = {
    "Referensi": "It stood on the low cliff. It wasn't really a cottage.",
    "Gramatikal": ("The committee rejected the proposal because it was too expensive. However, they agreed "
                   "to review a smaller one next month. Maria wanted to join the review team, and so did her "
                   "colleague. The chair said she would decide on Friday."),
    "Leksikal": ("The garden was quiet in the morning. Roses, lilies and orchids grew along the wall, and every "
                 "flower seemed to wait for the sun. The old house stood behind it; its roof was broken and its "
                 "windows were dark. Still, the house was home. Home was where her mother had planted the first rose."),
}

st.set_page_config(page_title="Model Penanda Kohesi", page_icon="📝", layout="wide")
st.markdown("""<style>
.src{font-family:Georgia,serif;font-size:17px;margin:0 0 4px}
.tgt{font-family:Georgia,serif;font-size:17px;margin:2px 0 8px}
.lab{font-size:12px;color:#6b7680;font-weight:600}
ins{background:#d9f0e3;text-decoration:none;padding:0 2px;color:#111}
del{background:#fbe1df;color:#6b7680;padding:0 2px}
.mk{border-left:4px solid var(--k);padding:4px 0 4px 12px;margin:6px 0;font-size:14px}
.mk b{color:var(--k)} .path{color:#6b7680;font-size:13px}
</style>""", unsafe_allow_html=True)


def rahasia(nama: str) -> str | None:
    try:
        if nama in st.secrets:
            return str(st.secrets[nama])
    except Exception:  # tidak ada berkas secrets saat dijalankan lokal
        pass
    return os.environ.get(nama)


def diff_html(a: str, b: str) -> str:
    A, B = re.split(r"(\s+)", a), re.split(r"(\s+)", b)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=A, b=B, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(html.escape("".join(A[i1:i2])))
            continue
        lama, baru = "".join(A[i1:i2]).strip(), "".join(B[j1:j2]).strip()
        if lama:
            out.append(f"<del>{html.escape(lama)}</del> ")
        if baru:
            out.append(f"<ins>{html.escape(baru)}</ins> ")
    return "".join(out)


# ------------------------------------------------------------------ kepala halaman
st.title("Model Penanda Kohesi dalam Penerjemahan Berbasis AI")
st.caption("Inggris → Indonesia · delapan model penanda kohesi (Lina, 2026) · ditenagai Claude")

kunci = rahasia("ANTHROPIC_API_KEY")
sandi = rahasia("APP_PASSWORD")

with st.sidebar:
    st.subheader("Delapan model")
    st.markdown("**Kohesi gramatikal:** Referensi, Konjungsi, Elipsis, Substitusi  \n"
                "**Kohesi leksikal:** Repetisi, Sinonim, Hiponim, Meronim")
    st.divider()
    model = st.text_input("Model Claude", MODEL_BAWAAN)
    effort = st.select_slider("Kedalaman penalaran (effort)", ["low", "medium", "high", "xhigh", "max"],
                              value=EFFORT_BAWAAN)
    if sandi:
        masuk = st.text_input("Kata sandi demo", type="password")
    st.caption("Prototipe penelitian. Hasil model bahasa perlu diverifikasi peneliti.")

if not kunci:
    st.error("Kunci API belum diatur. Tambahkan ANTHROPIC_API_KEY di Settings → Secrets aplikasi "
             "(lihat PANDUAN_DEPLOY_STREAMLIT.md).")

# ------------------------------------------------------------------ masukan
if "teks" not in st.session_state:
    st.session_state.teks = CONTOH["Referensi"]

kiri, kanan = st.columns([3, 2])
with kanan:
    st.write("Contoh teks:")
    def pakai_contoh(isi: str) -> None:
        st.session_state.teks = isi
        st.session_state.awal = ""
    for nama, isi in CONTOH.items():
        st.button(nama, width="stretch", on_click=pakai_contoh, args=(isi,))
with kiri:
    teks = st.text_area("Teks sumber (bahasa Inggris)", key="teks", height=180)
    with st.expander("Terjemahan awal (opsional), satu kalimat per baris"):
        st.caption("Tempel keluaran mesin penerjemah untuk disunting. Bila kosong, model membuat terjemahan awalnya sendiri.")
        awal_teks = st.text_area("Terjemahan awal", key="awal", height=110, label_visibility="collapsed")
    jalan = st.button("Analisis penanda kohesi", type="primary", disabled=not kunci)

if jalan:
    kalimat = pecah_kalimat(teks)
    awal = [b.strip() for b in (awal_teks or "").splitlines() if b.strip()] or None
    if sandi and masuk != sandi:
        st.error("Kata sandi demo salah.")
    elif not kalimat:
        st.warning("Masukkan teks bahasa Inggris lebih dulu.")
    elif len(kalimat) > MAKS_KALIMAT:
        st.warning(f"Maksimal {MAKS_KALIMAT} kalimat per analisis di demo ini. "
                   "Gunakan terjemah_kohesi.py untuk korpus besar.")
    else:
        if awal and len(awal) != len(kalimat):
            st.info(f"{len(kalimat)} kalimat sumber, {len(awal)} baris terjemahan awal. Baris dicocokkan menurut urutan.")
        bar = st.progress(0.0, text=f"Menganalisis {len(kalimat)} kalimat dengan delapan model...")
        try:
            st.session_state.hasil = analisis(
                kalimat, awal, model=model, effort=effort, ukuran_batch=10,
                klien=anthropic.Anthropic(api_key=kunci, max_retries=4),
                saat_progres=lambda n, t: bar.progress(n / t, text=f"{n}/{t} kalimat selesai..."))
            bar.empty()
        except anthropic.AuthenticationError:
            st.error("Kunci API tidak valid.")
        except anthropic.RateLimitError:
            st.error("Batas laju API tercapai. Coba lagi sebentar lagi.")
        except anthropic.APIStatusError as e:
            st.error(f"Galat API ({e.status_code}): {e.message}")
        except anthropic.APIConnectionError:
            st.error("Tidak dapat terhubung ke API.")
        except GalatModel as e:
            st.error(str(e))

# ------------------------------------------------------------------ hasil
hasil = st.session_state.get("hasil")
if hasil:
    rk = rekap(hasil)
    a, b, c, d = st.columns(4)
    a.metric("Kalimat", rk["jumlah_kalimat"])
    b.metric("Penanda kohesi", rk["jumlah_penanda"])
    c.metric("Penanda disunting", rk["penanda_diubah"])
    d.metric("Kalimat berubah", rk["kalimat_disunting"])

    saring = st.multiselect("Saring menurut model", SUBKATEGORI, placeholder="Semua model")
    tab1, tab2, tab3 = st.tabs(["Lembar suntingan", "Tabel hasil", "Rekap"])

    with tab1:
        for e in hasil:
            ps = [p for p in e["penanda"] if not saring or p["subkategori"] in saring]
            if saring and not ps:
                continue
            sama = e["hasil_suntingan"].strip() == e["kalimat_sasaran"].strip()
            tgt = (html.escape(e["hasil_suntingan"]) + " <span class='lab'>(tidak diubah)</span>") if sama \
                else diff_html(e["kalimat_sasaran"], e["hasil_suntingan"])
            mk = "".join(
                f"<div class='mk' style='--k:{WARNA[p['subkategori']]}'><b>{html.escape(p['subkategori'])}</b> "
                f"&nbsp;{html.escape(p['penanda_bsu'])} → {html.escape(p['penanda_bsa'])} &nbsp;"
                f"<strong>{html.escape(p['teknik'])}</strong>{' · disunting' if p['diubah'] else ''}"
                f"<div class='path'>{html.escape(p['jalur_keputusan'])}</div>"
                f"<div>{html.escape(p['alasan'])}</div></div>" for p in ps
            ) or "<div class='lab'>Tidak ada penanda kohesi yang dianalisis.</div>"
            st.markdown(f"**{e['no']}.** <p class='src'>{html.escape(e['kalimat_sumber'])}</p>"
                        f"<span class='lab'>Kalimat sasaran → hasil suntingan</span>"
                        f"<p class='tgt'>{tgt}</p>{mk}", unsafe_allow_html=True)
            st.divider()

    with tab2:
        df = pd.DataFrame(ke_baris_tabel(hasil))
        if saring:
            df = df[df["Subkategori"].isin(saring)]
        st.dataframe(df, width="stretch", hide_index=True)
        u1, u2, u3 = st.columns(3)
        u1.download_button("Unduh Excel", ke_xlsx_bytes(hasil), "hasil_kohesi.xlsx", width="stretch")
        u2.download_button("Unduh CSV", ke_csv_bytes(hasil), "hasil_kohesi.csv", "text/csv", width="stretch")
        u3.download_button("Unduh Word", ke_docx_bytes(hasil), "hasil_kohesi.docx", width="stretch")

    with tab3:
        r1, r2 = st.columns(2)
        with r1:
            st.write("**Penanda per subkategori**")
            st.bar_chart(pd.DataFrame({"Subkategori": SUBKATEGORI,
                                       "Jumlah": [rk["per_subkategori"][s] for s in SUBKATEGORI],
                                       "Jenis": [JENIS_KOHESI[s] for s in SUBKATEGORI]}),
                         x="Subkategori", y="Jumlah", color="Jenis", horizontal=True)
        with r2:
            st.write("**Teknik penerjemahan**")
            if rk["per_teknik"]:
                st.bar_chart(pd.DataFrame({"Teknik": list(rk["per_teknik"]), "Jumlah": list(rk["per_teknik"].values())}),
                             x="Teknik", y="Jumlah", horizontal=True)
            else:
                st.caption("Belum ada data.")
