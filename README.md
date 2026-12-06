# PC Assistant

[![Platform](https://img.shields.io/badge/platform-Windows-0078D4)](#requirements)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#requirements)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

One Telegram bot for everything: **chat with a local model**, **ask questions about your own
documents (RAG)**, and **run PC commands** - all in a single conversation.

```
Phone (Telegram) ──► assistant.py ──► Ollama (local model)
                          │
                          ├──► documents (PDF/MD/TXT) in docs/
                          └──► PowerShell (status, screenshot, commands, lock)
```

## Commands

| Command | What it does |
| --- | --- |
| plain chat | Answered by the local model; relevant documents are used as context automatically |
| `/status` | CPU, RAM, IP, uptime of the PC |
| `/screenshot` | Screenshot of the PC |
| `/perintah <powershell>` | Run a command on the PC and send the output back |
| `/lampu on\|off [name]` | Control HTTP lights/relays |
| `/lock` | Lock the PC |
| `/indeks` | Re-index the documents folder |
| `/ingat <note>` | Save a note to `docs/catatan.md` |
| `/reset` | Forget the chat history |
| `/help` | List commands |

## Requirements

- Windows 10/11 (PC commands use PowerShell)
- Python 3.9+ (standard library only)
- [Ollama](https://ollama.com/) running locally with at least one model installed
- Optional: `pypdf` for PDF documents (`pip install pypdf`)

## Setup

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Copy `config.example.json` to `config.json` and fill in `token`.
3. Send any message to the bot - it replies with your **chat ID**; add it to `allowed_chat_ids`.
4. Make sure Ollama is running (`ollama serve`) with a model installed (`ollama list`).
5. (Optional) put documents in `docs/`, then run `/indeks` from Telegram.
6. Start the bot:

```powershell
python assistant.py
```

PDF support needs `pip install pypdf`. Without it, PDFs are skipped (TXT/MD still work).

## Model

- Default: the first model installed in Ollama.
- Pick a specific model: set `"model": "model-name"` in `config.json`.
- If Ollama is down, chat falls back to extractive mode (shows the most relevant document excerpts).

## Security

- Only chat IDs listed in `allowed_chat_ids` are served.
- `/perintah` runs arbitrary PowerShell on your PC - it is as dangerous as giving the bot a
  terminal. Keep the bot token and the chat ID list safe.
- `config.json` and the index are already `.gitignore`d.
- Local models can be wrong; double-check dangerous commands before running them.

## Tested

With a fake Telegram server + a real Ollama model (`qwen2.5-coder:1.5b`) + sample documents:

- Free chat is answered by the local model.
- `/perintah Write-Output 'hasil-42'` returns `hasil-42`.
- `/indeks`, then the question "berapa anggaran proyek alpha?" is answered
  **"150 juta rupiah"** from the documents.
- `/ingat`, `/lampu` (the light URL is really called), and rejection of unknown chats.

## Tests

Pure functions (chunking, embeddings, search, config, message handlers) are covered by pytest:

```powershell
pip install pytest
python -m pytest -q
```

CI runs the same checks on every push via GitHub Actions.
