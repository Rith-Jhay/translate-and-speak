import pytest
import requests
from deep_translator.exceptions import TooManyRequests, TranslationNotFound

import translation
from translation import Google, MyMemory, ServiceError, Translator, parse_srt, split_text, translate_srt

SRT = "1\r\n00:00:01,000 --> 00:00:02,500\r\nhello\r\nthere\r\n\r\n2\r\n00:00:03,000 --> 00:00:04,000\r\nbye\r\n"


class Shout:
    """Stands in for a web service, so the tests need no internet."""

    name = "Shout"

    def __init__(self, source, target):
        self.calls = []

    def piece_limit(self, text):
        return 100

    def translate(self, text):
        self.calls.append(text)
        return text.upper()


class Broken(Shout):
    name = "Broken"

    def translate(self, text):
        raise TooManyRequests()


class Reply:
    def __init__(self, data, status_code=200):
        self.data, self.status_code = data, status_code

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError()


@pytest.mark.parametrize("text", ["", "short", "One. Two! Three? " * 50, "line\n\nline\n" * 60, "x" * 999])
def test_split_text_loses_nothing(text):
    pieces = split_text(text, 100)
    assert "".join(pieces) == text and all(0 < len(p) <= 100 for p in pieces)


def test_split_text_prefers_sentence_ends():
    assert split_text("First one. Second one is longer", 20)[0] == "First one. "


def test_translate_keeps_spacing_around_long_text():
    translator, text = Translator("es", services=[Shout]), "  hello world.\n\n" * 60
    assert translator.translate(text) == text.upper()
    assert max(map(len, translator.service.calls)) <= 100


def test_second_service_is_used_and_kept_when_the_first_fails():
    translator = Translator("es", services=[Broken, Shout])
    assert translator.translate("hi") == "HI" and translator.service.name == "Shout"
    assert translator.translate("again") == "AGAIN" and translator.service.calls == ["hi", "again"]


def test_every_reason_is_reported_when_nothing_works():
    with pytest.raises(ServiceError, match="(?s)Broken: it is limiting.*MyMemory: .*choose one under From"):
        Translator("es", "auto", [Broken, MyMemory]).translate("hi")


def test_google_page_without_a_translation(monkeypatch):
    def missing(self, text):
        raise TranslationNotFound(text)

    monkeypatch.setattr(translation.GoogleTranslator, "translate", missing)
    assert Google("en", "es").translate("123") == "123"
    with pytest.raises(ServiceError):
        Google("en", "es").translate("hello")


def test_mymemory_request_and_reply(monkeypatch):
    sent = {}

    def get(url, params, timeout):
        sent.update(params)
        return Reply({"responseData": {"translatedText": "l&#39;eau"}, "responseStatus": 200})

    monkeypatch.setattr(requests, "get", get)
    assert MyMemory("en", "iw").translate("water") == "l'eau"
    assert sent == {"q": "water", "langpair": "en|he"}


@pytest.mark.parametrize("reply", [
    Reply({}, 429),
    Reply({"responseData": {"translatedText": "INVALID"}, "responseStatus": "403", "responseDetails": "BAD PAIR"}),
    Reply({"responseData": {"translatedText": "MYMEMORY WARNING: LIMIT"}, "responseStatus": 200})])
def test_mymemory_errors_are_never_shown_as_translations(monkeypatch, reply):
    monkeypatch.setattr(requests, "get", lambda *a, **k: reply)
    with pytest.raises(ServiceError):
        MyMemory("en", "es").translate("hi")


@pytest.mark.parametrize("text", ["word " * 400, "வணக்கம் " * 200, "😀 " * 300])
def test_mymemory_pieces_stay_under_500_bytes(text):
    limit = MyMemory("en", "es").piece_limit(text)
    assert all(len(p.encode()) <= 500 for p in split_text(text, limit))


def test_subtitles_keep_their_timing():
    seen = []
    out = translate_srt(SRT, Translator("es", services=[Shout]), seen.append)
    assert parse_srt(out) == [("00:00:01,000 --> 00:00:02,500", "HELLO\nTHERE"), ("00:00:03,000 --> 00:00:04,000", "BYE")]
    assert seen == [0.5, 1.0]


def test_not_a_subtitle_file():
    with pytest.raises(ValueError):
        parse_srt("just some text")
