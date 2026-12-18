# HomeSewa AI Assistant

An English-language chatbot for HomeSewa. It answers customer questions about HomeSewa's services and policies, and it prepares booking requests. It never books anything itself: the customer reviews and submits the booking form on the website.

## Assistant name

The assistant's name is **Sadikshya**. Keep this name. Wherever the website shows the assistant (chat window title, avatar label, welcome message), call it Sadikshya, and do not rename it.

## What it does

- **Answers questions** by meaning, not exact words, from the FAQ and policy entries, and recognises HomeSewa's services.
- **Hands off to people.** Refunds, complaints, payment disputes, urgent problems (burst pipe, gas leak) and "talk to a person" go to the HomeSewa team with their contact details.
- **Refuses what it must.** Medical, legal and unsafe do-it-yourself advice, prompt-injection attempts, and card, ID or password details.
- **Prepares bookings.** Over several messages it collects service, date, shift, area, name, phone, priority and budget, shows a summary, and returns the form data only after the customer says yes.
- **Says it is an AI.** Logs contain no message text by default.
- **Takes voice input.** The customer can press a mic button and speak. The server turns the recording into text (on our own server, no paid service) and puts it in the typing box; the customer checks it and presses Send. Nothing is sent automatically, and recordings are never saved or logged. See [voice.md](voice.md).
- **Keeps a booking log.** Each time the chatbot fills in a booking form it records the booking details and, if enabled, the customer's name and phone. When the website reports that the customer submitted the form, that is logged too.
It does not take payments, quote prices it does not know, or understand Nepali (English only).

## Run it

You need Python 3.12.

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.api:app --reload
streamlit run demo.py                            (browser demo)
streamlit run demo_voice.py                      (browser demo with the microphone; needs the server running)
```

The server loads the speech model (`small.en`) when it starts; the very first start also downloads it (a few hundred MB, once). To test the microphone on its own, open `web/mic_test.html` while the server is running.

Open http://127.0.0.1:8000/docs to try the API in the browser. The first start takes a few seconds while the language model loads.

Talk to the chatbot in the terminal instead:

```
python -m scripts.booking_chat
```

## API

See [API.md](API.md). In short: `POST /chat` takes a message and a `session_id`, and returns the answer, the booking state and, once the customer confirms, the form data (`prefill`).

`POST /transcribe?consent=true` takes a voice recording and returns its text for the typing box. The website guide for voice input, with a React example, is [voice.md](voice.md).

## Settings

Settings live in `app/config.py`. The ones that change between machines can be set in `.env` (copy `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Websites allowed to call the API, separated by commas. Put the real website address here. |
| `RATE_LIMIT` | `30/minute` | Most requests one IP address can send. |
| `MAX_MESSAGE_CHARS` | `500` | Longest message accepted. |
| `SESSION_TTL_SECONDS` | `1800` | Idle time before a booking conversation is forgotten. |
| `MAX_SESSIONS` | `5000` | Most conversations kept in memory. |
| `LOG_RETENTION_DAYS` | `90` | Chat log files older than this are deleted when the service starts. |
| `LOG_TEXT` | `0` | `1` also logs the message, with digits and e-mail addresses masked. |
| `USE_LLM_EXTRACTOR` | `0` | Optional language-model helper for messy booking messages. Needs a GPU server or paid API, so it is off. |
| `CHATBOT_DEBUG` | `0` | `1` prints scores for every query. |
| `BOOKING_LOG_CONTACT` | `1` | `1` keeps the customer's name and phone in the booking log. `0` leaves them out. |
| `BOOKING_LOG_RETENTION_DAYS` | `365` | Booking log files older than this are deleted when the service starts. |
| `BOOKING_API_KEY` | empty | Secret that HomeSewa's server sends to `/bookings/submitted`. Empty switches that endpoint off. |
| `VOICE_MODEL` | `small.en` | Speech model. `base.en` uses less memory and is a little less accurate. |
| `VOICE_MAX_SECONDS` | `30` | Longest recording accepted. |
| `VOICE_MAX_BYTES` | 5 MB | Largest recording accepted. |
| `VOICE_MAX_CONCURRENT` | `2` | Recordings processed at the same time. Others wait up to `VOICE_QUEUE_SECONDS` (5), then get "busy". |
| `VOICE_RATE_PER_MINUTE` | `10` | Voice requests one IP address can send per minute. |

## Tests and checks

```
pytest -q                                        # all automated tests
python -m scripts.evaluate                       # accuracy on 400 questions
python -m scripts.check_flow                     # whole booking conversations
python -m scripts.check_flow chat_phrases.json   # the large phrase test
python -m scripts.check_dialogues                # slot reading on sample conversations
python -m scripts.booking_report                 # bookings the chatbot prepared, and which were submitted
python -m scripts.voice_try path\to\clip.m4a     # turn one recording into text
python -m scripts.voice_eval                     # speech accuracy on the recorded test phrases
python -m scripts.voice_api_test                 # the same, through the running /transcribe endpoint
python -m scripts.voice_speed                    # speed and memory of the speech settings
python -m scripts.voice_load_test                # several customers speaking at once
```

The voice scripts need recordings in `eval/voice/audio` (not in git, because they are real voices); the phrases they should contain are in `eval/voice/phrases.csv`.

## Project layout

```
app/
  api.py              the web service (/chat, /health, /sessions, /bookings/submitted, /transcribe)
  chat_log.py         chat and booking logs and their cleanup
  config.py           every setting
  core/               retriever, service matcher, router, guardrails
  booking/            booking schema, slot extractor, sessions, booking flow
  utils/              typo correction, data loading
  voice/              speech to text: /transcribe endpoint, speech model, word list, text clean-up
data/                 faq.json, policies.json, services.json, form_options.json
eval/                 test questions and conversations
scripts/              evaluation, terminal tools and the booking report
tests/                automated tests
web/                  plain-HTML chat page with the mic button, and a microphone test page
demo.py               browser demo (streamlit run demo.py)
demo_voice.py         browser demo with the microphone (streamlit run demo_voice.py)
API.md                API guide for the website developers
voice.md              voice input guide for the website developers
```

## How a message is handled

A spoken message is first turned into text by `/transcribe` and checked by the customer; from then on it is handled exactly like a typed one.

1. Guardrails refuse unsafe requests.
2. Urgent words (burst pipe, gas leak, fire) go to the HomeSewa team.
3. "Are you an AI?" is answered directly.
4. Refunds, complaints and "talk to a person" go to the team.
5. Otherwise the router chooses a FAQ answer, a service, or the fallback, and the booking assistant takes over when the customer wants to book.

## Known limits

- Conversations are kept in the server's memory. A restart loses open bookings, and the service works as one running copy. A shared store (for example Redis) is needed to run several copies.
- Accuracy is 99.8% (399 of 400) on the 400-question set. The one failure is a 4-letter typo ("smrt"): words under 5 letters are not corrected, because too many short words are real.
- The booking rules are patterns tested on sample phrases, so real customers will find phrases nobody listed. Add them to the tests as they appear.
- Voice input is English only. It was measured on 95 recordings from 2 speakers in a quiet room (3.6% word error rate). Background noise and Safari (iPhone) recording have not been tested. Details in [voice.md](voice.md).