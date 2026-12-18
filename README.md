# Translate and Speak

Translate text into up to five languages at once, listen to the result, or translate a subtitle file without touching its timings.

## What it does

- Translates between more than 130 languages, with automatic detection.
- Reads translations aloud in the languages Google's speech service supports, and saves them as MP3.
- Translates `.srt` subtitles and keeps every timing line as it was.
- Displays right-to-left languages such as Arabic and Urdu correctly.

## How it works

- **If Google refuses a request**, the app switches to [MyMemory](https://mymemory.translated.net/doc/spec.php) and says so. If both fail, it explains why.
- **Long text** is split at line breaks, then sentences, then spaces, to stay under each service's request limit. The tests check that no character is lost.
- **Audio** is created in memory. The earlier versions saved it to one shared file, so two people using the app together could hear each other's text.
- **Repeat requests** are cached, so the service isn't called twice for the same text.

This project combines and replaces my two earlier translator apps from 2024.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Run the tests with `python -m pytest`. They need no internet connection.

## Limitations

- It uses Google's public web service through [deep-translator](https://github.com/nidhaloff/deep-translator) and [gTTS](https://github.com/pndurette/gTTS). That needs no key, but Google can refuse requests at any time.
- The backup, MyMemory, can't detect languages and has a daily limit on free use.
- Text is sent to Google or MyMemory, so it isn't suitable for private documents.
- Subtitles are translated one caption at a time, so a sentence spread over two captions may read awkwardly.
