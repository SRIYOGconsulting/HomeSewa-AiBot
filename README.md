# HomeSewa AI Assistant

An English-language chatbot for HomeSewa. It answers customer questions about HomeSewa's services and policies, and it prepares booking requests. It never books anything itself: the customer reviews and submits the booking form on the website.

## What it does

- **Answers questions** by meaning, not exact words, from the FAQ and policy entries, and recognises HomeSewa's services.
- **Hands off to people.** Refunds, complaints, payment disputes, urgent problems (burst pipe, gas leak) and "talk to a person" go to the HomeSewa team with their contact details.
- **Refuses what it must.** Medical, legal and unsafe do-it-yourself advice, prompt-injection attempts, and card, ID or password details.
- **Prepares bookings.** Over several messages it collects service, date, shift, area, name, phone, priority and budget, shows a summary, and returns the form data only after the customer says yes.
- **Says it is an AI.** Logs contain no message text by default.

It does not take payments, quote prices it does not know, or understand Nepali (English only).

## Run it

You need Python 3.12.

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.api:app --reload
```

Open http://127.0.0.1:8000/docs to try the API in the browser. The first start takes a few seconds while the language model loads.

Talk to the chatbot in the terminal instead:

```
python -m scripts.booking_chat
```

## API

See [API.md](API.md). In short: `POST /chat` takes a message and a `session_id`, and returns the answer, the booking state and, once the customer confirms, the form data (`prefill`).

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

## Tests and checks

```
pytest -q                                        # all automated tests
python -m scripts.evaluate                       # accuracy on 400 questions
python -m scripts.check_flow                     # whole booking conversations
python -m scripts.check_flow chat_phrases.json   # the large phrase test
python -m scripts.check_dialogues                # slot reading on sample conversations
```

## Project layout

```
app/
  api.py              the web service (/chat, /health, /sessions)
  chat_log.py         chat logs and their 90-day cleanup
  config.py           every setting
  core/               retriever, service matcher, router, guardrails
  booking/            booking schema, slot extractor, sessions, booking flow
  utils/              typo correction, data loading
data/                 faq.json, policies.json, services.json, form_options.json
eval/                 test questions and conversations
scripts/              evaluation and terminal tools
tests/                automated tests
```

## How a message is handled

1. Guardrails refuse unsafe requests.
2. Urgent words (burst pipe, gas leak, fire) go to the HomeSewa team.
3. "Are you an AI?" is answered directly.
4. Refunds, complaints and "talk to a person" go to the team.
5. Otherwise the router chooses a FAQ answer, a service, or the fallback, and the booking assistant takes over when the customer wants to book.

## Known limits

- Conversations are kept in the server's memory. A restart loses open bookings, and the service works as one running copy. A shared store (for example Redis) is needed to run several copies.
- Accuracy is about 98.8% on the 400-question set. A few rare or badly misspelled phrases still fail.
- The booking rules are patterns tested on sample phrases, so real customers will find phrases nobody listed. Add them to the tests as they appear.