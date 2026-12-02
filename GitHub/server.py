#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EchoRead / 声页 — 英文文本转语音朗读平台

零第三方依赖：
  * Python 标准库 HTTP 服务
  * 腾讯云语音合成 TC3-HMAC-SHA256 签名
  * 句子级 MP3 磁盘缓存
  * 本地词典 + 在线词典 enrichment

运行：
  python server.py
  # 浏览器打开 http://127.0.0.1:8000
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

# ---------------------------------------------------------------------------
# 路径与配置
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
APP_DIR = ROOT / "app"
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"
CACHE_DIR = Path(os.environ.get("CACHE_DIR", ROOT / "cache")).resolve()
AUDIO_CACHE_DIR = CACHE_DIR / "audio"
DICT_CACHE_DIR = CACHE_DIR / "dictionary"


def load_dotenv(path: Path) -> None:
    """极简 .env 读取器；已存在的环境变量优先，不覆盖。"""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv(ROOT / ".env")

RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
HOST = os.environ.get("HOST", "0.0.0.0" if RENDER_EXTERNAL_URL else "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
TTS_PROVIDER = os.environ.get("TTS_PROVIDER", "auto").strip().lower()

TENCENT_SECRET_ID = os.environ.get("TENCENT_SECRET_ID", "").strip()
TENCENT_SECRET_KEY = os.environ.get("TENCENT_SECRET_KEY", "").strip()
TENCENT_REGION = os.environ.get("TENCENT_REGION", "ap-guangzhou").strip()
TENCENT_VOICE_UK = os.environ.get("TENCENT_VOICE_UK", "501008").strip()
TENCENT_VOICE_US = os.environ.get("TENCENT_VOICE_US", "101050").strip()
TENCENT_VOICE_UK_NAME = os.environ.get("TENCENT_VOICE_UK_NAME", "WeJames").strip()
TENCENT_VOICE_US_NAME = os.environ.get("TENCENT_VOICE_US_NAME", "WeJack").strip()
TENCENT_MODEL_TYPE = int(os.environ.get("TENCENT_MODEL_TYPE", "1"))
TENCENT_SAMPLE_RATE = int(os.environ.get("TENCENT_SAMPLE_RATE", "16000"))
TENCENT_CODEC = os.environ.get("TENCENT_CODEC", "mp3").strip().lower()

MAX_TEXT_CHARS = int(os.environ.get("MAX_TEXT_CHARS", "5000"))
MAX_SEGMENT_CHARS = 420
CACHE_MAX_MB = float(os.environ.get("CACHE_MAX_MB", "512"))
ONLINE_DICTIONARY = os.environ.get("ONLINE_DICTIONARY", "1").lower() not in {
    "0",
    "false",
    "no",
    "off",
}
# 跨域策略：默认放开所有来源（取消域名白名单）。
# 可填单个来源、逗号分隔的多个来源，或 *。
CORS_ALLOW_ORIGIN = os.environ.get("CORS_ALLOW_ORIGIN", "*").strip() or "*"
CORS_ALLOW_ORIGINS = [
    item.strip().rstrip("/")
    for item in CORS_ALLOW_ORIGIN.split(",")
    if item.strip()
]
# 前后端分域时返回绝对音频地址；Render 上自动读取 RENDER_EXTERNAL_URL
PUBLIC_BASE_URL = (
    os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/") or RENDER_EXTERNAL_URL
)
DICTIONARY_API = os.environ.get(
    "DICTIONARY_API", "https://api.dictionaryapi.dev/api/v2/entries/en/"
).strip().rstrip("/") + "/"
DATAMUSE_API = os.environ.get("DATAMUSE_API", "https://api.datamuse.com/words").strip()
HTTP_USER_AGENT = "EchoRead/1.0 (+https://localhost; English reading practice)"

VOICE_META = {
    "uk": {
        "accent": "uk",
        "label": "英式",
        "englishLabel": "British English",
        "voiceId": TENCENT_VOICE_UK,
        "voiceName": TENCENT_VOICE_UK_NAME,
        "lang": "en-GB",
    },
    "us": {
        "accent": "us",
        "label": "美式",
        "englishLabel": "American English",
        "voiceId": TENCENT_VOICE_US,
        "voiceName": TENCENT_VOICE_US_NAME,
        "lang": "en-US",
    },
}

AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
DICT_CACHE_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------


class ApiError(Exception):
    def __init__(self, status: int, message: str, detail: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.detail = detail


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sha256_hex(value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def human_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.1f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:.1f} MB"
    return f"{n / 1024 ** 3:.2f} GB"


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def public_audio_url(filename: str) -> str:
    path = f"/audio/{filename}"
    return f"{PUBLIC_BASE_URL}{path}" if PUBLIC_BASE_URL else path


# ---------------------------------------------------------------------------
# 句子切分
# ---------------------------------------------------------------------------

# 英文常见缩写中的点不能作为句末
_ABBREVIATIONS = [
    "Mr.",
    "Mrs.",
    "Ms.",
    "Dr.",
    "Prof.",
    "Sr.",
    "Jr.",
    "St.",
    "Mt.",
    "vs.",
    "etc.",
    "e.g.",
    "i.e.",
    "U.S.",
    "U.K.",
    "a.m.",
    "p.m.",
    "No.",
    "Fig.",
    "Inc.",
    "Ltd.",
    "Co.",
]
_ABBREV_RE = re.compile(
    r"\b(" + "|".join(re.escape(x.rstrip(".")) for x in _ABBREVIATIONS) + r")\.",
    re.IGNORECASE,
)
_INITIAL_RE = re.compile(r"\b([A-Z])\.(?=\s+[A-Z][a-z])")
_DECIMAL_RE = re.compile(r"(?<=\d)\.(?=\d)")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])(?=[\"'”’)\]]*\s+[A-Z0-9\"“'(\[])")
_FINAL_ABBREV_RE = re.compile(r"(?:a\.m|p\.m|etc|e\.g|i\.e)\.(?=\s+[A-Z\"“])")


def split_after_final_abbrev(sentence: str) -> list[str]:
    """a.m. / p.m. 等既可能是缩写，也可能是句末；后接大写时再切一次。"""
    cuts = [match.end() for match in _FINAL_ABBREV_RE.finditer(sentence)]
    if not cuts:
        return [sentence]
    pieces: list[str] = []
    last = 0
    for cut in cuts:
        piece = sentence[last:cut].strip()
        if piece:
            pieces.append(piece)
        last = cut
    rest = sentence[last:].strip()
    if rest:
        pieces.append(rest)
    return pieces


def split_sentences(paragraph: str) -> list[str]:
    text = normalize_ws(paragraph)
    if not text:
        return []

    # 用占位符保护缩写、首字母缩写、小数点
    protected = _ABBREV_RE.sub(lambda m: m.group(1) + "\x00", text)
    protected = _INITIAL_RE.sub(lambda m: m.group(1) + "\x00", protected)
    protected = _DECIMAL_RE.sub("\x00", protected)

    pieces = [p.strip() for p in _SENTENCE_SPLIT_RE.split(protected) if p.strip()]
    if not pieces:
        pieces = [protected]

    results: list[str] = []
    for piece in pieces:
        restored = piece.replace("\x00", ".").strip()
        if not restored:
            continue
        results.extend(split_after_final_abbrev(restored))
    return [item for item in results if item]


def hard_wrap_sentence(sentence: str, limit: int = MAX_SEGMENT_CHARS) -> list[str]:
    """超长句按逗号/分号/空格切到 limit 以内。"""
    if len(sentence) <= limit:
        return [sentence]
    chunks: list[str] = []
    rest = sentence
    while len(rest) > limit:
        window = rest[:limit]
        cut = -1
        for sep in ("; ", ", ", " — ", " – ", " "):
            pos = window.rfind(sep)
            if pos >= limit * 0.45:
                cut = pos + len(sep)
                break
        if cut <= 0:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = limit
        chunk = rest[:cut].strip()
        if chunk:
            chunks.append(chunk)
        rest = rest[cut:].strip()
    if rest:
        chunks.append(rest)
    return chunks


def split_text(text: str) -> list[dict[str, Any]]:
    """返回句子级 segments，保留段落信息。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    paragraphs = re.split(r"\n\s*\n+", text)
    segments: list[dict[str, Any]] = []
    index = 0
    for p_idx, paragraph in enumerate(paragraphs):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        # 单个换行视为同一段内的空格
        paragraph = re.sub(r"\s*\n\s*", " ", paragraph)
        for sentence in split_sentences(paragraph):
            for chunk in hard_wrap_sentence(sentence):
                chunk = chunk.strip()
                if not chunk:
                    continue
                segments.append(
                    {
                        "index": index,
                        "paragraph": p_idx,
                        "text": chunk,
                        "chars": len(chunk),
                        "wordCount": len(re.findall(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*", chunk)),
                    }
                )
                index += 1
    return segments


# ---------------------------------------------------------------------------
# 腾讯云 TTS（TC3-HMAC-SHA256）
# ---------------------------------------------------------------------------


class TTSError(Exception):
    pass


class TencentTTS:
    endpoint = "https://tts.tencentcloudapi.com"
    host = "tts.tencentcloudapi.com"
    service = "tts"
    version = "2019-08-23"
    action = "TextToVoice"

    def __init__(self) -> None:
        self.secret_id = TENCENT_SECRET_ID
        self.secret_key = TENCENT_SECRET_KEY
        self.region = TENCENT_REGION

    @property
    def configured(self) -> bool:
        return bool(self.secret_id and self.secret_key)

    def _voice_id(self, accent: str) -> str:
        raw = VOICE_META[accent]["voiceId"]
        if not raw:
            raise TTSError(f"未配置 {accent.upper()} 音色 ID")
        return raw

    def cache_key(self, text: str, accent: str) -> str:
        voice = self._voice_id(accent)
        raw = "|".join(
            [
                "tencent",
                self.version,
                self.region,
                voice,
                str(TENCENT_MODEL_TYPE),
                str(TENCENT_SAMPLE_RATE),
                TENCENT_CODEC,
                normalize_ws(text),
            ]
        )
        return sha256_hex(raw)

    def synthesize(self, text: str, accent: str, timeout: int = 45) -> bytes:
        if not self.configured:
            raise TTSError("腾讯云密钥未配置")
        if not text.strip():
            raise TTSError("待合成文本为空")

        voice = self._voice_id(accent)
        payload = {
            "Text": text,
            "SessionId": f"echoread-{uuid.uuid4().hex}",
            "VoiceType": int(voice) if voice.isdigit() else voice,
            "PrimaryLanguage": 2,
            "ModelType": TENCENT_MODEL_TYPE,
            "SampleRate": TENCENT_SAMPLE_RATE,
            "Codec": TENCENT_CODEC,
            "Speed": 0,
            "Volume": 0,
        }
        payload_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

        timestamp = int(time.time())
        date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
        content_type = "application/json; charset=utf-8"
        canonical_headers = (
            f"content-type:{content_type}\n"
            f"host:{self.host}\n"
            f"x-tc-action:{self.action.lower()}\n"
        )
        signed_headers = "content-type;host;x-tc-action"
        canonical_request = "\n".join(
            [
                "POST",
                "/",
                "",
                canonical_headers,
                signed_headers,
                sha256_hex(payload_bytes),
            ]
        )
        credential_scope = f"{date}/{self.service}/tc3_request"
        string_to_sign = "\n".join(
            [
                "TC3-HMAC-SHA256",
                str(timestamp),
                credential_scope,
                sha256_hex(canonical_request),
            ]
        )

        def sign(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        secret_date = sign(("TC3" + self.secret_key).encode("utf-8"), date)
        secret_service = sign(secret_date, self.service)
        secret_signing = sign(secret_service, "tc3_request")
        signature = hmac.new(
            secret_signing, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        authorization = (
            f"TC3-HMAC-SHA256 Credential={self.secret_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )

        headers = {
            "Authorization": authorization,
            "Content-Type": content_type,
            "Host": self.host,
            "X-TC-Action": self.action,
            "X-TC-Timestamp": str(timestamp),
            "X-TC-Version": self.version,
            "X-TC-Region": self.region,
        }

        request = urllib.request.Request(
            self.endpoint,
            data=payload_bytes,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            body = exc.read()
            detail = body.decode("utf-8", "replace")[:800]
            raise TTSError(f"腾讯云 HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TTSError(f"连接腾讯云失败: {exc}") from exc

        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise TTSError("腾讯云返回了无法解析的响应") from exc

        result = data.get("Response", {})
        if "Error" in result:
            err = result["Error"]
            raise TTSError(
                f"腾讯云 TTS 错误 {err.get('Code', 'Unknown')}: "
                f"{err.get('Message', '未知错误')}"
            )
        audio_b64 = result.get("Audio")
        if not audio_b64:
            request_id = result.get("RequestId", "")
            raise TTSError(f"腾讯云未返回音频数据（RequestId: {request_id}）")
        try:
            audio = base64.b64decode(audio_b64)
        except (ValueError, TypeError) as exc:
            raise TTSError("音频 base64 解码失败") from exc
        if len(audio) < 128:
            raise TTSError("腾讯云返回的音频数据过短")
        return audio


class BrowserTTS:
    """无密钥演示模式：服务端只负责切句，实际朗读由浏览器 speechSynthesis 完成。"""

    configured = True

    def cache_key(self, text: str, accent: str) -> str:
        return "browser-" + sha256_hex(f"{accent}|{normalize_ws(text)}")

    def synthesize(self, text: str, accent: str, timeout: int = 45) -> bytes:
        raise TTSError("浏览器语音模式不生成服务端音频")


def get_provider() -> TencentTTS | BrowserTTS:
    if TTS_PROVIDER == "browser":
        return BrowserTTS()
    if TTS_PROVIDER == "tencent":
        return TencentTTS()
    # auto
    return TencentTTS() if (TENCENT_SECRET_ID and TENCENT_SECRET_KEY) else BrowserTTS()


PROVIDER = get_provider()
PROVIDER_LOCK = threading.Lock()
CACHE_LOCKS: dict[str, threading.Lock] = {}
CACHE_LOCKS_GUARD = threading.Lock()


def cache_lock(key: str) -> threading.Lock:
    with CACHE_LOCKS_GUARD:
        lock = CACHE_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            CACHE_LOCKS[key] = lock
        return lock


def audio_path(key: str) -> Path:
    suffix = ".mp3" if TENCENT_CODEC == "mp3" else f".{TENCENT_CODEC}"
    return AUDIO_CACHE_DIR / f"{key}{suffix}"


def enforce_cache_limit() -> None:
    if CACHE_MAX_MB <= 0:
        return
    limit = int(CACHE_MAX_MB * 1024 * 1024)
    try:
        files = [(p, p.stat().st_size, p.stat().st_mtime) for p in AUDIO_CACHE_DIR.glob("*") if p.is_file()]
    except OSError:
        return
    total = sum(size for _, size, _ in files)
    if total <= limit:
        return
    with PROVIDER_LOCK:
        for path, size, _ in sorted(files, key=lambda item: item[2]):
            if total <= int(limit * 0.85):
                break
            try:
                path.unlink()
                total -= size
            except OSError:
                pass


def synthesize_cached(text: str, accent: str) -> tuple[Path, bool]:
    """返回 (音频路径, 是否命中缓存)。"""
    if not isinstance(PROVIDER, TencentTTS):
        raise TTSError("当前为浏览器语音模式")
    if not PROVIDER.configured:
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE,
            "尚未配置腾讯云 TTS 密钥",
            "请复制 .env.example 为 .env，填入 TENCENT_SECRET_ID / TENCENT_SECRET_KEY 后重启服务。",
        )

    key = PROVIDER.cache_key(text, accent)
    path = audio_path(key)
    if path.exists() and path.stat().st_size > 128:
        return path, True

    with cache_lock(key):
        if path.exists() and path.stat().st_size > 128:
            return path, True
        start = time.time()
        audio = PROVIDER.synthesize(text, accent)
        tmp = path.with_suffix(path.suffix + f".{uuid.uuid4().hex}.tmp")
        try:
            tmp.write_bytes(audio)
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        elapsed = time.time() - start
        print(
            f"[TTS] {accent.upper()} {len(text):>4} chars -> {human_bytes(len(audio))} "
            f"in {elapsed:.2f}s  key={key[:12]}",
            flush=True,
        )
        enforce_cache_limit()
        return path, False


# ---------------------------------------------------------------------------
# 词典
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*")
_POS_PREFIX_RE = re.compile(
    r"^(n|v|vt|vi|a|adj|ad|adv|prep|pron|conj|num|art|aux|int|abbr|prefix|suffix)\.\s*",
    re.IGNORECASE,
)
_POS_ZH = {
    "n": "n.",
    "v": "v.",
    "vt": "vt.",
    "vi": "vi.",
    "a": "adj.",
    "adj": "adj.",
    "ad": "adv.",
    "adv": "adv.",
    "prep": "prep.",
    "pron": "pron.",
    "conj": "conj.",
    "num": "num.",
    "art": "art.",
    "aux": "aux.",
    "int": "int.",
    "abbr": "abbr.",
    "prefix": "prefix",
    "suffix": "suffix",
}

_STOPWORDS = {
    "a",
    "an",
    "the",
    "to",
    "of",
    "in",
    "on",
    "at",
    "for",
    "with",
    "and",
    "or",
    "but",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "being",
    "this",
    "that",
    "these",
    "those",
    "my",
    "your",
    "his",
    "her",
    "its",
    "our",
    "their",
    "as",
    "by",
    "from",
    "than",
    "so",
    "very",
    "more",
    "most",
    "i",
    "you",
    "he",
    "she",
    "it",
    "we",
    "they",
    "me",
    "him",
    "us",
    "them",
    "do",
    "does",
    "did",
    "have",
    "has",
    "had",
    "will",
    "would",
    "can",
    "could",
    "should",
    "may",
    "might",
    "must",
    "not",
    "no",
    "if",
    "then",
    "there",
    "here",
    "what",
    "which",
    "who",
    "whom",
    "whose",
    "when",
    "where",
    "why",
    "how",
    "all",
    "any",
    "some",
    "such",
}

CURATED_DICTIONARY: dict[str, dict[str, Any]] = {
    "quiet": {
        "phonetics": {"uk": "/ˈkwaɪət/", "us": "/ˈkwaɪət/"},
        "meanings": [
            {"pos": "adj.", "def": "安静的；轻声的；平静的"},
            {"pos": "n.", "def": "宁静；安静"},
        ],
        "phrases": [
            {"en": "keep quiet", "zh": "保持安静"},
            {"en": "a quiet place", "zh": "一个安静的地方"},
            {"en": "peace and quiet", "zh": "安宁与清静"},
        ],
        "examples": [
            {
                "en": "The quiet power of small habits is easy to underestimate.",
                "zh": "小习惯那种安静的力量，很容易被低估。",
            },
            {
                "en": "She found a quiet corner of the library to read.",
                "zh": "她在图书馆里找了一个安静的角落读书。",
            },
        ],
    },
    "power": {
        "phonetics": {"uk": "/ˈpaʊə(r)/", "us": "/ˈpaʊər/"},
        "meanings": [
            {"pos": "n.", "def": "力量；能力；权力；电力"},
            {"pos": "v.", "def": "驱动；为……提供动力"},
        ],
        "phrases": [
            {"en": "the power of habit", "zh": "习惯的力量"},
            {"en": "in power", "zh": "执政；掌权"},
            {"en": "power through", "zh": "咬牙坚持完成"},
        ],
        "examples": [
            {
                "en": "Knowledge is power, but only when it is put into practice.",
                "zh": "知识就是力量，但前提是把它付诸实践。",
            }
        ],
    },
    "habit": {
        "phonetics": {"uk": "/ˈhæbɪt/", "us": "/ˈhæbɪt/"},
        "meanings": [
            {"pos": "n.", "def": "习惯；习性；惯常行为"},
        ],
        "phrases": [
            {"en": "form a habit", "zh": "养成习惯"},
            {"en": "break a habit", "zh": "戒掉习惯"},
            {"en": "out of habit", "zh": "出于习惯"},
        ],
        "examples": [
            {
                "en": "A single page read each night may seem insignificant, yet it becomes a habit.",
                "zh": "每晚读一页看似微不足道，却会慢慢成为一种习惯。",
            },
            {
                "en": "Old habits are hard to break.",
                "zh": "旧习惯很难戒掉。",
            },
        ],
    },
    "underestimate": {
        "phonetics": {"uk": "/ˌʌndərˈestɪmeɪt/", "us": "/ˌʌndərˈestɪmeɪt/"},
        "meanings": [
            {"pos": "v.", "def": "低估；轻视"},
            {"pos": "n.", "def": "低估"},
        ],
        "phrases": [
            {"en": "underestimate the importance of", "zh": "低估……的重要性"},
            {"en": "never underestimate", "zh": "永远不要低估"},
        ],
        "examples": [
            {
                "en": "We often underestimate how much a small daily effort can change us.",
                "zh": "我们常常低估每天一点小努力能带来多大的改变。",
            }
        ],
    },
    "insignificant": {
        "phonetics": {"uk": "/ˌɪnsɪɡˈnɪfɪkənt/", "us": "/ˌɪnsɪɡˈnɪfɪkənt/"},
        "meanings": [
            {"pos": "adj.", "def": "微不足道的；不重要的"},
        ],
        "phrases": [
            {"en": "seemingly insignificant", "zh": "看似微不足道的"},
            {"en": "insignificant detail", "zh": "无关紧要的细节"},
        ],
        "examples": [
            {
                "en": "What looks insignificant today can compound into something remarkable.",
                "zh": "今天看似微不足道的事，日积月累也能变得了不起。",
            }
        ],
    },
    "deliberate": {
        "phonetics": {"uk": "/dɪˈlɪbərət/", "us": "/dɪˈlɪbərət/"},
        "meanings": [
            {"pos": "adj.", "def": "深思熟虑的；故意的；从容的"},
            {"pos": "v.", "def": "仔细考虑；商议"},
        ],
        "phrases": [
            {"en": "deliberate practice", "zh": "刻意练习"},
            {"en": "a deliberate choice", "zh": "深思熟虑的选择"},
        ],
        "examples": [
            {
                "en": "Ten minutes of deliberate practice can slowly reshape the way we think and speak.",
                "zh": "十分钟的刻意练习，能慢慢重塑我们思考和表达的方式。",
            }
        ],
    },
    "practice": {
        "phonetics": {"uk": "/ˈpræktɪs/", "us": "/ˈpræktɪs/"},
        "meanings": [
            {"pos": "n.", "def": "练习；实践；惯例；诊所"},
            {"pos": "v.", "def": "（美式拼写）练习；实践"},
        ],
        "phrases": [
            {"en": "put into practice", "zh": "付诸实践"},
            {"en": "practice makes perfect", "zh": "熟能生巧"},
            {"en": "daily practice", "zh": "每日练习"},
        ],
        "examples": [
            {
                "en": "Practice is the bridge between knowing and doing.",
                "zh": "练习是“知道”与“做到”之间的桥梁。",
            }
        ],
    },
    "reshape": {
        "phonetics": {"uk": "/ˌriːˈʃeɪp/", "us": "/ˌriːˈʃeɪp/"},
        "meanings": [
            {"pos": "v.", "def": "重塑；改造；重新塑造"},
        ],
        "phrases": [
            {"en": "reshape the way we think", "zh": "重塑我们的思维方式"},
            {"en": "reshape an industry", "zh": "重塑一个行业"},
        ],
        "examples": [
            {
                "en": "Small, consistent actions reshape us more than occasional bursts of effort.",
                "zh": "持续的小行动比偶尔的爆发更能重塑我们。",
            }
        ],
    },
    "consistency": {
        "phonetics": {"uk": "/kənˈsɪstənsi/", "us": "/kənˈsɪstənsi/"},
        "meanings": [
            {"pos": "n.", "def": "一致性；连贯性；坚持不懈"},
        ],
        "phrases": [
            {"en": "consistency is key", "zh": "坚持是关键"},
            {"en": "with consistency", "zh": "持续地；始终如一地"},
        ],
        "examples": [
            {
                "en": "The secret is not intensity, but consistency.",
                "zh": "秘诀不在于强度，而在于坚持。",
            }
        ],
    },
    "intensity": {
        "phonetics": {"uk": "/ɪnˈtensəti/", "us": "/ɪnˈtensəti/"},
        "meanings": [
            {"pos": "n.", "def": "强度；强烈；紧张"},
        ],
        "phrases": [
            {"en": "high intensity", "zh": "高强度"},
            {"en": "the intensity of the emotion", "zh": "情绪的强烈程度"},
        ],
        "examples": [
            {
                "en": "She trained with such intensity that everyone noticed.",
                "zh": "她训练得如此投入，所有人都注意到了。",
            }
        ],
    },
    "curious": {
        "phonetics": {"uk": "/ˈkjʊəriəs/", "us": "/ˈkjʊriəs/"},
        "meanings": [
            {"pos": "adj.", "def": "好奇的；求知欲强的；奇怪的"},
        ],
        "phrases": [
            {"en": "curious about", "zh": "对……感到好奇"},
            {"en": "stay curious", "zh": "保持好奇"},
        ],
        "examples": [
            {
                "en": "Stay curious, and let time do the rest.",
                "zh": "保持好奇，剩下的交给时间。",
            }
        ],
    },
    "serendipity": {
        "phonetics": {"uk": "/ˌserənˈdɪpəti/", "us": "/ˌserənˈdɪpəti/"},
        "meanings": [
            {"pos": "n.", "def": "意外发现美好事物的运气；机缘巧合"},
        ],
        "phrases": [
            {"en": "pure serendipity", "zh": "纯粹的意外之喜"},
            {"en": "a moment of serendipity", "zh": "机缘巧合的瞬间"},
        ],
        "examples": [
            {
                "en": "Finding that little bookshop was pure serendipity.",
                "zh": "发现那家小书店纯属机缘巧合。",
            }
        ],
    },
    "library": {
        "phonetics": {"uk": "/ˈlaɪbrəri/", "us": "/ˈlaɪbreri/"},
        "meanings": [
            {"pos": "n.", "def": "图书馆；藏书；文库"},
        ],
        "phrases": [
            {"en": "public library", "zh": "公共图书馆"},
            {"en": "a library of books", "zh": "一座藏书库"},
        ],
        "examples": [
            {
                "en": "Over a year, one page a night becomes a library.",
                "zh": "一年下来，每晚一页也能汇成一座图书馆。",
            }
        ],
    },
    "likewise": {
        "phonetics": {"uk": "/ˈlaɪkwaɪz/", "us": "/ˈlaɪkwaɪz/"},
        "meanings": [
            {"pos": "adv.", "def": "同样地；也；此外"},
        ],
        "phrases": [
            {"en": "likewise for", "zh": "对……也是如此"},
            {"en": "and likewise", "zh": "同样地"},
        ],
        "examples": [
            {
                "en": "Likewise, a few minutes of reading can change your day.",
                "zh": "同样地，几分钟的阅读也能改变你的一天。",
            }
        ],
    },
    "single": {
        "phonetics": {"uk": "/ˈsɪŋɡl/", "us": "/ˈsɪŋɡl/"},
        "meanings": [
            {"pos": "adj.", "def": "单一的；单个的；单身的"},
            {"pos": "n.", "def": "单程票；单打比赛"},
            {"pos": "v.", "def": "挑选；选出"},
        ],
        "phrases": [
            {"en": "a single page", "zh": "一页"},
            {"en": "single out", "zh": "挑出；特别指出"},
        ],
        "examples": [
            {
                "en": "A single page read each night may seem insignificant.",
                "zh": "每晚读一页，也许看起来微不足道。",
            }
        ],
    },
    "page": {
        "phonetics": {"uk": "/peɪdʒ/", "us": "/peɪdʒ/"},
        "meanings": [
            {"pos": "n.", "def": "页；页面；历史篇章"},
            {"pos": "v.", "def": "翻阅；（用传呼机）呼叫"},
        ],
        "phrases": [
            {"en": "turn the page", "zh": "翻页；翻开新篇章"},
            {"en": "on the same page", "zh": "想法一致"},
        ],
        "examples": [
            {
                "en": "She turned the page and kept reading.",
                "zh": "她翻过一页，继续读下去。",
            }
        ],
    },
    "secret": {
        "phonetics": {"uk": "/ˈsiːkrət/", "us": "/ˈsiːkrət/"},
        "meanings": [
            {"pos": "n.", "def": "秘密；秘诀"},
            {"pos": "adj.", "def": "秘密的；隐秘的"},
        ],
        "phrases": [
            {"en": "keep a secret", "zh": "保守秘密"},
            {"en": "the secret to success", "zh": "成功的秘诀"},
        ],
        "examples": [
            {
                "en": "The secret is not intensity, but consistency.",
                "zh": "秘诀不在于强度，而在于坚持。",
            }
        ],
    },
    "slowly": {
        "phonetics": {"uk": "/ˈsləʊli/", "us": "/ˈsloʊli/"},
        "meanings": [
            {"pos": "adv.", "def": "缓慢地；慢慢地"},
        ],
        "phrases": [
            {"en": "slowly but surely", "zh": "缓慢但稳步地"},
            {"en": "slowly and carefully", "zh": "缓慢而仔细地"},
        ],
        "examples": [
            {
                "en": "Slowly but surely, the words began to feel familiar.",
                "zh": "慢慢地，这些词开始变得熟悉起来。",
            }
        ],
    },
    "start": {
        "phonetics": {"uk": "/stɑːt/", "us": "/stɑːrt/"},
        "meanings": [
            {"pos": "v.", "def": "开始；启动；出发"},
            {"pos": "n.", "def": "开始；起点"},
        ],
        "phrases": [
            {"en": "start with", "zh": "从……开始"},
            {"en": "from the start", "zh": "从一开始"},
        ],
        "examples": [
            {
                "en": "Start small, stay curious, and let time do the rest.",
                "zh": "从小处开始，保持好奇，剩下的交给时间。",
            }
        ],
    },
    "small": {
        "phonetics": {"uk": "/smɔːl/", "us": "/smɔːl/"},
        "meanings": [
            {"pos": "adj.", "def": "小的；少的；年幼的"},
        ],
        "phrases": [
            {"en": "small steps", "zh": "小步"},
            {"en": "in a small way", "zh": "在小的方面"},
        ],
        "examples": [
            {
                "en": "Small steps, repeated daily, go a long way.",
                "zh": "每天重复的小步，能走得很远。",
            }
        ],
    },
    "time": {
        "phonetics": {"uk": "/taɪm/", "us": "/taɪm/"},
        "meanings": [
            {"pos": "n.", "def": "时间；次数；时代"},
            {"pos": "v.", "def": "为……计时；安排时间"},
        ],
        "phrases": [
            {"en": "over time", "zh": "随着时间的推移"},
            {"en": "in time", "zh": "及时；最终"},
            {"en": "time and again", "zh": "一次又一次"},
        ],
        "examples": [
            {
                "en": "Over time, those small choices become who we are.",
                "zh": "随着时间推移，那些小选择塑造了我们是谁。",
            }
        ],
    },
    "change": {
        "phonetics": {"uk": "/tʃeɪndʒ/", "us": "/tʃeɪndʒ/"},
        "meanings": [
            {"pos": "v.", "def": "改变；更换；兑换"},
            {"pos": "n.", "def": "变化；零钱"},
        ],
        "phrases": [
            {"en": "change your mind", "zh": "改变主意"},
            {"en": "a change of pace", "zh": "节奏的改变"},
        ],
        "examples": [
            {
                "en": "A small change in routine can make a big difference.",
                "zh": "日常习惯的小改变也能带来大不同。",
            }
        ],
    },
    "read": {
        "phonetics": {"uk": "/riːd/", "us": "/riːd/"},
        "meanings": [
            {"pos": "v.", "def": "阅读；朗读；理解"},
            {"pos": "n.", "def": "阅读；读物"},
        ],
        "phrases": [
            {"en": "read aloud", "zh": "大声朗读"},
            {"en": "read between the lines", "zh": "体会言外之意"},
        ],
        "examples": [
            {
                "en": "Read a little every day, and your ear for English will improve.",
                "zh": "每天读一点，你的英语语感会逐渐提高。",
            }
        ],
    },
    "word": {
        "phonetics": {"uk": "/wɜːd/", "us": "/wɜːrd/"},
        "meanings": [
            {"pos": "n.", "def": "单词；话语；消息"},
        ],
        "phrases": [
            {"en": "in other words", "zh": "换句话说"},
            {"en": "word by word", "zh": "逐字地"},
        ],
        "examples": [
            {
                "en": "Click any word to see its phonetic spelling and meaning.",
                "zh": "点击任意单词，即可查看音标和释义。",
            }
        ],
    },
    "english": {
        "phonetics": {"uk": "/ˈɪŋɡlɪʃ/", "us": "/ˈɪŋɡlɪʃ/"},
        "meanings": [
            {"pos": "n.", "def": "英语；英国人"},
            {"pos": "adj.", "def": "英语的；英国的"},
        ],
        "phrases": [
            {"en": "spoken English", "zh": "英语口语"},
            {"en": "English literature", "zh": "英国文学"},
        ],
        "examples": [
            {
                "en": "Reading English aloud is a simple way to train your ear.",
                "zh": "大声朗读英语是训练语感的简单方法。",
            }
        ],
    },
    "listen": {
        "phonetics": {"uk": "/ˈlɪsn/", "us": "/ˈlɪsn/"},
        "meanings": [
            {"pos": "v.", "def": "听；倾听；听从"},
        ],
        "phrases": [
            {"en": "listen to", "zh": "听……"},
            {"en": "listen carefully", "zh": "仔细听"},
        ],
        "examples": [
            {
                "en": "Listen to the sentence, then repeat it out loud.",
                "zh": "听一遍句子，然后大声跟读。",
            }
        ],
    },
    "sentence": {
        "phonetics": {"uk": "/ˈsentəns/", "us": "/ˈsentəns/"},
        "meanings": [
            {"pos": "n.", "def": "句子；判决"},
            {"pos": "v.", "def": "判决；宣判"},
        ],
        "phrases": [
            {"en": "a complete sentence", "zh": "一个完整的句子"},
            {"en": "sentence stress", "zh": "句子重音"},
        ],
        "examples": [
            {
                "en": "Tap a sentence to hear just that sentence.",
                "zh": "点击一个句子，只听这一句。",
            }
        ],
    },
}


def _wrap_phonetic(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("/") and value.endswith("/"):
        return value
    return f"/{value.strip('/')}/"


def _parse_pos_from_text(text: str) -> str:
    match = _POS_PREFIX_RE.match(text.strip())
    if not match:
        return ""
    raw = match.group(1).lower()
    return _POS_ZH.get(raw, f"{raw}.")


def _clean_meaning_text(text: str) -> str:
    text = _POS_PREFIX_RE.sub("", text.strip())
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ;；,，")
    return text


def _parse_meanings_from_translation(translation: str) -> list[dict[str, str]]:
    meanings: list[dict[str, str]] = []
    for line in re.split(r"[\n;；]+", translation or ""):
        line = line.strip()
        if not line:
            continue
        pos = _parse_pos_from_text(line) or "释义"
        definition = _clean_meaning_text(line)
        if definition:
            meanings.append({"pos": pos, "def": definition})
        if len(meanings) >= 5:
            break
    return meanings


def _parse_forms(exchange: str) -> str:
    if not exchange:
        return ""
    labels = {
        "p": "过去式",
        "d": "过去分词",
        "i": "现在分词",
        "3": "第三人称单数",
        "s": "复数",
        "r": "比较级",
        "t": "最高级",
        "0": "原形",
        "1": "原形",
    }
    parts: list[str] = []
    for token in exchange.split("/"):
        if ":" not in token:
            continue
        code, value = token.split(":", 1)
        if code in {"0", "1"}:
            continue
        label = labels.get(code)
        if label and value:
            parts.append(f"{label} {value}")
    return " · ".join(parts)


def _fallback_phrases(word: str, pos: str) -> list[dict[str, str]]:
    p = pos.lower().rstrip(".")
    if p in {"v", "vt", "vi"}:
        pairs = [(f"to {word}", "做……"), (f"{word} again", "再做一次")]
    elif p in {"adj"}:
        pairs = [(f"very {word}", "非常……"), (f"really {word}", "确实……")]
    elif p in {"adv"}:
        pairs = [(f"{word} enough", "足够……地"), (f"quite {word}", "相当……地")]
    elif p in {"n"}:
        pairs = [(f"a {word}", "一个……"), (f"the {word}", "这个……")]
    else:
        pairs = [(f"{word} in context", "语境中的……"), (f"the word {word}", "单词……")]
    return [{"en": en, "zh": zh, "auto": True} for en, zh in pairs]


def _fallback_examples(word: str, pos: str) -> list[dict[str, str]]:
    p = pos.lower().rstrip(".")
    if p in {"v", "vt", "vi"}:
        en = f"They decided to {word} before the meeting ended."
    elif p in {"adj"}:
        en = f"The result was surprisingly {word}."
    elif p in {"adv"}:
        en = f"She explained the idea {word}."
    elif p in {"n"}:
        en = f"The {word} made a real difference to the project."
    else:
        en = f"The word “{word}” appears often in everyday English."
    return [{"en": en, "zh": "自动示例句，建议结合上下文理解。", "auto": True}]


def _load_curated() -> dict[str, dict[str, Any]]:
    path = DATA_DIR / "dictionary.json"
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[dict] 读取 {path} 失败: {exc}", flush=True)
        return {}
    words = raw.get("words", raw) if isinstance(raw, dict) else {}
    if not isinstance(words, dict):
        return {}
    return {str(k).lower(): v for k, v in words.items() if isinstance(v, dict)}


CURATED_DICTIONARY.update(_load_curated())


def _load_lexicon() -> dict[str, dict[str, Any]]:
    path = DATA_DIR / "lexicon.json"
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[dict] 读取 {path} 失败: {exc}", flush=True)
        return {}
    words = raw.get("words", raw) if isinstance(raw, dict) else {}
    if not isinstance(words, dict):
        return {}
    return {str(k).lower(): v for k, v in words.items() if isinstance(v, dict)}


LEXICON = _load_lexicon()
LEXICON_PREFIXES: set[str] = set()
for _w in LEXICON:
    if len(_w) >= 5:
        LEXICON_PREFIXES.add(_w[:4])


def normalize_lookup_word(raw: str) -> str:
    word = (raw or "").strip().lower().replace("’", "'")
    word = re.sub(r"^[^a-z]+|[^a-z'\-]+$", "", word)
    if word.endswith("'s"):
        word = word[:-2]
    return word


def _entry_from_lexicon(word: str, raw: dict[str, Any]) -> dict[str, Any]:
    translation = str(raw.get("translation") or "")
    meanings = _parse_meanings_from_translation(translation)
    phonetic = _wrap_phonetic(str(raw.get("phonetic") or ""))
    pos = meanings[0]["pos"] if meanings else "—"
    phrases = _fallback_phrases(word, pos)
    examples = _fallback_examples(word, pos)
    return {
        "word": word,
        "phonetics": {"uk": phonetic, "us": phonetic},
        "meanings": meanings or [{"pos": "—", "def": "暂无中文释义"}],
        "phrases": phrases,
        "examples": examples,
        "forms": _parse_forms(str(raw.get("exchange") or "")),
        "source": "本地常用词库",
        "sourceKey": "lexicon",
        "auto": {"phrases": True, "examples": True},
    }


def _online_fetch_json(url: str, timeout: float = 6.0) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": HTTP_USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def _online_dictionary(word: str) -> dict[str, Any] | None:
    if not ONLINE_DICTIONARY:
        return None
    url = DICTIONARY_API + urllib.parse.quote(word)
    try:
        data = _online_fetch_json(url, timeout=5.5)
    except Exception:
        return None
    if not isinstance(data, list) or not data:
        return None
    return data[0] if isinstance(data[0], dict) else None


def _online_collocations(word: str) -> list[dict[str, str]]:
    if not ONLINE_DICTIONARY:
        return []
    queries = [
        f"{DATAMUSE_API}?rel_bgb={urllib.parse.quote(word)}&max=18",
        f"{DATAMUSE_API}?rel_bga={urllib.parse.quote(word)}&max=18",
    ]
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_online_fetch_json, url, 4.0) for url in queries]
        for future in futures:
            try:
                data = future.result()
                if isinstance(data, list):
                    results.append(data)
            except Exception:
                pass
    phrases: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(phrase: str) -> None:
        phrase = normalize_ws(phrase)
        key = phrase.lower()
        if len(phrase) < 3 or key in seen:
            return
        seen.add(key)
        phrases.append({"en": phrase, "zh": "", "auto": True})

    if len(results) > 0:
        for item in results[0]:
            w = str(item.get("word", "")).strip().lower()
            if (
                re.fullmatch(r"[a-z][a-z'\-]{1,}", w)
                and w not in _STOPWORDS
                and w != word
                and len(w) > 2
            ):
                add(f"{w} {word}")
            if len(phrases) >= 3:
                break
    if len(results) > 1:
        for item in results[1]:
            w = str(item.get("word", "")).strip().lower()
            if (
                re.fullmatch(r"[a-z][a-z'\-]{1,}", w)
                and w not in _STOPWORDS
                and w != word
                and len(w) > 2
            ):
                add(f"{word} {w}")
            if len(phrases) >= 5:
                break
    return phrases[:4]


def _enrich_with_online(base: dict[str, Any], word: str) -> dict[str, Any]:
    if not ONLINE_DICTIONARY:
        return base
    entry = json.loads(json.dumps(base, ensure_ascii=False))
    online = _online_dictionary(word)
    if online:
        # 音标：优先补全缺失项
        phonetics = online.get("phonetics") or []
        phonetic_text = ""
        if isinstance(phonetics, list):
            for item in phonetics:
                if isinstance(item, dict) and item.get("text"):
                    phonetic_text = str(item["text"])
                    break
        if not phonetic_text:
            phonetic_text = str(online.get("phonetic") or "")
        if phonetic_text:
            if not entry["phonetics"].get("uk"):
                entry["phonetics"]["uk"] = _wrap_phonetic(phonetic_text)
            if not entry["phonetics"].get("us"):
                entry["phonetics"]["us"] = _wrap_phonetic(phonetic_text)

        online_examples: list[dict[str, str]] = []
        for meaning in online.get("meanings", []) or []:
            if not isinstance(meaning, dict):
                continue
            for definition in meaning.get("definitions", []) or []:
                if not isinstance(definition, dict):
                    continue
                example = str(definition.get("example") or "").strip()
                if example:
                    online_examples.append({"en": example, "zh": ""})
                if len(online_examples) >= 2:
                    break
            if len(online_examples) >= 2:
                break
        if online_examples and (not entry.get("examples") or entry.get("auto", {}).get("examples")):
            entry["examples"] = online_examples
            entry["auto"]["examples"] = False

        first_def = (entry.get("meanings") or [{}])[0].get("def", "")
        if not entry.get("meanings") or first_def.startswith("暂无"):
            online_meanings: list[dict[str, str]] = []
            for meaning in online.get("meanings", []) or []:
                if not isinstance(meaning, dict):
                    continue
                definition = ""
                for item in meaning.get("definitions", []) or []:
                    if isinstance(item, dict) and item.get("definition"):
                        definition = str(item["definition"])
                        break
                if definition:
                    online_meanings.append(
                        {
                            "pos": str(meaning.get("partOfSpeech") or "—") + ".",
                            "def": definition,
                        }
                    )
                if len(online_meanings) >= 3:
                    break
            if online_meanings:
                entry["meanings"] = online_meanings
                entry["source"] = "在线词典（Wiktionary）"
                entry["sourceKey"] = "online"

    phrases = _online_collocations(word)
    if phrases and (not entry.get("phrases") or entry.get("auto", {}).get("phrases")):
        entry["phrases"] = phrases
        entry["auto"]["phrases"] = True
    return entry


def lookup_dictionary(raw_word: str) -> dict[str, Any]:
    word = normalize_lookup_word(raw_word)
    if not word or len(word) > 64:
        raise ApiError(HTTPStatus.BAD_REQUEST, "请输入有效的英文单词")

    key = sha256_hex(word)[:24]
    cache_file = DICT_CACHE_DIR / f"{key}.json"
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("word") == word:
                cached["cached"] = True
                return cached
        except (OSError, ValueError):
            pass

    if word in CURATED_DICTIONARY:
        entry = json.loads(json.dumps(CURATED_DICTIONARY[word], ensure_ascii=False))
        entry.setdefault("word", word)
        entry.setdefault("source", "精选词卡")
        entry.setdefault("sourceKey", "curated")
        entry.setdefault("auto", {"phrases": False, "examples": False})
    elif word in LEXICON:
        entry = _entry_from_lexicon(word, LEXICON[word])
    else:
        # 尝试常见词形：复数/过去式等简单回退
        candidates = []
        if word.endswith("ies"):
            candidates.append(word[:-3] + "y")
        if word.endswith("es"):
            candidates.append(word[:-2])
        if word.endswith("s"):
            candidates.append(word[:-1])
        if word.endswith("ed"):
            candidates.append(word[:-2])
            candidates.append(word[:-1])
        if word.endswith("ing"):
            candidates.append(word[:-3])
            candidates.append(word[:-3] + "e")
        found = next((c for c in candidates if c in LEXICON or c in CURATED_DICTIONARY), None)
        if found:
            entry = (
                json.loads(json.dumps(CURATED_DICTIONARY[found], ensure_ascii=False))
                if found in CURATED_DICTIONARY
                else _entry_from_lexicon(found, LEXICON[found])
            )
            entry["word"] = found
            entry["matchedForm"] = word
        else:
            entry = {
                "word": word,
                "phonetics": {"uk": "", "us": ""},
                "meanings": [{"pos": "—", "def": "暂无本地释义，正在尝试在线词典…"}],
                "phrases": _fallback_phrases(word, ""),
                "examples": _fallback_examples(word, ""),
                "forms": "",
                "source": "在线词典",
                "sourceKey": "online",
                "auto": {"phrases": True, "examples": True},
            }

    curated_complete = (
        entry.get("sourceKey") == "curated"
        and entry.get("phonetics", {}).get("uk")
        and entry.get("phonetics", {}).get("us")
        and entry.get("meanings")
        and entry.get("phrases")
        and entry.get("examples")
    )
    if not curated_complete:
        entry = _enrich_with_online(entry, word)
    entry["cached"] = False

    try:
        cache_file.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return entry


# ---------------------------------------------------------------------------
# 缓存统计
# ---------------------------------------------------------------------------


def cache_stats() -> dict[str, Any]:
    files = [p for p in AUDIO_CACHE_DIR.glob("*") if p.is_file()]
    total = 0
    for path in files:
        try:
            total += path.stat().st_size
        except OSError:
            pass
    dict_files = [p for p in DICT_CACHE_DIR.glob("*.json") if p.is_file()]
    return {
        "audioFiles": len(files),
        "audioBytes": total,
        "audioHuman": human_bytes(total),
        "dictionaryFiles": len(dict_files),
    }


def provider_status() -> dict[str, Any]:
    if isinstance(PROVIDER, TencentTTS):
        label = "腾讯云 TTS" if PROVIDER.configured else "腾讯云 TTS（未配置）"
        configured = PROVIDER.configured
        mode = "tencent"
    else:
        label = "浏览器语音（演示模式）"
        configured = True
        mode = "browser"
    return {
        "provider": mode,
        "label": label,
        "configured": configured,
        "ttsProviderEnv": TTS_PROVIDER,
        "voices": {
            "uk": {
                **VOICE_META["uk"],
                "display": f"英式 · {VOICE_META['uk']['voiceName']}",
            },
            "us": {
                **VOICE_META["us"],
                "display": f"美式 · {VOICE_META['us']['voiceName']}",
            },
        },
        "cache": cache_stats(),
        "cors": {
            "allowOrigin": CORS_ALLOW_ORIGIN,
            "publicBaseUrl": PUBLIC_BASE_URL or None,
        },
        "limits": {"maxChars": MAX_TEXT_CHARS, "maxSegmentChars": MAX_SEGMENT_CHARS},
        "dictionary": {
            "curatedEntries": len(CURATED_DICTIONARY),
            "lexiconEntries": len(LEXICON),
            "online": ONLINE_DICTIONARY,
        },
    }


# ---------------------------------------------------------------------------
# HTTP 服务
# ---------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server_version = "EchoRead/1.0"
    protocol_version = "HTTP/1.1"

    # ---- 基础响应 ----
    def handle_one_request(self) -> None:
        try:
            super().handle_one_request()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            # 浏览器切换音频 / 关闭页面时会主动断开，属正常现象
            self.close_connection = True

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(
            f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}\n"
        )

    def _send_cors_headers(self) -> None:
        # 默认允许任意来源；也可通过 CORS_ALLOW_ORIGIN 配置多个具体来源。
        request_origin = (self.headers.get("Origin") or "").strip().rstrip("/")
        allow_origin = ""
        if "*" in CORS_ALLOW_ORIGINS:
            allow_origin = "*"
        elif request_origin and request_origin in CORS_ALLOW_ORIGINS:
            allow_origin = request_origin
        elif not request_origin and len(CORS_ALLOW_ORIGINS) == 1:
            # 非浏览器请求（curl 等）不依赖 CORS；保持可观测性
            allow_origin = CORS_ALLOW_ORIGINS[0]

        if allow_origin:
            self.send_header("Access-Control-Allow-Origin", allow_origin)
        if "*" not in CORS_ALLOW_ORIGINS:
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Range, If-Range")
        self.send_header("Access-Control-Expose-Headers", "Content-Range, Content-Length, Accept-Ranges")
        self.send_header("Access-Control-Max-Age", "86400")

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str = "application/octet-stream",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; "
            "font-src 'self' data:; base-uri 'none'; form-action 'self'",
        )
        self._send_cors_headers()
        if headers:
            for key, value in headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status: int, payload: Any) -> None:
        self._send(
            status,
            json_bytes(payload),
            "application/json; charset=utf-8",
            {"Cache-Control": "no-store"},
        )

    def _error(self, exc: ApiError) -> None:
        payload = {"error": exc.message}
        if exc.detail:
            payload["detail"] = exc.detail
        self._json(exc.status, payload)

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST, "无效的请求长度")
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "请求体过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(HTTPStatus.BAD_REQUEST, "请求体必须是合法 JSON")
        if not isinstance(data, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "请求体必须是 JSON 对象")
        return data

    def _serve_file(self, path: Path, cache_control: str = "no-cache", range_ok: bool = False) -> None:
        if not path.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"error": "文件不存在"})
            return
        try:
            size = path.stat().st_size
        except OSError:
            self._json(HTTPStatus.NOT_FOUND, {"error": "文件不可读"})
            return

        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".mp3":
            ctype = "audio/mpeg"
        elif path.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif path.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif path.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif path.suffix == ".json":
            ctype = "application/json; charset=utf-8"
        elif path.suffix == ".svg":
            ctype = "image/svg+xml"

        start = 0
        end = size - 1
        status = HTTPStatus.OK
        range_header = self.headers.get("Range") if range_ok else None
        if range_header:
            match = re.match(r"bytes=(\d*)-(\d*)$", range_header.strip())
            if match:
                if not match.group(1) and match.group(2):
                    # bytes=-500：最后 500 字节
                    suffix = max(0, int(match.group(2)))
                    start = max(0, size - suffix)
                    end = size - 1
                else:
                    if match.group(1):
                        start = int(match.group(1))
                    if match.group(2):
                        end = int(match.group(2))
                if start > end or start >= size:
                    self._send(
                        HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE,
                        b"",
                        "text/plain; charset=utf-8",
                        {"Content-Range": f"bytes */{size}"},
                    )
                    return
                end = min(end, size - 1)
                status = HTTPStatus.PARTIAL_CONTENT
            else:
                start, end = 0, size - 1

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes" if range_ok else "none")
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self._send_cors_headers()
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with path.open("rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ---- 路由 ----
    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Allow", "GET, POST, HEAD, OPTIONS")
        self.send_header("Content-Length", "0")
        self._send_cors_headers()
        self.end_headers()

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        try:
            if path == "/api/health":
                self._json(HTTPStatus.OK, {"ok": True, **provider_status()})
                return
            if path == "/api/cache/stats":
                self._json(HTTPStatus.OK, cache_stats())
                return
            if path == "/api/dictionary":
                query = urllib.parse.parse_qs(parsed.query)
                word = (query.get("word") or [""])[0]
                if not word:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "缺少 word 参数")
                self._json(HTTPStatus.OK, lookup_dictionary(word))
                return
            if path.startswith("/audio/"):
                name = path[len("/audio/") :]
                if not re.fullmatch(r"[a-f0-9]{64}\.(mp3|wav|pcm)", name):
                    self._json(HTTPStatus.NOT_FOUND, {"error": "音频不存在"})
                    return
                self._serve_file(
                    AUDIO_CACHE_DIR / name,
                    cache_control="public, max-age=31536000, immutable",
                    range_ok=True,
                )
                return
            if path == "/" or path == "/index.html":
                self._serve_file(APP_DIR / "index.html", "no-cache")
                return
            if path == "/favicon.ico":
                self._serve_file(APP_DIR / "favicon.svg", "public, max-age=86400")
                return
            if path.startswith("/assets/"):
                rel = path[len("/assets/") :]
                target = (APP_DIR / "assets" / rel).resolve()
                if APP_DIR.resolve() not in target.parents:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "文件不存在"})
                    return
                self._serve_file(target, "public, max-age=3600")
                return
            if path.startswith("/app/"):
                rel = path[len("/app/") :]
                target = (APP_DIR / rel).resolve()
                if APP_DIR.resolve() not in target.parents:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "文件不存在"})
                    return
                self._serve_file(target, "no-cache")
                return
            if path.startswith("/docs/"):
                rel = path[len("/docs/") :]
                target = (DOCS_DIR / rel).resolve()
                if DOCS_DIR.resolve() not in target.parents:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "文件不存在"})
                    return
                self._serve_file(target, "public, max-age=3600")
                return
            # 兼容直接访问 /styles.css、/app.js
            if path in {"/styles.css", "/app.js", "/favicon.svg"}:
                self._serve_file(APP_DIR / path.lstrip("/"), "no-cache")
                return
            self._json(HTTPStatus.NOT_FOUND, {"error": "页面不存在"})
        except ApiError as exc:
            self._error(exc)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] GET {path}: {exc}", flush=True)
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "服务器内部错误"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            if path == "/api/split":
                data = self._read_json()
                text = str(data.get("text") or "")
                if not text.strip():
                    raise ApiError(HTTPStatus.BAD_REQUEST, "请输入英文文本")
                if len(text) > MAX_TEXT_CHARS:
                    raise ApiError(
                        HTTPStatus.BAD_REQUEST,
                        f"文本过长，最多 {MAX_TEXT_CHARS} 个字符",
                    )
                if not re.search(r"[A-Za-z]", text):
                    raise ApiError(HTTPStatus.BAD_REQUEST, "请至少输入一个英文单词")
                segments = split_text(text)
                self._json(HTTPStatus.OK, {"segments": segments, "count": len(segments)})
                return

            if path == "/api/tts":
                data = self._read_json()
                text = str(data.get("text") or "").strip()
                accent = str(data.get("accent") or "uk").lower()
                if not text:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "请输入要朗读的英文文本")
                if len(text) > MAX_TEXT_CHARS:
                    raise ApiError(
                        HTTPStatus.BAD_REQUEST,
                        f"文本过长，最多 {MAX_TEXT_CHARS} 个字符",
                    )
                if not re.search(r"[A-Za-z]", text):
                    raise ApiError(HTTPStatus.BAD_REQUEST, "请至少输入一个英文单词")
                if accent not in {"uk", "us"}:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "accent 只能是 uk 或 us")

                segments = split_text(text)
                if not segments:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "没有可朗读的句子")
                if len(segments) > 200:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "句子过多，请缩短文本")

                if isinstance(PROVIDER, TencentTTS) and not PROVIDER.configured:
                    raise ApiError(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        "尚未配置腾讯云 TTS 密钥",
                        "请复制 .env.example 为 .env，填入 TENCENT_SECRET_ID / TENCENT_SECRET_KEY 后重启服务。",
                    )

                cached_count = 0
                generated_count = 0
                for seg in segments:
                    if isinstance(PROVIDER, TencentTTS):
                        file_path, cached = synthesize_cached(seg["text"], accent)
                        seg["url"] = public_audio_url(file_path.name)
                        seg["cached"] = cached
                        cached_count += int(cached)
                        generated_count += int(not cached)
                    else:
                        seg["url"] = None
                        seg["cached"] = False
                    seg["accent"] = accent
                result = {
                    "segments": segments,
                    "provider": "tencent" if isinstance(PROVIDER, TencentTTS) else "browser",
                    "accent": accent,
                    "voice": {
                        **VOICE_META[accent],
                        "display": (
                            f"{VOICE_META[accent]['label']} · {VOICE_META[accent]['voiceName']}"
                            if isinstance(PROVIDER, TencentTTS)
                            else VOICE_META[accent]["englishLabel"]
                        ),
                    },
                    "stats": {
                        "segments": len(segments),
                        "cached": cached_count,
                        "generated": generated_count,
                        "chars": sum(s["chars"] for s in segments),
                    },
                }
                self._json(HTTPStatus.OK, result)
                return

            if path == "/api/tts/word":
                data = self._read_json()
                word = normalize_lookup_word(str(data.get("word") or ""))
                accent = str(data.get("accent") or "uk").lower()
                if not word or not re.fullmatch(r"[a-z][a-z'\-]{0,63}", word):
                    raise ApiError(HTTPStatus.BAD_REQUEST, "请输入有效的英文单词")
                if accent not in {"uk", "us"}:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "accent 只能是 uk 或 us")
                if len(word) > 64:
                    raise ApiError(HTTPStatus.BAD_REQUEST, "单词过长")

                if isinstance(PROVIDER, TencentTTS):
                    if not PROVIDER.configured:
                        raise ApiError(
                            HTTPStatus.SERVICE_UNAVAILABLE,
                            "尚未配置腾讯云 TTS 密钥",
                        )
                    file_path, cached = synthesize_cached(word, accent)
                    self._json(
                        HTTPStatus.OK,
                        {
                            "word": word,
                            "accent": accent,
                            "url": public_audio_url(file_path.name),
                            "cached": cached,
                            "provider": "tencent",
                        },
                    )
                else:
                    self._json(
                        HTTPStatus.OK,
                        {
                            "word": word,
                            "accent": accent,
                            "url": None,
                            "cached": False,
                            "provider": "browser",
                        },
                    )
                return

            raise ApiError(HTTPStatus.NOT_FOUND, "接口不存在")
        except ApiError as exc:
            self._error(exc)
        except TTSError as exc:
            self._json(
                HTTPStatus.BAD_GATEWAY,
                {
                    "error": "语音合成失败",
                    "detail": str(exc),
                },
            )
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] POST {path}: {exc}", flush=True)
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "服务器内部错误"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def print_banner() -> None:
    print()
    print("  +----------------------------------------------------+")
    print("  |  EchoRead - English Reading Studio                 |")
    print("  +----------------------------------------------------+")
    print(f"  Local URL   http://{HOST}:{PORT}")
    if isinstance(PROVIDER, TencentTTS):
        if PROVIDER.configured:
            print(f"  TTS mode    Tencent Cloud TTS (UK {TENCENT_VOICE_UK} / US {TENCENT_VOICE_US})")
        else:
            print("  TTS mode    Tencent Cloud (keys missing; /api/tts will explain)")
    else:
        print("  TTS mode    Browser speech demo (set Tencent keys to switch)")
    print(f"  Dictionary  {len(CURATED_DICTIONARY)} curated + {len(LEXICON)} common words")
    print(f"  Audio cache {AUDIO_CACHE_DIR}")
    print("  Stop        Ctrl + C")
    print()


def main() -> None:
    if PORT < 1 or PORT > 65535:
        print("PORT 必须在 1-65535 之间", file=sys.stderr)
        sys.exit(2)
    print_banner()
    httpd = Server((HOST, PORT), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  正在关闭服务…")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
