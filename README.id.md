# Asisten PC Lokal

[![Platform](https://img.shields.io/badge/platform-Windows-0078D4)](#kebutuhan)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#kebutuhan)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Satu bot Telegram untuk semuanya: **chat dengan model lokal**, **tanya jawab dokumen sendiri (RAG)**,
dan **perintah PC** - semuanya di satu percakapan.

```
Telegram HP ──► assistant.py ──► Ollama (model lokal)
                     │
                     ├──► dokumen (PDF/MD/TXT) di docs/
                     └──► PowerShell (status, screenshot, perintah, kunci)
```

## Perintah

| Perintah | Fungsi |
| --- | --- |
| chat biasa | Dijawab model lokal; otomatis memakai dokumen yang relevan sebagai konteks |
| `/status` | CPU, RAM, IP, uptime PC |
| `/screenshot` | Tangkapan layar PC |
| `/perintah <powershell>` | Jalankan perintah di PC dan kirim hasilnya |
| `/lampu on\|off [nama]` | Kontrol lampu/relay HTTP |
| `/lock` | Kunci PC |
| `/indeks` | Indeks ulang folder dokumen |
| `/ingat <catatan>` | Simpan catatan ke `docs/catatan.md` |
| `/reset` | Hapus riwayat chat |
| `/help` | Daftar perintah |

## Kebutuhan

- Windows 10/11 (perintah PC memakai PowerShell)
- Python 3.9+ (hanya standard library)
- [Ollama](https://ollama.com/) jalan di PC dengan minimal satu model terpasang
- Opsional: `pypdf` untuk dokumen PDF (`pip install pypdf`)

## Setup

1. Buat bot di [@BotFather](https://t.me/BotFather), salin token.
2. Salin `config.example.json` → `config.json`, isi `token`.
3. Kirim pesan apa pun ke bot - bot membalas **chat ID** kamu; masukkan ke `allowed_chat_ids`.
4. Pastikan Ollama jalan (`ollama serve`) dan ada model terpasang (`ollama list`).
5. (Opsional) salin dokumen ke `docs/` lalu `/indeks` dari Telegram.
6. Jalankan:

```powershell
python assistant.py
```

PDF butuh `pip install pypdf`. Tanpa itu, PDF dilewati (TXT/MD tetap jalan).

## Model

- Default: model pertama yang terpasang di Ollama.
- Pilih model tertentu: isi `"model": "nama-model"` di `config.json`.
- Jika Ollama mati, chat jatuh ke mode ekstraktif (menampilkan potongan dokumen relevan).

## Keamanan

- Hanya chat ID di `allowed_chat_ids` yang dilayani.
- `/perintah` menjalankan PowerShell apa pun di PC-mu - sama berbahayanya dengan
  memberi akses terminal ke bot. Jaga token bot dan daftar chat ID.
- `config.json` dan indeks sudah di-`.gitignore`.
- Model lokal bisa salah; periksa kembali perintah berbahaya sebelum dijalankan.

## Sudah diuji

Dengan server Telegram palsu + model Ollama asli (`qwen2.5-coder:1.5b`) + dokumen contoh:

- Chat bebas dijawab model lokal.
- `/perintah Write-Output 'hasil-42'` mengembalikan `hasil-42`.
- `/indeks` lalu pertanyaan "berapa anggaran proyek alpha?" dijawab
  **"150 juta rupiah"** dari dokumen.
- `/ingat`, `/lampu` (URL lampu benar-benar dipanggil), dan penolakan chat asing.

## Tes

Fungsi murni (chunking, embedding, pencarian, config, handler pesan) diuji dengan pytest:

```powershell
pip install pytest
python -m pytest -q
```

CI menjalankan pemeriksaan yang sama setiap push lewat GitHub Actions.
