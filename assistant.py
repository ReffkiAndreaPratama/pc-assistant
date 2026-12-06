#!/usr/bin/env python3
"""
Asisten PC lokal - satu bot Telegram untuk semuanya:
  - chat bebas dengan model lokal (Ollama)
  - tanya jawab dokumen sendiri (RAG: PDF/MD/TXT)
  - perintah PC (status, screenshot, kunci, PowerShell, lampu)

Tanpa dependensi eksternal (Python 3 standard library).
PDF butuh pypdf (opsional): pip install pypdf

Konfigurasi: config.json (lihat config.example.json)
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
import zlib
from collections import Counter
from datetime import datetime

API_BASE = os.environ.get('TELEGRAM_API_BASE', 'https://api.telegram.org')
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OLLAMA = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434')

STOPWORDS = {
    'yang', 'dan', 'di', 'ke', 'dari', 'untuk', 'dengan', 'pada', 'adalah', 'itu', 'ini',
    'atau', 'juga', 'akan', 'tidak', 'bisa', 'dalam', 'oleh', 'sebagai', 'karena', 'agar',
    'kalau', 'jika', 'sudah', 'belum', 'ada', 'saat', 'setelah', 'sebelum', 'lebih',
    'the', 'a', 'an', 'of', 'to', 'in', 'on', 'for', 'and', 'or', 'is', 'are', 'was',
    'with', 'as', 'by', 'at', 'from', 'that', 'this', 'it', 'be', 'not', 'can',
}


# ================================================================== telegram
class Telegram:
    def __init__(self, token):
        self.token = token
        self.base = API_BASE.rstrip('/')

    def _request(self, method, params=None, files=None, timeout=75):
        url = '%s/bot%s/%s' % (self.base, self.token, method)
        params = params or {}
        if files:
            boundary = '----deck' + uuid.uuid4().hex
            chunks = []
            for key, value in params.items():
                chunks.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                               % (boundary, key, value)).encode('utf-8'))
            for key, (filename, data, ctype) in files.items():
                chunks.append(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
                               'Content-Type: %s\r\n\r\n' % (boundary, key, filename, ctype)).encode('utf-8'))
                chunks.append(data)
                chunks.append(b'\r\n')
            chunks.append(('--%s--\r\n' % boundary).encode('utf-8'))
            body = b''.join(chunks)
            req = urllib.request.Request(url, data=body, headers={'Content-Type': 'multipart/form-data; boundary=%s' % boundary})
        else:
            body = urllib.parse.urlencode(params).encode('utf-8')
            req = urllib.request.Request(url, data=body)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))

    def get_updates(self, offset, timeout=30):
        result = self._request('getUpdates', {
            'offset': offset, 'timeout': timeout, 'allowed_updates': json.dumps(['message']),
        }, timeout=timeout + 15)
        return result.get('result', [])

    def send_message(self, chat_id, text):
        return self._request('sendMessage', {'chat_id': chat_id, 'text': text[:4000]})

    def send_photo(self, chat_id, path, caption=''):
        with open(path, 'rb') as fh:
            data = fh.read()
        return self._request('sendPhoto', {'chat_id': chat_id, 'caption': caption},
                             files={'photo': (os.path.basename(path), data, 'image/png')})


# ================================================================== windows
def run_ps(script, timeout=30):
    proc = subprocess.run(
        ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', script],
        capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or 'PowerShell gagal').strip()[:400])
    return proc.stdout.strip()


def take_screenshot(path):
    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
        "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size); "
        "$bmp.Save('%s', [System.Drawing.Imaging.ImageFormat]::Png); "
        "$g.Dispose(); $bmp.Dispose(); Write-Output 'ok'"
    ) % path.replace("'", "''")
    run_ps(script)
    return os.path.isfile(path) and os.path.getsize(path) > 0


def is_locked():
    return run_ps("if (Get-Process LogonUI -ErrorAction SilentlyContinue) { 'locked' } else { 'unlocked' }").strip() == 'locked'


def pc_status():
    script = r"""
$cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
$os = Get-CimInstance Win32_OperatingSystem
$total = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$free = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
$used = [math]::Round($total - $free, 1)
$pct = if ($total -gt 0) { [math]::Round($used / $total * 100) } else { 0 }
$up = (Get-Date) - $os.LastBootUpTime
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -ne '127.0.0.1' -and $_.PrefixOrigin -ne 'WellKnown' } | Select-Object -First 1 -ExpandProperty IPAddress)
"CPU : $cpu%"
"RAM : $used / $total GB ($pct%)"
"Uptime : $([math]::Round($up.TotalHours, 1)) jam"
"IP  : $ip"
"User: $env:USERNAME"
"""
    return run_ps(script)


# ================================================================== RAG lokal
TEXT_EXTS = {'.md', '.txt', '.markdown', '.rst', '.log', '.json', '.csv'}
PDF_EXTS = {'.pdf'}
EMBED_DIMS = 512


def extract_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXTS:
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError:
            try:
                from PyPDF2 import PdfReader  # type: ignore
            except ImportError:
                return ''
        reader = PdfReader(path)
        return '\n'.join((page.extract_text() or '') for page in reader.pages)
    with open(path, 'rb') as fh:
        raw = fh.read()
    for enc in ('utf-8-sig', 'utf-8', 'cp1252', 'latin-1'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def chunk_text(text, size=900, overlap=150):
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind('\n', start + size // 2, end), text.rfind('. ', start + size // 2, end))
            if cut > start:
                end = cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def tokenize(text):
    tokens = re.findall(r'[0-9a-zA-ZÀ-ÿ]+', text.lower())
    return [t for t in tokens if len(t) >= 2 and t not in STOPWORDS]


def _stable_hash(text):
    return zlib.crc32(text.encode('utf-8')) & 0xffffffff


def local_embed(text, dims=EMBED_DIMS):
    vec = [0.0] * dims
    for token in re.findall(r'[0-9a-zA-ZÀ-ÿ]+', text.lower()):
        padded = '_' + token + '_'
        grams = [token]
        for n in (3, 4, 5):
            for i in range(len(padded) - n + 1):
                grams.append(padded[i:i + n])
        for gram in grams:
            h = _stable_hash(gram)
            vec[h % dims] += 1.0 if (h >> 16) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec))
    return [round(v / norm, 4) for v in vec] if norm else vec


def build_index(folder, db_path):
    chunks = []
    files = []
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        for name in sorted(names):
            if os.path.splitext(name)[1].lower() not in TEXT_EXTS | PDF_EXTS:
                continue
            path = os.path.join(base, name)
            try:
                text = extract_text(path)
            except Exception:  # noqa: BLE001
                continue
            pieces = chunk_text(text)
            files.append(os.path.relpath(path, folder))
            for piece in pieces:
                tokens = tokenize(piece)
                if not tokens:
                    continue
                chunks.append({'file': os.path.relpath(path, folder), 'text': piece,
                               'tf': dict(Counter(tokens)), 'emb': local_embed(piece)})
    df = Counter()
    for ch in chunks:
        for term in ch['tf']:
            df[term] += 1
    index = {'created': datetime.now().isoformat(timespec='seconds'), 'files': files,
             'n': len(chunks), 'df': dict(df), 'chunks': chunks}
    with open(db_path, 'w', encoding='utf-8') as fh:
        json.dump(index, fh, ensure_ascii=False)
    return index


def load_index(db_path):
    if not os.path.isfile(db_path):
        return None
    with open(db_path, 'r', encoding='utf-8-sig') as fh:
        return json.load(fh)


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def search(index, question, top=4):
    n = index['n'] or 1

    def idf(term):
        return math.log((1 + n) / (1 + index['df'].get(term, 0))) + 1

    terms = Counter(tokenize(question))
    q_emb = local_embed(question)
    scored = []
    for ch in index['chunks']:
        tf_score = sum(q * idf(t) * ch['tf'].get(t, 0) * idf(t) for t, q in terms.items())
        cos = cosine(q_emb, ch['emb']) if ch.get('emb') else 0.0
        scored.append((0.7 * cos + 0.3 * tf_score, ch))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pair for pair in scored[:top] if pair[0] > 0]


# ================================================================== ollama
def ollama_models(base):
    try:
        with urllib.request.urlopen(base.rstrip('/') + '/api/tags', timeout=3) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        return [m.get('name', '') for m in data.get('models', []) if m.get('name')]
    except Exception:  # noqa: BLE001
        return []


def ollama_generate(base, model, prompt, timeout=180):
    payload = json.dumps({'model': model, 'prompt': prompt, 'stream': False,
                          'options': {'temperature': 0.4}}).encode('utf-8')
    req = urllib.request.Request(base.rstrip('/') + '/api/generate', data=payload,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode('utf-8'))
    return (data.get('response') or '').strip()


# ================================================================== asisten
HELP_TEXT = """🤖 Asisten PC
Chat biasa - tanya apa saja (model lokal).
/status - info PC
/screenshot - tangkapan layar PC
/perintah <powershell> - jalankan perintah di PC
/lampu on|off [nama] - kontrol lampu
/lock - kunci PC
/indeks - indeks ulang folder dokumen
/ingat <catatan> - simpan catatan ke dokumen
/reset - lupakan riwayat chat
/help - pesan ini"""


def load_config(path):
    with open(path, 'r', encoding='utf-8-sig') as fh:
        return json.load(fh)


def is_allowed(config, chat_id):
    return str(chat_id) in [str(x) for x in (config.get('allowed_chat_ids') or [])]


def control_light(config, args):
    lights = config.get('lights') or {}
    if not lights:
        return 'Belum ada lampu dikonfigurasi di config.json.'
    if not args:
        return 'Pakai: /lampu on|off [nama]\nLampu: ' + ', '.join(lights.keys())
    action = args[0].lower()
    name = args[1] if len(args) > 1 else next(iter(lights))
    if name not in lights:
        return 'Lampu "%s" tidak ada. Pilihan: %s' % (name, ', '.join(lights.keys()))
    if action not in ('on', 'off'):
        return 'Aksi harus on atau off.'
    url = (lights[name] or {}).get(action)
    if not url:
        return 'URL untuk "%s" (%s) belum diatur.' % (name, action)
    try:
        with urllib.request.urlopen(url, timeout=8) as resp:
            return '💡 Lampu %s: %s (HTTP %s)' % (name, action.upper(), resp.status)
    except Exception as err:  # noqa: BLE001
        return 'Gagal menghubungi lampu %s: %s' % (name, err)


def build_prompt(config, history, question, hits):
    context = ''
    if hits:
        context = '\n\nKONTEKS DOKUMEN:\n' + '\n\n'.join(
            '[%d] %s\n%s' % (i + 1, ch['file'], ch['text'][:1200]) for i, (_, ch) in enumerate(hits))
        context += ('\n\nJika pertanyaan berkaitan dengan dokumen di atas, jawab dari konteks itu dan '
                    'sebut nama filenya. Jika tidak, jawab dengan pengetahuanmu sendiri.')
    history_text = ''
    for msg in history[-6:]:
        history_text += '%s: %s\n' % ('User' if msg['role'] == 'user' else 'Asisten', msg['content'][:600])
    return ('Kamu asisten PC pribadi di Telegram. Jawab singkat, ramah, dalam bahasa Indonesia.\n'
            + (('RIWAYAT:\n' + history_text) if history_text else '')
            + context
            + '\n\nUser: ' + question + '\nAsisten:')


def chat_answer(config, history, question):
    index_path = os.path.join(HERE, config.get('index_file') or 'assistant_index.json')
    index = load_index(index_path)
    hits = search(index, question) if index else []

    base = config.get('ollama_url') or DEFAULT_OLLAMA
    models = [config['model']] if config.get('model') else ollama_models(base)
    if models:
        try:
            answer = ollama_generate(base, models[0], build_prompt(config, history, question, hits))
            if answer:
                return answer
        except Exception as err:  # noqa: BLE001
            print('Ollama error:', err, file=sys.stderr)

    if hits:
        lines = ['(Model lokal tidak tersedia - potongan dokumen paling relevan:)']
        for i, (_, ch) in enumerate(hits, 1):
            lines.append('\n[%d] %s\n%s' % (i, ch['file'], ch['text'][:500]))
        return '\n'.join(lines)
    return '(Model lokal tidak tersedia dan tidak ada dokumen yang cocok.)'


def handle_message(tg, msg, config):
    chat_id = msg.get('chat', {}).get('id')
    text = (msg.get('text') or '').strip()
    if not chat_id or not text:
        return

    if not is_allowed(config, chat_id):
        tg.send_message(chat_id, '⛔ Chat ID kamu: %s\nTambahkan ke "allowed_chat_ids" di config.json.' % chat_id)
        return

    history = config.setdefault('_history', {}).setdefault(str(chat_id), [])

    if not text.startswith('/'):
        reply = chat_answer(config, history, text)
        history.append({'role': 'user', 'content': text})
        history.append({'role': 'assistant', 'content': reply})
        del history[:-8]
        tg.send_message(chat_id, reply)
        return

    parts = text.split()
    cmd = parts[0].lstrip('/').split('@')[0].lower()
    args = parts[1:]

    if cmd in ('start', 'help'):
        reply = HELP_TEXT
    elif cmd == 'status':
        reply = '🖥️ Status PC\n' + pc_status()
    elif cmd == 'screenshot':
        shot_dir = config.get('screenshot_dir') or os.path.join(HERE, 'screenshots')
        os.makedirs(shot_dir, exist_ok=True)
        path = os.path.join(shot_dir, 'pc_%s.png' % time.strftime('%Y%m%d_%H%M%S'))
        try:
            if take_screenshot(path):
                tg.send_photo(chat_id, path, caption='🖥️ Layar PC - ' + time.strftime('%H:%M:%S'))
                return
            reply = 'Gagal mengambil screenshot.'
        except Exception as err:  # noqa: BLE001
            reply = 'Gagal screenshot: %s' % err
    elif cmd == 'perintah':
        script = text.split(' ', 1)[1] if ' ' in text else ''
        if not script.strip():
            reply = 'Pakai: /perintah <powershell>\nContoh: /perintah Get-Date'
        else:
            try:
                output = run_ps(script, timeout=60)
                reply = ('$ ' + script + '\n' + (output or '(selesai tanpa output)'))[:3800]
            except subprocess.TimeoutExpired:
                reply = 'Perintah timeout (60 detik).'
            except Exception as err:  # noqa: BLE001
                reply = 'Gagal: %s' % err
    elif cmd == 'lampu':
        reply = control_light(config, args)
    elif cmd == 'lock':
        run_ps('rundll32.exe user32.dll,LockWorkStation')
        reply = '🔒 PC dikunci.'
    elif cmd == 'reset':
        history.clear()
        reply = 'Riwayat chat dihapus.'
    elif cmd == 'ingat':
        note = text.split(' ', 1)[1] if ' ' in text else ''
        if not note.strip():
            reply = 'Pakai: /ingat <catatan>'
        else:
            docs = os.path.join(HERE, config.get('docs_folder') or 'docs')
            os.makedirs(docs, exist_ok=True)
            with open(os.path.join(docs, 'catatan.md'), 'a', encoding='utf-8') as fh:
                fh.write('\n- [%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M'), note))
            reply = 'Catatan disimpan. Jalankan /indeks agar ikut dicari.'
    elif cmd == 'indeks':
        docs = os.path.join(HERE, config.get('docs_folder') or 'docs')
        if not os.path.isdir(docs):
            reply = 'Folder dokumen belum ada: %s' % docs
        else:
            index = build_index(docs, os.path.join(HERE, config.get('index_file') or 'assistant_index.json'))
            reply = 'Indeks selesai: %d file, %d potongan.' % (len(index['files']), index['n'])
    else:
        reply = 'Perintah tidak dikenal. /help untuk daftar perintah.'

    tg.send_message(chat_id, reply)


# ================================================================== main
def main():
    parser = argparse.ArgumentParser(description='Asisten PC lokal (Telegram + Ollama + RAG)')
    parser.add_argument('--config', default=os.path.join(HERE, 'config.json'))
    parser.add_argument('--once', action='store_true', help='Proses update sekali lalu keluar (tes)')
    args = parser.parse_args()

    config = load_config(args.config)
    token = config.get('token') or os.environ.get('TELEGRAM_BOT_TOKEN', '')
    if not token or token.startswith('ISI'):
        print('Token bot belum diisi di config.json.', file=sys.stderr)
        return 1
    tg = Telegram(token)

    if args.once:
        updates = tg.get_updates(0, timeout=1)
        for upd in updates:
            if 'message' in upd:
                handle_message(tg, upd['message'], config)
        return 0

    print('Asisten jalan. Ctrl+C untuk berhenti.')
    offset = 0
    while True:
        try:
            updates = tg.get_updates(offset, timeout=30)
            for upd in updates:
                offset = upd['update_id'] + 1
                if 'message' in upd:
                    try:
                        handle_message(tg, upd['message'], config)
                    except Exception as err:  # noqa: BLE001
                        print('Error proses pesan:', err, file=sys.stderr)
        except KeyboardInterrupt:
            break
        except Exception as err:  # noqa: BLE001
            print('Koneksi bermasalah, coba lagi 5 dtk:', err, file=sys.stderr)
            time.sleep(5)
    return 0


if __name__ == '__main__':
    sys.exit(main())
