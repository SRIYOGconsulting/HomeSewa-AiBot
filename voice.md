# Voice input guide

Lets a customer **speak** instead of type. A mic button sits beside the chat's typing box. The browser records, the server turns the recording into text, and the text is **put in the typing box**. The customer reads it, fixes it if needed, and presses Send. **Nothing is sent automatically.**

English only. Everything runs on our own server (no paid service, no third party).

```
customer presses 🎤  ->  browser records (max 30 s)  ->  POST /transcribe  ->  text in the typing box
                                                                        customer edits  ->  Send  ->  POST /chat
```

## The endpoint

`POST /transcribe?consent=true`

| | |
|---|---|
| Body | the raw recording (the bytes of the audio file). Not a form, not JSON. |
| `Content-Type` | the recorder's `mimeType`, for example `audio/webm;codecs=opus`. |
| `consent` (query) | **must be `true`.** The page must have asked the customer first. Without it the server answers 400 and does nothing with the audio. |
| Limits | 30 seconds and 5 MB per recording; 10 requests per minute per IP address. |

Successful response (`200`):

```json
{ "text": "I need a plumber in Kalanki tomorrow morning", "heard_speech": true, "check_text": false }
```

| Field | Meaning |
|---|---|
| `text` | what was said, ready for the typing box. Empty when nothing was heard. |
| `heard_speech` | `false` when the recording was silent. Show "I could not hear anything". |
| `check_text` | `true` when the text is very short or doubtful. Highlight the box and show "Please check this text before sending". |

Errors:

| Status | Meaning | What the page should show |
|---|---|---|
| 400 | no `consent=true` | ask for consent again |
| 413 | recording too large (over 5 MB or 30 s) | "Please keep it under 30 seconds" |
| 422 | the audio could not be read | "I could not read that recording. Try again or type." |
| 429 | too many voice requests (`Retry-After: 60`) | "Too many voice messages. Wait a minute or type." |
| 503 | server is busy (`Retry-After: 5`) | "The voice service is busy. Try again or type." |
| 500 | unexpected error | "Voice input failed. Please type." |

Always let the customer **type instead**. Voice is an extra, never the only way.

## Privacy

- The customer must agree first (tick box or button text), and the page then sends `consent=true`.
- The recording is processed **in memory** and never saved to disk.
- Neither the recording nor the text is written to any log. Automated tests check this (`tests/test_voice_privacy.py`).
- The text only becomes a chat message when the customer presses Send.

## Browser requirements

- The microphone works **only on HTTPS pages** (and on `localhost` while developing). A plain `http://` website will not be allowed to record.
- Chrome and Edge record `audio/webm;codecs=opus`, which the server decodes without ffmpeg or any extra software. Safari records `audio/mp4`; this is expected to work but has **not been tested**.
- Ask for the microphone only when the customer presses the button, and handle "blocked" (message, not a crash).
- Stop the microphone tracks after recording so the browser's recording indicator goes off.

## React example

```jsx
import { useRef, useState } from "react";

const API = "https://your-server.example.com";   // the chatbot server
const MAX_SECONDS = 30;

// onText(text, needsCheck) is called with the recognised text. Put it in the typing box; do not send it.
export function useVoiceInput(onText) {
  const [state, setState] = useState("idle");     // idle | recording | processing
  const [notice, setNotice] = useState("");
  const recorder = useRef(null);
  const stream = useRef(null);
  const chunks = useRef([]);
  const timer = useRef(null);

  async function start() {
    if (!window.MediaRecorder || !navigator.mediaDevices) {
      setNotice("Voice input is not supported in this browser. Please type.");
      return;
    }
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setNotice("The microphone is blocked. Allow it in the browser, or type your message.");
      return;
    }
    recorder.current = new MediaRecorder(stream.current);
    chunks.current = [];
    recorder.current.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
    recorder.current.onstop = upload;
    recorder.current.start();
    setState("recording");
    setNotice("Recording... press the mic again to stop.");
    timer.current = setTimeout(stop, MAX_SECONDS * 1000);
  }

  function stop() {
    clearTimeout(timer.current);
    if (recorder.current?.state === "recording") recorder.current.stop();
    stream.current?.getTracks().forEach((t) => t.stop());
  }

  async function upload() {
    const blob = new Blob(chunks.current, { type: recorder.current.mimeType });
    setState("processing");
    setNotice("Turning your voice into text...");
    try {
      const r = await fetch(`${API}/transcribe?consent=true`, {
        method: "POST",
        headers: { "Content-Type": blob.type || "application/octet-stream" },
        body: blob,
      });
      const data = await r.json().catch(() => ({}));
      if (r.status === 429) setNotice("Too many voice messages. Wait a minute or type.");
      else if (r.status === 503) setNotice("The voice service is busy. Try again or type.");
      else if (r.status === 413) setNotice("That recording is too long. Keep it under 30 seconds.");
      else if (r.status === 422) setNotice("I could not read that recording. Try again or type.");
      else if (!r.ok) setNotice("Voice input failed. Please type your message.");
      else if (!data.heard_speech) setNotice("I could not hear anything. Try again or type.");
      else {
        onText(data.text, data.check_text);
        setNotice(data.check_text ? "Please check this text before sending." : "Check the text, then press Send.");
      }
    } catch {
      setNotice("Could not reach the server. Please type your message.");
    } finally {
      setState("idle");
    }
  }

  return { state, notice, toggle: () => (state === "recording" ? stop() : state === "idle" && start()) };
}
```

