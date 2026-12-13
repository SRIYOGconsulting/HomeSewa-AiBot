# HomeSewa AI Assistant: API guide

Base URL when running locally: `http://127.0.0.1:8000`. Interactive docs: `/docs`.

The API is a conversation. The website sends what the customer types and receives the bot's reply. During a booking the reply also says what state the booking is in, and when the customer confirms, it returns the data for the booking form. **The bot never submits a booking: the customer reviews the form and presses Submit.**

## Endpoints

### `GET /health`

```json
{"status": "ok", "active_sessions": 3}
```

### `POST /chat`

Request:

| Field | Type | Notes |
|---|---|---|
| `message` | string, required | What the customer typed. 1 to 500 characters (spaces are trimmed). |
| `session_id` | string, optional | Leave it out on the first message. After that, send back the one you received. |

Response:

| Field | Type | Meaning |
|---|---|---|
| `session_id` | string | Keep it and send it with the next message. |
| `answer` | string | The text to show the customer. May contain line breaks. |
| `route` | string | `greeting`, `faq`, `service`, `booking`, `escalate` or `fallback`. |
| `id` | string or null | The FAQ entry or service used, if any. |
| `state` | string or null | Booking state, see below. `null` when no booking is going on. |
| `prefill` | object or null | The form data. Only present when `state` is `ready`. |
| `contact` | boolean | `true` when the reply points the customer to HomeSewa directly. |
| `guardrail` | string or null | Set when the bot refused the request (for example `medical_advice`). |

### `DELETE /sessions/{session_id}`

Clears the conversation and any booking draft. Returns `204`. Use it when the customer closes or resets the chat.

### `POST /bookings/submitted`

Called by HomeSewa's own server (never by the browser) when a customer submits a form that the chatbot filled in. It lets the booking be traced back to the chat.

Header: `X-API-Key: <the secret>`. Body:

| Field | Type | Notes |
|---|---|---|
| `session_id` | string, required | The `session_id` of the chat that filled the form. |
| `booking_id` | string, optional | HomeSewa's own reference for the booking. |

Returns `{"ok": true}`. Returns `401` for a wrong key and `503` if no key is configured.

### `POST /transcribe?consent=true`

Turns a voice recording into text for the typing box. The text is **not** sent to the chat: the customer checks it and presses Send, which calls `/chat` as usual.

- **Body:** the raw recording bytes (not a form, not JSON). `Content-Type` is the recorder's type, for example `audio/webm;codecs=opus`.
- **`consent=true`** is required: the page must ask the customer first.
- **Limits:** 30 seconds and 5 MB per recording, 10 requests per minute per IP address.

```json
{"text": "I need a plumber in Kalanki tomorrow morning", "heard_speech": true, "check_text": false}
```

`heard_speech` is `false` when the recording was silent. `check_text` is `true` when the text is very short or doubtful: ask the customer to check it.

| Status | Meaning |
|---|---|
| `400` | `consent=true` missing. |
| `413` | Recording over 5 MB or 30 seconds. |
| `422` | The audio could not be read. |
| `429` | Too many voice requests (`Retry-After: 60`). |
| `503` | The voice service is busy (`Retry-After: 5`). |

The recording is processed in memory and never saved or logged. The full website guide, with a React example, is [voice.md](voice.md).

## Booking states

| `state` | Meaning | What the website does |
|---|---|---|
| `null` | No booking going on. | Show the answer. |
| `collecting` | The bot is asking for details. | Show the answer. |
| `confirming` | All details collected, summary shown. The bot waits for yes, no or a change. | Show the answer. |
| `ready` | The customer said yes. | **Fill the booking form from `prefill`** and let the customer review and submit. |
| `cancelled` | The customer stopped. | Show the answer. |
| `escalated` | Urgent problem or a handoff to the team. | Show the answer. No form data. |

## `prefill`

Only fields that have a value are present.

| Field | Example |
|---|---|
| `service_id` | `"electrical-repairs"` |
| `start_date` | `"2026-11-08"` (YYYY-MM-DD) |
| `shift` | `"Morning"` (one of the form's shifts) |
| `area` | `"Patan"` |
| `city` | `"Kathmandu"` |
| `name` | `"Sita"` |
| `phone` | `"9800000000"` |
| `priority` | `"Normal"` or `"Urgent"` |
| `budget` | `"Below 1 Lakh"` (one of the form's budget ranges) |
| `message` | Extra notes from the customer (optional) |

The values come from the same lists as the website form (`data/form_options.json`), so they can be used directly.

## Example conversation

All values below are examples.

1. Customer: "i need an electrician tomorrow morning in patan, my name is sita, 9800000000, normal, below 1 lakh"

```json
POST /chat
{"message": "i need an electrician tomorrow morning in patan, my name is sita, 9800000000, normal, below 1 lakh"}
```

```json
{
  "session_id": "k3J0...",
  "answer": "Sure, I'll help you prepare a booking request. ... Shall I fill in the form with these details? ...",
  "route": "booking",
  "id": null,
  "state": "confirming",
  "prefill": null,
  "contact": false,
  "guardrail": null
}
```

2. Customer: "yes"

```json
POST /chat
{"message": "yes", "session_id": "k3J0..."}
```

```json
{
  "session_id": "k3J0...",
  "answer": "Done. I've filled in the booking form with these details. Please review it and press Submit yourself ...",
  "route": "booking",
  "id": null,
  "state": "ready",
  "prefill": {
    "service_id": "electrical-repairs",
    "start_date": "2026-11-08",
    "shift": "Morning",
    "area": "Patan",
    "city": "Kathmandu",
    "name": "Sita",
    "phone": "9800000000",
    "priority": "Normal",
    "budget": "Below 1 Lakh"
  },
  "contact": false,
  "guardrail": null
}
```

## Using it from React

```js
let sessionId = null;

async function send(message) {
  const res = await fetch("http://127.0.0.1:8000/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId }),
  });
  if (!res.ok) throw new Error(res.status);
  const data = await res.json();
  sessionId = data.session_id;            // keep it for the next message
  if (data.state === "ready") fillBookingForm(data.prefill);
  return data.answer;
}
```

## Errors

| Status | When | Body |
|---|---|---|
| `422` | Missing, empty or too long `message`. | `{"detail": [...]}` describes the field. |
| `429` | Too many requests from one IP address. | `{"error": "Rate limit exceeded: ..."}`. Wait a minute. |
| `500` | Something failed inside the service. | `{"detail": "Something went wrong. Please try again."}` |

## Things to know

- **Sessions** are kept for 30 minutes of silence. An unknown or expired `session_id` simply starts a new conversation, and the reply carries the new `session_id`.
- **Sessions are in memory.** If the service restarts, open bookings are lost, and only one running copy is supported.
- **CORS:** only the websites listed in `CORS_ORIGINS` can call the API from a browser. Tell the backend owner the production website address.
- **Behind a proxy or load balancer,** the rate limit sees the proxy's address unless the proxy forwards the real client address.
- **Logs:** the chat log holds the route, state and timing of each message, not the text, and is deleted after 90 days. A separate booking log holds the details of each form the chatbot filled in, including the customer's name and phone unless `BOOKING_LOG_CONTACT=0`, and is kept for 365 days.
- **English only,** for typing and for voice.
- **Voice input needs HTTPS** on the website (the browser blocks the microphone on plain `http://`, except on `localhost`).