"""Demo of the HomeSewa AI Assistant: a chat window next to the booking form it fills in.

Run:  streamlit run demo.py
It uses the real chatbot directly (no web server needed).
"""
import streamlit as st

from app.booking.booking_flow import SERVICE_NAME, handle, nepal_today
from app.booking.session_store import Session
from app.core.router import route

st.set_page_config(page_title="HomeSewa AI Assistant", page_icon=":house:", layout="wide")

HELLO = "Hi! I'm HomeSewa's AI assistant. Ask me a question or tell me what service you need."
EXAMPLES = [
    "What services do you offer?",
    "How is deep cleaning different from normal cleaning?",
    "I need a plumber tomorrow morning in Baneshwor, my name is Sita, 9800000000, urgent, below 1 lakh",
    "yes",
    "I want a refund",
    "Which tablet is good for fever?",
    "Are you a human?",
    "Can you fix my car?",
]


@st.cache_resource(show_spinner="Loading the language model (first start only)...")
def warm_up() -> bool:
    route("what services do you offer")
    return True


def new_conversation() -> None:
    st.session_state.session = Session(id="demo")
    st.session_state.messages = [{"role": "assistant", "content": HELLO}]
    st.session_state.meta = None
    st.session_state.form = None


warm_up()
if "session" not in st.session_state:
    new_conversation()

# ---------- sidebar ----------
with st.sidebar:
    st.header("HomeSewa AI Assistant")
    st.caption("Answers questions about HomeSewa and prepares booking requests. "
               "It never books anything: the customer reviews and submits the form.")
    if st.button("New conversation", use_container_width=True):
        new_conversation()
        st.rerun()
    st.subheader("Try these")
    for i, example in enumerate(EXAMPLES):
        if st.button(example, key=f"ex{i}", use_container_width=True):
            st.session_state.pending = example

# ---------- handle a new message ----------
prompt = st.chat_input("Type a message") or st.session_state.pop("pending", None)
if prompt:
    session = st.session_state.session
    st.session_state.messages.append({"role": "user", "content": prompt})
    reply = handle(session, prompt, nepal_today(), route)
    st.session_state.messages.append({"role": "assistant", "content": reply["answer"]})
    st.session_state.meta = {
        "route": reply["route"], "id": reply.get("id"), "state": session.state,
        "guardrail": reply.get("guardrail"), "contact": bool(reply.get("contact")),
        "scores": reply.get("scores") or {},
    }
    prefill = session.prefill()
    if prefill:
        st.session_state.form = prefill
    elif session.state in ("collecting", "cancelled", "escalated"):
        st.session_state.form = None          # a new booking has begun, or the old one was stopped

# ---------- page ----------
chat_col, form_col = st.columns([3, 2], gap="large")

with chat_col:
    st.subheader("Chat")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

with form_col:
    st.subheader("Booking form on the website")
    form = st.session_state.form
    if form:
        st.success("The assistant filled in the form. The customer reviews it and presses Submit.")
    else:
        st.info("Empty. The form is filled only after the customer confirms a booking with 'yes'.")
    form = form or {}
    st.text_input("Service", SERVICE_NAME.get(form.get("service_id"), ""), disabled=True)
    left, right = st.columns(2)
    left.text_input("Start date", form.get("start_date", ""), disabled=True)
    right.text_input("Shift", form.get("shift", ""), disabled=True)
    left.text_input("City", form.get("city", ""), disabled=True)
    right.text_input("Area", form.get("area", ""), disabled=True)
    left.text_input("Name", form.get("name", ""), disabled=True)
    right.text_input("Phone", form.get("phone", ""), disabled=True)
    left.text_input("Priority", form.get("priority", ""), disabled=True)
    right.text_input("Budget", form.get("budget", ""), disabled=True)
    if form.get("message"):
        st.text_area("Message", form["message"], disabled=True)

    meta = st.session_state.meta
    with st.expander("Behind the scenes (last reply)", expanded=False):
        if meta:
            st.json(meta)
        else:
            st.write("Send a message first.")