Use it in the chat input (the customer must have agreed to voice processing first):

```jsx
function ChatInput({ onSend }) {
  const [text, setText] = useState("");
  const [check, setCheck] = useState(false);
  const voice = useVoiceInput((t, needsCheck) => { setText(t); setCheck(needsCheck); });

  return (
    <div>
      <input value={text} onChange={(e) => setText(e.target.value)}
             style={check ? { borderColor: "orange" } : undefined} />
      <button onClick={voice.toggle} disabled={voice.state === "processing"}>
        {voice.state === "recording" ? "⏹" : "🎤"}
      </button>
      <button onClick={() => { onSend(text); setText(""); setCheck(false); }}>Send</button>
      <p>{voice.notice}</p>
    </div>
  );
}
```

React escapes the text automatically. If you build the page without React, set the text with `textContent` or `input.value`, never `innerHTML`.
A working plain-HTML version is in `web/chat_demo.html`.

## Settings (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `CORS_ORIGINS` | localhost addresses | **Add the website's address**, or the browser blocks the call. |
| `VOICE_MODEL` | `small.en` | Speech model. `base.en` uses less memory and is a little less accurate. |
| `VOICE_MAX_SECONDS` | `30` | Longest recording. |
| `VOICE_MAX_BYTES` | 5 MB | Largest upload. |
| `VOICE_MAX_CONCURRENT` | `2` | Recordings processed at the same time. Others wait up to `VOICE_QUEUE_SECONDS` (5), then get 503. |
| `VOICE_RATE_PER_MINUTE` | `10` | Voice requests per IP address per minute. |

## Deploying

- **Memory:** `small.en` needs about 760 MB while running; `base.en` about 335 MB. The model loads when the server starts.
- **Speed:** about 3 to 4 seconds for a short recording on a laptop; two at once take about 6 seconds each. A server with fewer CPU cores should use `VOICE_MAX_CONCURRENT=1` and `base.en`.
- **HTTPS:** required for the microphone (see above).
- **Behind a proxy (nginx and similar):** run uvicorn with `--proxy-headers --forwarded-allow-ips="<proxy address>"`, otherwise every customer shares the proxy's address and the rate limit counts them together. Set the proxy's upload limit to at least 6 MB (`client_max_body_size 6m;` in nginx).
- **Check it works:** `GET /health`, then record a sentence in `web/mic_test.html`.

## Accuracy (what was measured)

95 recordings from 2 speakers, in a quiet room, through the real endpoint: **3.6% word error rate**, 74 of 95 sentences exact, all 12 phone numbers right, 31 of 36 place names right.

Known limits: **background noise was not tested.** Customer names are sometimes spelled differently ("Sharma" can become "Sarma"). Places that are not in the chatbot's area list are often misheard. Some accents and weekday words were misheard once. This is why the customer always checks the text before it is sent.

The word list the model uses is `app/voice/vocabulary.py`. It is kept in step with the chatbot's areas by a test (`tests/test_voice_vocabulary.py`). When you add an area, run `python -m scripts.prompt_budget` and set `PROMPT_AREA_COUNT` to the number it prints.