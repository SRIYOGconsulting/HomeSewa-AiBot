# HomeSewa Assistant API (v1.0)

A stateless REST API that answers questions about HomeSewa's services, policies and FAQs.

**Base URL:** provided by the backend team after deployment (`http://localhost:8000` when running locally)
**Interactive docs:** `<base URL>/docs`

## POST /chat

Request:
```json
{ "message": "do you do plumbing" }
```
- `message`: string, 1 to 500 characters (whitespace is trimmed).

Response (200):
```json
{
  "answer": "string",
  "route": "greeting | faq | service | escalate | fallback",
  "links": [{ "label": "string", "url": "string" }],
  "contact": { "phone": "string", "whatsapp": "string", "email": "string" }
}
```
- `links` is always an array (may be empty).
- `contact` is an object or `null`.
- `contact.whatsapp` is a full URL, not just a number.

### Examples (one per route)

**greeting**: `{"message": "hi"}`
```json
{
  "answer": "Hello! I'm HomeSewa's AI assistant. Ask me about our services or common questions.",
  "route": "greeting",
  "links": [],
  "contact": null
}
```

**faq**: `{"message": "does homesewa provide residential cleaning"}`
```json
{
  "answer": "Yes, including full house cleaning, kitchen, bathroom, living areas, and carpet/floor treatment.",
  "route": "faq",
  "links": [],
  "contact": null
}
```

**service**: `{"message": "do you do plumbing"}`
```json
{
  "answer": "Yes, HomeSewa offers Plumbing. Leak fixing, pipe and fixture installation, clogged drains, bathroom installation.",
  "route": "service",
  "links": [
    { "label": "Book now", "url": "https://www.homesewa.app/book?service=plumbing" },
    { "label": "View details", "url": "https://www.homesewa.app/services/plumbing" }
  ],
  "contact": { "phone": "+977-9852024365", "whatsapp": "https://d.sriyog.com/homesewa", "email": "HomeSewa@sriyog.com" }
}
```

**escalate**: `{"message": "i want a refund"}`
```json
{
  "answer": "This needs a member of the HomeSewa team. Please contact them directly:",
  "route": "escalate",
  "links": [],
  "contact": { "phone": "+977-9852024365", "whatsapp": "https://d.sriyog.com/homesewa", "email": "HomeSewa@sriyog.com" }
}
```

**fallback**: `{"message": "can you fix my car"}`
```json
{
  "answer": "I'm not sure about that. Please contact HomeSewa directly:",
  "route": "fallback",
  "links": [],
  "contact": { "phone": "+977-9852024365", "whatsapp": "https://d.sriyog.com/homesewa", "email": "HomeSewa@sriyog.com" }
}
```

### Rendering guide
| route | Render |
|---|---|
| greeting, faq | Plain text bubble |
| service | Text + "Book now" / "View details" buttons + contact card |
| escalate | Text + contact card (a human is needed) |
| fallback | Text + contact card (the bot doesn't know) |

- `answer` never contains URLs or phone numbers. Those appear only in `links` and `contact`.
- Contact card: phone → `tel:` (remove hyphens, e.g. `tel:+9779852024365`), WhatsApp → use the value directly as the link (it is already a full URL), email → `mailto:`.
- Open links with `target="_blank" rel="noopener noreferrer"`.

## Errors
| Status | Meaning | Body |
|---|---|---|
| 422 | Invalid input (empty, whitespace only, over 500 characters, missing field) | FastAPI validation detail |
| 500 | Server error | `{"detail": "Something went wrong. Please try again."}` |

Show a friendly message such as "Sorry, something went wrong. Please try again." on any non-200 response.

## GET /health
Returns `{"status": "ok"}`. Use it for uptime checks.

## Frontend requirements
- Show an AI disclosure in the widget, e.g. "You're chatting with HomeSewa's AI assistant."
- Cap the input at 500 characters.
- Show a typing indicator and disable Send while a request is in flight.
- The API is stateless and has no conversation memory, so send each message on its own.
- Ignore unknown fields in the response. Later versions may add fields without changing the existing ones.

## React example
```js
async function sendMessage(message) {
  const res = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  if (!res.ok) throw new Error(`chat failed: ${res.status}`);
  return res.json(); // { answer, route, links, contact }
}
```

## Running the backend
```bash
# Local
pip install -r requirements.txt
uvicorn api:app --reload

# Docker
docker build -t homesewa-bot .
docker run --rm -p 8000:8000 -e ALLOWED_ORIGINS=http://localhost:3000 homesewa-bot
```
**CORS:** by default only `http://localhost:3000` and `http://localhost:5173` are allowed. For staging and production, set `ALLOWED_ORIGINS` (comma-separated) to the frontend origins, e.g. `ALLOWED_ORIGINS=https://homesewa.app,https://staging.example.com`.

## Known limitations
- English only; no conversation memory.
- Answers come from hand-maintained data files (`faq.json`, `services.json`, `policies.json`, `faq_additions.json`). Website changes must be copied there manually.
- 90.5% accuracy on the internal 400-query evaluation set; it will sometimes route to the wrong answer.
- No authentication or built-in rate limiting; add them at the gateway if needed.
- User queries are logged to `chat_log.jsonl` (query, route, scores, timing).