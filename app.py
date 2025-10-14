# Physician Interview Summarizer — Clean Version (Freeform Narrative)
# --------------------------------------------------------------------
# Streamlit app: upload a transcript or audio/video file, get one clear narrative summary.
# Sidebar simplified: only Country, Specialty, and Summary Length.
# Model and temperature are fixed internally for consistent output.
# --------------------------------------------------------------------

import os
import re
import tempfile
from typing import Tuple
import streamlit as st
from dotenv import load_dotenv
load_dotenv()


# ---------- PAGE CONFIG ----------
st.set_page_config(page_title="Physician Interview Summarizer", layout="centered")
st.title("🩺 Physician Interview Summarizer — Freeform Narrative")

# ---------- SIDEBAR ----------
with st.sidebar:
    st.header("Interview Settings")
    country = st.selectbox("Country", ["US", "China", "Germany", "Other"], index=0)
    specialty = st.selectbox("Specialty", ["Neurologist", "PCP", "Hospitalist", "Other"], index=0)
    length_mode = st.selectbox(
        "Summary Length",
        ["Short (~150 words)", "Standard (~250 words)", "Long (~450 words)"],
        index=1,
    )

st.markdown(
    "Upload a **transcript** (.txt/.docx/.srt/.vtt) **or** an **audio/video** file (.mp3/.m4a/.wav/.mp4). "
    "The app will transcribe audio if needed and return a single clean narrative summary."
)

file = st.file_uploader(
    "Upload interview file",
    type=["txt", "docx", "srt", "vtt", "mp3", "m4a", "wav", "mp4"],
    accept_multiple_files=False,
)

run = st.button("Generate Summary", type="primary")

# ---------- MODEL CLIENT ----------
def _client():
    try:
        from openai import OpenAI
    except Exception as e:
        st.error("OpenAI SDK not installed. Run `pip install -r requirements.txt`.\n" + str(e))
        st.stop()
    return OpenAI()

# ---------- HELPERS ----------
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".mp4"}
TEXT_EXTS = {".txt", ".docx", ".srt", ".vtt"}

def _save_upload_to_tmp(upload) -> str:
    suffix = os.path.splitext(upload.name)[1].lower()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(upload.read())
        return tmp.name

def _read_text(path: str) -> str:
    if path.endswith(".docx"):
        import docx
        doc = docx.Document(path)
        return "\n".join(p.text for p in doc.paragraphs)
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()

def _looks_like_timecode(line: str) -> bool:
    return bool(re.search(r"\b\d{1,2}:\d{2}(:\d{2})?(,\d{3})?\b", line))

def _clean_transcript(text: str) -> str:
    lines = text.splitlines()
    kept = []
    for ln in lines:
        ln_strip = ln.strip()
        if not ln_strip:
            continue
        if ln_strip.isdigit():
            continue
        if _looks_like_timecode(ln_strip):
            continue
        kept.append(ln_strip)
    text = " ".join(kept)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def _transcribe_if_needed(path: str) -> Tuple[str, str]:
    ext = os.path.splitext(path)[1].lower()
    client = _client()
    if ext in TEXT_EXTS:
        return _clean_transcript(_read_text(path)), "transcript"
    elif ext in AUDIO_EXTS:
        with open(path, "rb") as f:
            tr = client.audio.transcriptions.create(model="whisper-1", file=f, response_format="text")
        return _clean_transcript(tr), "asr"
    else:
        raise ValueError(f"Unsupported file type: {ext}")

def _target_word_range(mode: str) -> Tuple[int, int]:
    if mode.startswith("Short"):
        return 120, 200
    if mode.startswith("Long"):
        return 400, 500
    return 200, 300

def _summarize(text: str, *, country: str, specialty: str, mode: str) -> str:
    lo, hi = _target_word_range(mode)
    system_prompt = (
        "You are an expert interviewer’s note-taker. Summarize the conversation into a concise, "
        "natural-language narrative that faithfully captures the flow and key points, without imposing "
        "categories or bullet lists. Maintain a neutral, analytical tone. Avoid copying questions verbatim. "
        "Do not fabricate information. Return only the summary text."
    )
    task_prompt = (
        f"Context: Specialty={specialty}; Country={country}.\n"
        f"Write a freeform narrative summary of the following conversation in ~{lo}-{hi} words. "
        "Prioritize clarity, accuracy, and coherence. If there are contradictions or caveats, reflect them briefly.\n\n"
        f"TRANSCRIPT:\n{text}"
    )
    client = _client()
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.2,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": task_prompt},
        ],
    )
    return resp.choices[0].message.content.strip()

# ---------- MAIN ----------
if run:
    if not file:
        st.warning("Please upload a transcript or audio/video file.")
        st.stop()

    if not os.getenv("OPENAI_API_KEY"):
        st.warning("Please set your OpenAI API key using `export OPENAI_API_KEY=\"sk-...\"` in your terminal.")
        st.stop()

    with st.spinner("Processing interview…"):
        try:
            tmp_path = _save_upload_to_tmp(file)
            text, mode_used = _transcribe_if_needed(tmp_path)
            if len(text) < 40:
                st.error("Transcript too short or unreadable. Please check the file.")
                st.stop()
            summary = _summarize(
                text,
                country=country,
                specialty=specialty,
                mode=length_mode,
            )
        except Exception as e:
            st.error(f"Error: {e}")
            st.stop()

    st.subheader("Summary")
    st.text_area("", summary, height=260)
    st.caption("Tip: Select all (Cmd/Ctrl + A) then copy (Cmd/Ctrl + C) to paste into your Excel.")

# ---------- REQUIREMENTS WRITER (for Streamlit Cloud convenience) ----------
RREQ_TXT = """\
streamlit
openai>=1.0.0
python-docx
python-dotenv
"""

try:
    with open("requirements.txt", "w", encoding="utf-8") as f:
        f.write(REQ_TXT)
except Exception:
    pass
