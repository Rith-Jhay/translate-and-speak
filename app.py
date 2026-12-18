"""Streamlit app: translate text into several languages, hear it, and translate subtitles."""
from html import escape

import streamlit as st

from translation import LANGUAGES, RIGHT_TO_LEFT, SPEAKABLE, ServiceError, Translator, explain, speak, translate_srt

st.set_page_config(page_title="Translate and Speak", page_icon=":material/translate:")
st.html("""<style>
h1 {letter-spacing: -.02em}
.result {font-size: 1.3rem; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere}
</style>""")
PROBLEM = "This couldn't be translated."

st.title("Translate and Speak")
st.write("Translate into several languages at once, listen to the result, or translate a subtitle file.")


@st.cache_data(ttl=86400, max_entries=500, show_spinner=False)
def cached_translation(text, target, source):
    translator = Translator(target, source)
    return translator.translate(text), translator.service.name


@st.cache_data(ttl=86400, max_entries=50, show_spinner=False)
def cached_speech(text, language):
    return speak(text, language)


source_name = st.selectbox("From", ["Detect language", *LANGUAGES],
                           index=list(LANGUAGES).index("English") + 1)
source = LANGUAGES.get(source_name, "auto")
text_tab, subtitle_tab = st.tabs(["Text", "Subtitles"])

with text_tab:
    text = st.text_area("Text to translate", height=160, max_chars=20000)
    targets = st.multiselect("Into", list(LANGUAGES), default=["Spanish", "Tamil"], max_selections=5)
    if st.button("Translate", type="primary", disabled=not targets):
        if text.strip():
            st.session_state.job = (text, targets, source)
        else:
            st.session_state.pop("job", None)
            st.warning("Enter some text first.")
    if "job" in st.session_state:
        job_text, job_targets, job_source = st.session_state.job
        for name in job_targets:
            code = LANGUAGES[name]
            with st.container(border=True):
                st.markdown(f"**{name}**")
                try:
                    with st.spinner("Translating..."):
                        result, service = cached_translation(job_text, code, job_source)
                except ServiceError as problem:
                    st.error(f"{PROBLEM}\n\n{problem}")
                    continue
                direction = "rtl" if code in RIGHT_TO_LEFT else "ltr"
                st.html(f"<div class='result' lang='{code}' dir='{direction}'>{escape(result)}</div>")
                if service != "Google":
                    st.caption(f"Translated by {service}, because Google didn't answer.")
                with st.container(horizontal=True):
                    st.download_button("Save text", result, f"translation-{code}.txt", key=f"text-{code}")
                    if code not in SPEAKABLE:
                        st.caption("Speech isn't available in this language.")
                    elif st.button("Listen", key=f"listen-{code}", icon=":material/volume_up:"):
                        st.session_state[f"play-{code}"] = result
                if st.session_state.get(f"play-{code}") == result:
                    try:
                        with st.spinner("Making the audio..."):
                            audio = cached_speech(result, code)
                        st.audio(audio, format="audio/mp3")
                        st.download_button("Save audio", audio, f"translation-{code}.mp3", "audio/mpeg", key=f"mp3-{code}")
                    except Exception as problem:
                        reason = getattr(problem, "msg", None) or explain(problem)
                        st.error(f"The audio couldn't be made.\n\nGoogle speech: {reason}")

with subtitle_tab:
    upload = st.file_uploader("Subtitle file (.srt)", type="srt")
    target = st.selectbox("Into", list(LANGUAGES), index=list(LANGUAGES).index("Spanish"), key="subtitle-target")
    if st.button("Translate subtitles", type="primary", disabled=upload is None):
        bar = st.progress(0.0, text="Translating. Long films can take several minutes.")
        try:
            subtitles = upload.getvalue().decode("utf-8-sig")
            st.session_state.subtitles = (f"{upload.name.rsplit('.', 1)[0]}-{LANGUAGES[target]}.srt",
                                          translate_srt(subtitles, Translator(LANGUAGES[target], source), bar.progress))
        except UnicodeDecodeError:
            st.error("This file isn't saved as UTF-8. Re-save it as UTF-8 and try again.")
        except ValueError as problem:
            st.error(str(problem))
        except ServiceError as problem:
            st.error(f"{PROBLEM}\n\n{problem}")
        bar.empty()
    if "subtitles" in st.session_state:
        filename, content = st.session_state.subtitles
        st.download_button(f"Download {filename}", content, filename, "application/x-subrip")
        st.code(content[:1500], language=None)

st.caption("Text is sent to Google, or to MyMemory if Google fails, so don't enter anything private.")
