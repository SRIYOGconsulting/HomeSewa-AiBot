from datetime import date

from app.booking.booking_flow import handle
from app.booking.session_store import Session
from app.core.router import route

HELLO = "Hi! I'm HomeSewa's AI assistant. Ask me a question or tell me what service you need."


def main():
    session = Session(id="terminal")
    print(HELLO + "  (type quit to stop)")
    while True:
        text = input("\nYou: ").strip()
        if text.lower() in {"quit", "exit"}:
            break
        if not text:
            continue
        reply = handle(session, text, date.today(), route)
        print("\nBot:", reply["answer"])
        if reply.get("prefill"):
            print("\n[form data returned to the website]", reply["prefill"])


if __name__ == "__main__":
    main()