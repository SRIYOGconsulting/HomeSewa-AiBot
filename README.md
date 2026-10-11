# HomeSewa Assistant API

A small FastAPI service that answers customer questions for the HomeSewa app. The React app sends one message and gets back one reply.

- English only
- Stateless: every request is independent, so there is no session or chat history to send
- Messages are 1 to 500 characters

---

## 1. Quick start for the frontend developer

You only need two things: the **base URL** and the contract below.

- Base URL (local): `http://localhost:8000`
- Interactive docs (try requests in the browser): `http://localhost:8000/docs`
- Machine-readable spec: `http://localhost:8000/openapi.json`

Minimal React example:

```js
async function sendMessage(message) {
  const res = await fetch("http://localhost:8000/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  if (!res.ok) {
    // 422 = bad input, 500 = server error. Show a generic message either way.
    return { answer: "Sorry, something went wrong. Please try again.", route: "error", links: [], contact: null };
  }
  return res.json();
}
```

---

## 2. Endpoints

### `GET /health`

Returns `{"status": "ok"}` when the server is running.

### `POST /chat`

Request body:

```json
{ "message": "do you do plumbing" }
```

Rules: required, 1 to 500 characters. Leading and trailing spaces are removed, so a message of only spaces is rejected.

Response body (always these four fields):

```json
{
  "answer": "string",
  "route": "greeting | faq | service | escalate | fallback",
  "links": [{ "label": "string", "url": "string" }],
  "contact": { "phone": "string", "whatsapp": "string", "email": "string" }
}
```

| Field | Meaning |
|---|---|
| `answer` | Plain text. Always show it as the bot's message. It never contains URLs or phone numbers for the routes below. |
| `route` | What kind of reply this is. Use it **only for styling**, never for logic based on the `answer` text. |
| `links` | Empty list `[]` unless `route` is `service`. Render each as a button that opens `url`. |
| `contact` | `null` unless `route` is `service`, `escalate` or `fallback`. |

### The five `route` values

| `route` | When it happens | `links` | `contact` |
|---|---|---|---|
| `greeting` | Hello or thanks messages | empty | null |
| `faq` | A common question was matched | empty | null |
| `service` | The customer asked about a HomeSewa service | Book now, View details | filled |
| `escalate` | Refunds, complaints, safety or booking changes (needs a human) | empty | filled |
| `fallback` | The bot does not know, or the topic is not offered | empty | filled |

---

## 3. Example responses

The wording and numbers below are illustrative. Your real texts come from `faq.json` and `services.json`.

**greeting** (`"hi"`)

```json
{
  "answer": "Hello! I'm HomeSewa's AI assistant. Ask me about our services or common questions.",
  "route": "greeting",
  "links": [],
  "contact": null
}
```

**faq** (`"Does HomeSewa provide residential cleaning?"`)

```json
{
  "answer": "<answer text from faq.json>",
  "route": "faq",
  "links": [],
  "contact": null
}
```

**service** (`"do you do plumbing"`)

```json
{
  "answer": "Yes, HomeSewa offers Plumbing. <service description>",
  "route": "service",
  "links": [
    { "label": "Book now", "url": "https://..." },
    { "label": "View details", "url": "https://..." }
  ],
  "contact": { "phone": "+977-...", "whatsapp": "+977...", "email": "support@..." }
}
```

**escalate** (`"i want a refund"`)

```json
{
  "answer": "This needs a member of the HomeSewa team. Please contact them directly:",
  "route": "escalate",
  "links": [],
  "contact": { "phone": "+977-...", "whatsapp": "+977...", "email": "support@..." }
}
```

**fallback** (`"can you fix my car"`)

```json
{
  "answer": "I'm not sure about that. Please contact HomeSewa directly:",
  "route": "fallback",
  "links": [],
  "contact": { "phone": "+977-...", "whatsapp": "+977...", "email": "support@..." }
}
```

---

## 4. How to render it

1. Show `answer` as the bot's chat bubble.
2. If `links` is not empty, show each item as a button that opens `url` in a new tab.
3. If `contact` is not null, show contact buttons:
   - Call: `tel:<phone>`
   - WhatsApp: `https://wa.me/<whatsapp number, digits only, with country code>`
   - Email: `mailto:<email>`
4. Optionally style `escalate` differently (for example a warning colour), since it means a human is needed.

Do not paste URLs or phone numbers into the bubble yourself. They are already provided as `links` and `contact`, so showing them again would duplicate them.

---

## 5. Errors

| Status | When | What to show |
|---|---|---|
| 422 | Empty message, spaces only, longer than 500 characters, or missing `message` field | Prevent it in the UI if you can (disable Send when empty, limit input to 500). Otherwise show a generic message. |
| 500 | Unexpected server error. Body: `{"detail": "Something went wrong. Please try again."}` | "Something went wrong, please try again." |

---

## 6. Running the server (backend setup)

Requirements: Python 3.10 or newer, and internet on the first run (the language model, about 90 MB, is downloaded once and cached).

```
python -m venv venv
venv\Scripts\activate          # Windows  (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
uvicorn api:app --host 0.0.0.0 --port 8000
```

Important:
- Run the command **from inside the project folder**, because `faq.json` and `services.json` are loaded with relative paths.
- The first start takes 10 to 30 seconds while the model loads. Wait for "Application startup complete".

### CORS (which websites may call the API)

By default the API allows `http://localhost:3000` and `http://localhost:5173`. To allow other origins, set the `ALLOWED_ORIGINS` environment variable (comma separated) before starting:

```
# Windows (cmd)
set ALLOWED_ORIGINS=http://localhost:3000,https://homesewa.com
# Mac/Linux
export ALLOWED_ORIGINS=http://localhost:3000,https://homesewa.com
```

If the browser console shows a CORS error, the origin of your React app is missing from this list.

---

## 7. Known limits

- English only
- No conversation memory: each message is answered on its own
- Maximum 500 characters per message
- Every query is logged to `chat_log.jsonl` (time, query, route, scores). Do not share this file publicly, as customers may type personal details.
- No rate limiting or login yet. Add both before exposing the API publicly.
