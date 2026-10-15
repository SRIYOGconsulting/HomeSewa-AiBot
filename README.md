# HomeSewa AI Assistant

An AI-assisted chatbot for the HomeSewa website. It answers questions about HomeSewa's services, policies and FAQs, points customers to the right booking page, and hands anything sensitive (refunds, complaints, disputes) over to the HomeSewa team. It is served through a FastAPI backend that the website's React frontend calls.

**Status:** the FAQ and service assistant is stable on `main`. The booking assistant is being built on the `sadikshya` branch.

## How it works

Each message goes through these steps (`router.py`):

1. **Greetings and thanks** are answered directly.
2. **Cleanup:** slang expansion and typo correction (`typo_fix.py`).
3. **Escalation rules:** refund requests, complaints, safety issues and booking changes go to a human. General policy questions are still answered from the knowledge base.
4. **Matching:** FAQ retrieval (`retriever.py`: sentence embeddings plus keyword overlap) and service matching (`service_matcher.py`: aliases plus embeddings), with an out-of-scope guard.
5. **Route chosen:** `greeting`, `faq`, `service`, `escalate` or `fallback`.

Embedding model: `all-MiniLM-L6-v2` (sentence-transformers). It is downloaded on first run, so the first start needs internet access.

## Project structure

| File | Purpose |
|---|---|
| `api.py` | FastAPI app (`/chat`, `/health`) |
| `router.py` | Routing logic |
| `retriever.py` | FAQ retrieval |
| `service_matcher.py` | Service matching and out-of-scope check |
| `typo_fix.py` | Typo correction |
| `data_loader.py` | Loads the FAQ data files |
| `chatbot.py` | Command-line demo |
| `evaluate.py`, `eval_400.json` | Evaluation script and 400-query test set |
| `test_api.py` | API tests |
| `faq.json`, `faq_additions.json`, `policies.json`, `services.json` | Knowledge base |
| `Dockerfile`, `.dockerignore` | Container setup |
| `API.md` | API contract for the frontend developers |
| `booking_schema.py` | Booking data model (work in progress) |
| `booking_dialogues.json` | Sample booking conversations for evaluation |
| `test_booking_schema.py` | Schema tests |
| `session_store.py` | In-memory booking sessions with idle expiry |
| `test_session_store.py`, `test_api_sessions.py` | Session and API session tests |
| `form_options.json` | Dropdown options of the booking form (shifts, areas, priority, budget) |
| `slot_extractor.py` | Reads booking details from a customer message |
| `test_slot_extractor.py` | Extractor tests |
| `check_dialogues.py`, `debug_service.py` | Developer scripts: check the extractor against the sample conversations, show service scores |
| `booking_flow.py` | The booking conversation: questions, summary, confirmation, hand-over to a human |
| `test_booking_flow.py` | Booking flow tests |
| `check_flow.py` | Developer script: plays the sample conversations through the flow |

## Setup and run

Python 3.11 is recommended.

```bash
python -m venv venv
venv\Scripts\activate        # Windows (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
uvicorn api:app --reload
```

The API runs at `http://localhost:8000`, and the interactive docs are at `http://localhost:8000/docs`.

Command-line demo:
```bash
python chatbot.py
```

## Tests and evaluation

```bash
pip install -r requirements-dev.txt
pytest -q
python evaluate.py eval_400.json
```

Current accuracy on the internal 400-query set: **90.5%**. Failures are written to `failures.json` (not committed).

## Docker

```bash
docker build -t homesewa-bot .
docker run --rm -p 8000:8000 -e ALLOWED_ORIGINS=http://localhost:3000 homesewa-bot
```

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `ALLOWED_ORIGINS` | Comma-separated frontend origins allowed by CORS | `http://localhost:3000,http://localhost:5173` |
| `SESSION_TTL_SECONDS` | Idle time before a session expires | `1800` |
| `MAX_SESSIONS` | Maximum sessions kept in memory (oldest are evicted) | `5000` |

For staging and production, set it to the real frontend domains, e.g. `ALLOWED_ORIGINS=https://homesewa.app,https://staging.example.com`. Deployment is handled by the HomeSewa backend team.

## Updating the knowledge base

Edit the JSON files (`faq.json`, `faq_additions.json`, `policies.json`, `services.json`). FAQ ids must be unique across files, or the app refuses to start. After any change, run `pytest -q` and `python evaluate.py eval_400.json` to check that nothing regressed. The contact details live only in `services.json` (`contact`).

## API

See [`API.md`](API.md) for the request and response format, an example for each route, rendering rules and error codes.


## Sessions

Booking conversations use short-lived sessions held in server memory. They are lost when the server restarts and are not shared between processes, so run a single worker (the Dockerfile does) or move the store to a shared service such as Redis before scaling out. Chat logs never store booking details.

## Known limitations

- English only; no conversation memory (each message is handled on its own).
- Answers come from hand-maintained data files, so website changes must be copied there manually.
- 91% routing accuracy on the internal evaluation set, so some questions will be routed to the wrong answer.
- No authentication or built-in rate limiting; add them at the gateway if needed.
- User queries are logged to `chat_log.jsonl` (query, route, scores, timing). Apply the retention rules of HomeSewa's AI policy (maximum 90 days).

## Branches

- `main`: stable code.
- `sadikshya`: work in progress for the booking assistant (HomeSewa AI Usage Policy, section 6.6).