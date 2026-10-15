# HomeSewa Assistant API (v1.0)

REST API for the HomeSewa assistant. It answers questions about HomeSewa's services, policies and FAQs, and (in a later release) helps customers prepare a booking.

**Base URL:** provided by the backend team after deployment (`http://localhost:8000` when running locally)
**Interactive docs:** `<base URL>/docs`

## POST /chat

Request:
```json
{ "message": "do you do plumbing", "session_id": "optional, from an earlier response" }
```
- `message`: string, 1 to 500 characters (whitespace is trimmed).
- `session_id`: optional string, 1 to 64 characters (letters, digits, `_`, `-`). Omit it on the first message.

Response (200):
```json
{
  "answer": "string",
  "route": "greeting | faq | service | escalate | fallback",
  "links": [{ "label": "string", "url": "string" }],
  "contact": { "phone": "string", "whatsapp": "string", "email": "string" },
  "session_id": "string",
  "state": null,
  "needs_confirmation": false,
  "prefill": null
}
```
- `links` is always an array (may be empty). `contact` is an object or `null`.
- `contact.whatsapp` is a full URL, not just a number.
- `session_id` is always present. See "Sessions" below.
- `state`, `needs_confirmation` and `prefill` belong to the booking assistant, which is under development. Until it is released, `state` is `null`, `needs_confirmation` is `false` and `prefill` is `null`.

### Examples (one per route)

Every response also contains the four session fields shown in the first example.

**greeting**: `{"message": "hi"}`
```json
{
  "answer": "Hello! I'm HomeSewa's AI assistant. Ask me about our services or common questions.",
  "route": "greeting",
  "links": [],
  "contact": null,
  "session_id": "k3J9xQ2mT5vR8wYbN1cD7g",
  "state": null,
  "needs_confirmation": false,
  "prefill": null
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
  "answer": "Yes, HomeSewa offers Plumbing. Fast response for dripping taps, blocked drains, pipe leaks, and bathroom installations.",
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
| booking | Plain text bubble. The text can contain line breaks (render with `white-space: pre-wrap`). When `contact` is not null, show the contact card too. |


- On `service`, `escalate` and `fallback` replies, URLs and contact details appear only in `links` and `contact`. FAQ answers may mention a phone number as plain text.
- Contact card: phone → `tel:` (remove hyphens, e.g. `tel:+9779852024365`), WhatsApp → use the value directly as the link (it is already a full URL), email → `mailto:`.
- Open links with `target="_blank" rel="noopener noreferrer"`.

## Sessions

The API keeps a short-lived session per conversation so the booking assistant can remember what the customer has said.

1. Send the first message **without** `session_id`. The response contains one.
2. Keep it in component state and send it with every later message of the same chat.
3. A new chat (page reload, "start over") should omit it, which starts a new session.
4. Sessions expire after 30 minutes without messages. If the `session_id` in a response is different from the one you sent, the earlier conversation has expired or was unknown: replace the stored id, and tell the customer that the booking conversation restarted if one was in progress.
5. Session ids are random and are not user data. Don't put personal details in them.


### How a booking conversation goes
1. The customer describes what they need ("I need a plumber tomorrow morning"). `state` becomes `collecting` and the assistant asks for the missing details, a few at a time.
2. When everything the form needs is known, `state` becomes `confirming`, `needs_confirmation` is `true` and the reply is a summary. The customer answers yes, no, or what to change.
3. After a clear yes, `state` is `ready` and `prefill` contains the values for the booking form. Fill the form, and let the customer review and submit it. **The assistant never submits or confirms a booking.** `prefill` appears in this one response only.
4. Questions in the middle of a booking are answered and the booking continues. Refunds, complaints, urgent or safety problems and requests for a person return `route: "escalate"` with `state: "escalated"`: show the contact card.


### Booking fields (released with the booking assistant)
| Field | Meaning |
|---|---|
| `state` | `null` (no booking), `collecting`, `confirming`, `ready`, `cancelled` or `escalated` |
| `needs_confirmation` | `true` while the customer has to answer yes or no to the booking summary |
| `prefill` | `null` unless `state` is `ready`. Then an object with the values for the booking form (below). The customer reviews the form and submits it themselves. The assistant never submits or confirms a booking. |

`prefill` keys (all strings, only the ones that have a value):

| Key | Form field | Notes |
|---|---|---|
| `service_id` | Select Service | Matches the service ids from `services.json`. Select the option whose name equals the service's `name`. |
| `start_date` | Service Starting Date | `YYYY-MM-DD` (the value of the date input) |
| `end_date` | Service Ending Date | Optional |
| `shift` | Preferred Time | One of `Morning`, `Day`, `Afternoon`, `Night`, exactly as in the dropdown |
| `city` | City | Always `Kathmandu` |
| `area` | Area | Exactly as in the dropdown |
| `name` | Full Name | |
| `phone` | Phone Number | 10 digits, without the country prefix |
| `priority` | Priority | `Urgent` or `Normal` |
| `budget` | Select Budget | Exactly as in the dropdown |
| `message` | Message | Notes, for example the exact time the customer asked for |

Photos cannot be added through the chat: the customer attaches them in the form.

## Errors
| Status | Meaning | Body |
|---|---|---|
| 422 | Invalid input (empty, whitespace only, over 500 characters, missing field, malformed `session_id`) | FastAPI validation detail |
| 500 | Server error | `{"detail": "Something went wrong. Please try again."}` |

Show a friendly message such as "Sorry, something went wrong. Please try again." on any non-200 response.

## GET /health
Returns `{"status": "ok"}`. Use it for uptime checks.

## Frontend requirements
- Show an AI disclosure in the widget, e.g. "You're chatting with HomeSewa's AI assistant."
- Cap the input at 500 characters.
- Show a typing indicator and disable Send while a request is in flight.
- Send the `session_id` back with every message (see "Sessions").
- Ignore unknown fields in the response. Later versions may add fields without changing the existing ones.

## React example
```js
async function sendMessage(message, sessionId) {
  const res = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, ...(sessionId ? { session_id: sessionId } : {}) }),
  });
  if (!res.ok) throw new Error(`chat failed: ${res.status}`);
  return res.json(); // { answer, route, links, contact, session_id, state, needs_confirmation, prefill }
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

**Sessions:** held in server memory, expire after 30 minutes idle (`SESSION_TTL_SECONDS`), capped at `MAX_SESSIONS`. Run a single worker, or use a shared store such as Redis before running several instances.


## Known limitations
- English only.
- Answers come from hand-maintained data files (`faq.json`, `services.json`, `policies.json`, `faq_additions.json`). Website changes must be copied there manually.
- 91% accuracy on the internal 400-query evaluation set; it will sometimes route to the wrong answer.
- No authentication or built-in rate limiting; add them at the gateway if needed.
- Chat logs (`chat_log.jsonl`) store the route, scores and timing, plus the message with emails and phone numbers masked. Messages sent during a booking are not stored.