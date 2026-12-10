"""Streamlit demo: chat with a microphone, using the REAL server (/chat and /transcribe).

1. Start the server:   uvicorn app.api:app
2. In another terminal:   streamlit run demo_voice.py
Optional: set CHATBOT_SERVER if the server is somewhere else (default http://127.0.0.1:8000).

How it works: the customer ticks the consent box, records a message, the text appears in the message box,
the customer checks and edits it, and presses Send. Nothing is sent automatically.
"""
import hashlib
import os

import httpx
import streamlit as st

SERVER = os.getenv("CHATBOT_SERVER", "http://127.0.0.1:8000")
GREETING = "Hello! Ask me a question or tell me which service you need. You can type or use the microphone."

st.set_page_config(page_title="HomeSewa Assistant", page_icon="🛠️")
ss = st.session_state
ss.setdefault("messages", [{"role": "assistant", "content": GREETING}])
ss.setdefault("session_id", None)
ss.setdefault("draft", "")
ss.setdefault("check", False)
ss.setdefault("notice", "")
ss.setdefault("last_audio", "")
ss.setdefault("mic_n", 0)                     # changing the recorder's key clears its recording


def send() -> None:
    """Runs when Send is pressed: sends the message box to /chat and shows the reply."""
    message = ss.draft.strip()
    if not message:
        return
    ss.messages.append({"role": "user", "content": message})
    try:
        r = httpx.post(f"{SERVER}/chat", json={"message": message, "session_id": ss.session_id}, timeout=60)
        if r.status_code == 429:
            ss.messages.append({"role": "assistant", "content": "You are sending messages too fast. Please wait a moment."})
        elif r.status_code != 200:
            ss.messages.append({"role": "assistant", "content": "Something went wrong. Please try again."})
        else:
            data = r.json()
            ss.session_id = data["session_id"]
            entry = {"role": "assistant", "content": data["answer"]}
            if data.get("state") == "ready" and data.get("prefill"):
                entry["form"] = data["prefill"]
            ss.messages.append(entry)
    except httpx.HTTPError:
        ss.messages.append({"role": "assistant", "content": "I could not reach the server. Is it running?"})
    ss.draft, ss.check, ss.notice = "", False, ""
    ss.mic_n += 1                               # clears the recording


def new_chat() -> None:
    if ss.session_id:
        try:
            httpx.delete(f"{SERVER}/sessions/{ss.session_id}", timeout=10)
        except httpx.HTTPError:
            pass
    ss.messages, ss.session_id = [{"role": "assistant", "content": GREETING}], None
    ss.draft, ss.check, ss.notice, ss.last_audio = "", False, "", ""
    ss.mic_n += 1


def transcribe(audio_bytes: bytes, content_type: str) -> None:
    """Sends a recording to /transcribe and puts the text in the message box."""
    try:
        r = httpx.post(f"{SERVER}/transcribe?consent=true", content=audio_bytes,
                       headers={"Content-Type": content_type or "audio/wav"}, timeout=180)
    except httpx.HTTPError:
        ss.notice = "Could not reach the server. Please type your message."
        return
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code == 429:
        ss.notice = "Too many voice messages. Wait a minute or type."
    elif r.status_code == 503:
        ss.notice = "The voice service is busy. Try again in a few seconds, or type."
    elif r.status_code == 413:
        ss.notice = "That recording is too long. Keep it under 30 seconds."
    elif r.status_code == 422:
        ss.notice = "I could not read that recording. Try again or type."
    elif r.status_code != 200:
        ss.notice = "Voice input failed. Please type your message."
    elif not data.get("heard_speech"):
        ss.notice = "I could not hear anything. Try again or type."
    else:
        ss.draft = data["text"]                  # set before the message box is drawn below
        ss.check = bool(data.get("check_text"))
        ss.notice = ""


# ---------- page ----------
st.title("HomeSewa Assistant")
with st.sidebar:
    st.write("**Voice input**")
    consent = st.checkbox("I agree that my voice is sent to the server to be turned into text. It is not saved.")
    st.button("New chat", on_click=new_chat)
    st.caption(f"Server: {SERVER}")

for m in ss.messages:
    with st.chat_message(m["role"]):
        st.write(m["content"])
        if m.get("form"):
            st.info("Booking details ready for the form:\n\n" + "\n".join(f"- **{k}**: {v}" for k, v in m["form"].items() if v))

st.divider()
audio = st.audio_input("Press the microphone, speak, then press stop", key=f"mic{ss.mic_n}")
if audio is not None:
    data = audio.getvalue()
    fingerprint = hashlib.md5(data).hexdigest()
    if fingerprint != ss.last_audio:             # every click reruns the script; transcribe each recording once
        if not consent:
            ss.notice = "Please tick the voice consent box in the sidebar first."
        else:
            ss.last_audio = fingerprint
            with st.spinner("Turning your voice into text..."):
                transcribe(data, audio.type)

if ss.notice:
    st.warning(ss.notice)
if ss.check and ss.draft:
    st.warning("Please check this text before sending.")
st.text_area("Your message (check it, edit it, then press Send)", key="draft", max_chars=500)
st.button("Send", type="primary", on_click=send)