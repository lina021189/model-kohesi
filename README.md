# Prototipe Model Penanda Kohesi (EN → ID) berbasis LLM

Prototipe dari delapan model penanda kohesi (Lina, 2026): Referensi, Konjungsi, Elipsis, Substitusi (kohesi gramatikal) serta Repetisi, Sinonim, Hiponim, Meronim (kohesi leksikal). Model bahasa yang dipakai adalah Claude (bawaan `claude-opus-5-5`).

## Isi folder

| Berkas | Fungsi |
|---|---|
| `prompt_model_kohesi.md` | Prompt sistem: prompt asli dari Prompt_New.docx ditambah alur keputusan dari keenam diagram model |
| `model_kohesi.py` | Inti prototipe: pemecah kalimat, pemanggilan API dengan keluaran JSON terstruktur, tabel, rekap |
| `terjemah_kohesi.py` | Skrip baris perintah untuk menjalankan model secara otomatis (teks, .txt, .docx, .csv, .xlsx) |
| `ekspor.py` | Menyimpan hasil ke .xlsx (dengan lembar Rekap), .csv, .md, .docx, .json |
| `app_web.py` + `web/index.html` | Aplikasi web demo, dibuka di browser |
| `streamlit_app.py` | Versi Streamlit untuk demo online dengan tautan publik (lihat `PANDUAN_DEPLOY_STREAMLIT.md`) |
| `contoh_korpus.csv` | Contoh masukan berkolom `sumber` dan `sasaran` |

## Cara alur kerja model

Untuk setiap kalimat sumber:
1. **Kalimat sasaran**: terjemahan awal. Bila Anda memberikan keluaran mesin penerjemah (kolom `sasaran`), itu yang dipakai. Bila tidak, Claude membuat terjemahan awal yang setia/harfiah tanpa model kohesi.
2. **Hasil suntingan**: delapan model diterapkan; hanya penanda kohesi yang tidak tepat yang diubah.
3. Setiap penanda dicatat: subkategori, penanda BSu → BSa, **jalur keputusan** (mis. "Padanan: Ya → Ambigu: Ya → 5B"), teknik, alasan, dan apakah diubah.

Tabel keluaran memuat enam kolom sesuai prompt (Kalimat Sumber | Kalimat Sasaran | Hasil Suntingan | Subkategori | Alasan | Teknik Penerjemahan), ditambah kolom Jenis Kohesi, Penanda BSu, Penanda BSa, Jalur Keputusan, dan Diubah. Satu kalimat dapat memiliki beberapa baris bila memuat beberapa penanda.

## Persiapan (sekali saja)

1. Pasang Python 3.10 atau lebih baru.
2. Buka terminal di folder ini, lalu:
   ```
   pip install -r requirements.txt
   ```
3. Buat kunci API di https://platform.claude.com (menu API Keys), lalu atur sebagai variabel lingkungan:
   - macOS/Linux: `export ANTHROPIC_API_KEY="sk-ant-..."`
   - Windows PowerShell: `$env:ANTHROPIC_API_KEY="sk-ant-..."`

   Kunci tidak pernah ditulis di dalam kode.

## Menjalankan skrip otomatis

```
python terjemah_kohesi.py --teks "It stood on the low cliff. It wasn't really a cottage."
python terjemah_kohesi.py --berkas bab1.txt --keluaran hasil_bab1.xlsx
python terjemah_kohesi.py --berkas contoh_korpus.csv --keluaran hasil_korpus.xlsx
```

Pilihan lain: `--model` (bawaan `claude-opus-5-5`), `--effort` (`low` sampai `max`, bawaan `high`), `--ukuran-batch` (kalimat per panggilan, bawaan 15), `--tanpa-fallback`. Kalimat dikirim per batch, dan tiga kalimat sebelumnya ikut dikirim sebagai konteks agar rantai kohesi antarbatch tetap terbaca.

## Menjalankan aplikasi web

```
python app_web.py
```
Lalu buka http://127.0.0.1:5000. Tempel teks Inggris (dan bila mau, terjemahan mesin per baris), klik **Analisis penanda kohesi**. Hasil tampil sebagai lembar suntingan per kalimat (perubahan ditandai), tabel, dan rekap per subkategori dan teknik; tabel dapat disalin atau diunduh sebagai CSV/Excel.

## Catatan metodologis

- Hiponim/Meronim: bila padanan langsung tidak ada atau tidak memenuhi seluruh kriteria, model memakai Generalisasi (BSa hanya punya istilah umum) atau Partikularisasi (BSa punya istilah khusus).
- Seluruh aturan model ada di `prompt_model_kohesi.md`. Mengubah berkas itu langsung mengubah perilaku skrip dan aplikasi web.
- Keluaran model bahasa dapat bervariasi antarjalan. Untuk keperluan disertasi, simpan berkas hasil (.json/.xlsx) setiap jalan dan catat model serta tanggalnya.
