import json
import math
import os

from assistant import (
    build_index,
    build_prompt,
    chunk_text,
    control_light,
    cosine,
    extract_text,
    handle_message,
    is_allowed,
    load_index,
    local_embed,
    search,
    tokenize,
)


class FakeTelegram:
    def __init__(self):
        self.messages = []
        self.photos = []

    def send_message(self, chat_id, text):
        self.messages.append((chat_id, text))

    def send_photo(self, chat_id, path, caption=""):
        self.photos.append((chat_id, path, caption))


def test_chunk_text_short_text():
    assert chunk_text("hello world") == ["hello world"]


def test_chunk_text_splits_long_text():
    text = "\n\n".join("Paragraf %d. %s" % (i, "kata " * 100) for i in range(10))
    chunks = chunk_text(text, size=200, overlap=50)
    assert len(chunks) > 1
    assert all(len(chunk) <= 200 for chunk in chunks)


def test_tokenize_filters_stopwords_and_short_tokens():
    tokens = tokenize("Yang dan ini adalah dokumen penting 42 a")
    assert "dokumen" in tokens
    assert "penting" in tokens
    assert "yang" not in tokens
    assert "dan" not in tokens
    assert "a" not in tokens


def test_local_embed_is_deterministic_and_normalized():
    first = local_embed("anggaran proyek alpha")
    second = local_embed("anggaran proyek alpha")
    assert first == second
    assert len(first) == 512
    norm = math.sqrt(sum(value * value for value in first))
    assert math.isclose(norm, 1.0, abs_tol=1e-2)


def test_cosine():
    assert math.isclose(cosine([1, 0], [1, 0]), 1.0)
    assert math.isclose(cosine([1, 0], [0, 1]), 0.0)
    assert cosine([0, 0], [1, 0]) == 0.0


def test_extract_text_reads_utf8_file(tmp_path):
    path = tmp_path / "catatan.txt"
    path.write_text("halo dunia", encoding="utf-8")
    assert extract_text(str(path)) == "halo dunia"


def test_build_index_and_search(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "proyek.md").write_text("Anggaran proyek alpha adalah 150 juta rupiah.", encoding="utf-8")
    (docs / "resep.txt").write_text("Resep nasi goreng dengan telur dan bawang.", encoding="utf-8")
    db_path = tmp_path / "index.json"

    index = build_index(str(docs), str(db_path))
    assert set(index["files"]) == {"proyek.md", "resep.txt"}
    assert index["n"] >= 2

    loaded = load_index(str(db_path))
    assert loaded["n"] == index["n"]

    hits = search(loaded, "berapa anggaran proyek alpha?")
    assert hits
    assert hits[0][1]["file"] == "proyek.md"


def test_load_index_missing_returns_none(tmp_path):
    assert load_index(str(tmp_path / "tidak-ada.json")) is None


def test_is_allowed():
    config = {"allowed_chat_ids": [123, "456"]}
    assert is_allowed(config, 123)
    assert is_allowed(config, "456")
    assert not is_allowed(config, 999)
    assert not is_allowed({}, 1)


def test_build_prompt_contains_question_and_context():
    hits = [(1.0, {"file": "a.md", "text": "isi dokumen"})]
    prompt = build_prompt({}, [], "apa isinya?", hits)
    assert "apa isinya?" in prompt
    assert "a.md" in prompt
    assert "isi dokumen" in prompt


def test_control_light_without_lights_does_not_use_network():
    reply = control_light({}, ["on"])
    assert "Belum ada lampu" in reply


def test_handle_message_rejects_unknown_chat():
    tg = FakeTelegram()
    handle_message(tg, {"chat": {"id": 99}, "text": "/help"}, {"allowed_chat_ids": [1]})
    assert "Chat ID kamu: 99" in tg.messages[0][1]


def test_handle_message_help_and_unknown_command():
    tg = FakeTelegram()
    config = {"allowed_chat_ids": [1]}

    handle_message(tg, {"chat": {"id": 1}, "text": "/help"}, config)
    assert "Asisten PC" in tg.messages[-1][1]

    handle_message(tg, {"chat": {"id": 1}, "text": "/tidakada"}, config)
    assert "tidak dikenal" in tg.messages[-1][1]


def test_handle_message_ignores_empty_text():
    tg = FakeTelegram()
    handle_message(tg, {"chat": {"id": 1}, "text": "   "}, {"allowed_chat_ids": [1]})
    assert tg.messages == []
