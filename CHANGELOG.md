# Changelog

All notable changes to PC Assistant are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project uses [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-06

### Added

- Telegram bot with free chat backed by a local Ollama model.
- Local RAG over PDF/MD/TXT documents, with `/indeks` and `/ingat`.
- PC commands: `/status`, `/screenshot`, `/perintah`, `/lampu`, `/lock`.
- Per-chat history with `/reset` and an allow-list by chat ID.
- Extractive fallback when Ollama is unavailable.
- Pytest suite for the pure functions (chunking, embeddings, search, config, handlers).
- GitHub Actions CI workflow.
- English and Indonesian READMEs, MIT license.

[1.0.0]: https://github.com/ReffkiAndreaPratama/pc-assistant/releases/tag/v1.0.0
