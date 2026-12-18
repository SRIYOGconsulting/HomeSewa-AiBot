import utils.net
import utils.clients
import utils.http_session
import utils.transport
import utils.session
from router import route

DISCLOSURE = "Hi! I'm HomeSewa's AI assistant. I can answer questions about our services."  # use your own text

def main():
    print(DISCLOSURE)
    while True:
        q = input("\nYou: ").strip()
        if q.lower() in {"exit", "quit"}:
            break
        if not q:
            continue
        res = route(q)
        print(f"\nBot: {res['answer']}")
        # print(res["route"], res["scores"])   # uncomment while debugging

if __name__ == "__main__":
    main()