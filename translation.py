"""Translate text and subtitles, and read translations aloud."""
import io
import re
from html import unescape

import requests
from deep_translator import GoogleTranslator
from deep_translator.constants import GOOGLE_LANGUAGES_TO_CODES
from deep_translator.exceptions import NotValidPayload, TooManyRequests, TranslationNotFound
from gtts import gTTS
from gtts.lang import tts_langs

LANGUAGES = {name.title(): code for name, code in sorted(GOOGLE_LANGUAGES_TO_CODES.items())}
SPEAKABLE = set(tts_langs())
RIGHT_TO_LEFT = {"ar", "iw", "fa", "ur", "yi", "ps", "sd", "ug", "dv", "ckb"}
MAX_CHARS = 4500  # Google rejects requests over 5,000 characters


def split_text(text, limit=MAX_CHARS):
    """Split text into pieces under the limit, at the best break available.

    Joining the pieces always gives back the original text exactly.
    """
    pieces = []
    while len(text) > limit:
        window = text[:limit]
        for pattern in (r"\n", r"[.!?。！？؟।]\s*", r"\s"):
            breaks = [m.end() for m in re.finditer(pattern, window)]
            if breaks:
                cut = breaks[-1]
                break
        else:
            cut = limit
        pieces.append(text[:cut])
        text = text[cut:]
    return pieces + [text] if text else pieces


class ServiceError(Exception):
    """A translation service failed. The message is written for the user."""


def explain(problem):
    """Say in plain words why a web request failed."""
    if isinstance(problem, ServiceError):
        return str(problem)
    if isinstance(problem, TooManyRequests):
        return "it is limiting requests from your network for now"
    if isinstance(problem, requests.exceptions.SSLError):
        return "the secure connection was blocked, often by antivirus or a work or university network"
    if isinstance(problem, requests.exceptions.ConnectionError):
        return "the app could not connect, so check your internet connection, VPN or firewall"
    if isinstance(problem, requests.exceptions.Timeout):
        return "it took too long to answer"
    return f"it refused the request ({type(problem).__name__})"


class Google:
    """Google's public web page. Detects languages, but can refuse requests."""

    name = "Google"
    limit = MAX_CHARS

    def __init__(self, source, target):
        self.client = GoogleTranslator(source=source, target=target)

    def piece_limit(self, text):
        return self.limit

    def translate(self, text):
        try:
            return self.client.translate(text) or text
        except (TranslationNotFound, NotValidPayload):
            if any(c.isalpha() for c in text):
                raise ServiceError("it sent back a page with no translation") from None
            return text  # numbers and symbols have nothing to translate


class MyMemory:
    """Documented free service, used when Google fails. Allows 500 bytes a request."""

    name = "MyMemory"
    url = "https://api.mymemory.translated.net/get"
    codes = {"iw": "he", "jw": "jv"}  # Google still uses two outdated codes

    def __init__(self, source, target):
        if source == "auto":
            raise ServiceError("it can't detect languages, so choose one under From")
        self.pair = "|".join(self.codes.get(c, c) for c in (source, target))

    def piece_limit(self, text):
        return 480 // max((len(c.encode()) for c in text), default=1)

    def translate(self, text):
        response = requests.get(self.url, params={"q": text, "langpair": self.pair}, timeout=15)
        if response.status_code == 429:
            raise ServiceError("today's free limit has been used up")
        response.raise_for_status()
        answer = response.json()
        result = (answer.get("responseData") or {}).get("translatedText")
        if str(answer.get("responseStatus")) != "200" or not result or "MYMEMORY WARNING" in result:
            detail = answer.get("responseDetails") or result or "no reason given"
            raise ServiceError(f"it said: {str(detail)[:150]}")
        return unescape(result)


class Translator:
    """Tries each service in turn, and stays with the first one that works."""

    def __init__(self, target, source="auto", services=(Google, MyMemory)):
        self.source, self.target = source, target
        self.waiting, self.service = list(services), None

    def translate(self, text):
        """Translate text of any length, keeping the spacing between pieces."""
        failures = []
        while self.waiting:
            kind = self.waiting[0]
            try:
                if type(self.service) is not kind:
                    self.service = kind(self.source, self.target)
                return self._with_service(text)
            except Exception as problem:
                failures.append(f"{kind.name}: {explain(problem)}.")
                self.waiting.pop(0)
        raise ServiceError("\n\n".join(failures) or "No translation service is available.")

    def _with_service(self, text):
        out = []
        for piece in split_text(text, self.service.piece_limit(text)):
            core = piece.strip()
            if core:
                start = piece.index(core)
                piece = piece[:start] + self.service.translate(core) + piece[start + len(core):]
            out.append(piece)
        return "".join(out)


def speak(text, language):
    """Return MP3 bytes. Kept in memory, so visitors never share a file."""
    audio = io.BytesIO()
    gTTS(text=text, lang=language).write_to_fp(audio)
    return audio.getvalue()


TIMING = re.compile(r"\d+:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d+:\d{2}:\d{2}[,.]\d{3}")


def parse_srt(text):
    """Return [(timing line, caption)] from a SubRip subtitle file."""
    cues = []
    for block in re.split(r"\n\s*\n", text.lstrip("\ufeff").replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        at = next((i for i, line in enumerate(lines) if TIMING.match(line.strip())), None)
        if at is not None:
            cues.append((lines[at].strip(), "\n".join(lines[at + 1:]).strip()))
    if not cues:
        raise ValueError("No subtitles found. The file should be in SRT format.")
    return cues


def write_srt(cues):
    return "\n\n".join(f"{i}\n{timing}\n{caption}" for i, (timing, caption) in enumerate(cues, 1)) + "\n"


def translate_srt(text, translator, progress=None):
    """Translate captions and leave every timing unchanged."""
    cues, done = parse_srt(text), []
    for i, (timing, caption) in enumerate(cues, 1):
        done.append((timing, translator.translate(caption) if caption else ""))
        if progress:
            progress(i / len(cues))
    return write_srt(done)
