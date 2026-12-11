"""Financial Assistant tab (CLO 5)."""

import streamlit as st

from ai.assistant import answer
from ui.components import section_header

_SUGGESTIONS = (
    "What is my available balance?",
    "How much did I spend this month?",
    "Which bills are due soon?",
    "Who owes me money?",
    "Which customers are high risk?",
    "Who is likely to pay late?",
)


def render_assistant_panel() -> None:
    section_header(
        "Financial Assistant",
        "Ask about income, expenses, bills, balances, and customer payments. "
        "Answers use keyword matching over your own records. Nothing leaves this computer.",
        icon="support_agent",
    )
    history = st.session_state.setdefault("assistant_history", [])

    with st.container(horizontal=True, gap="small"):
        for index, suggestion in enumerate(_SUGGESTIONS):
            if st.button(suggestion, key=f"assistant_suggest_{index}", width="content"):
                _ask(suggestion)

    with st.form("assistant_form", clear_on_submit=True, border=False):
        question = st.text_input("Your question", placeholder="e.g. What is my total income this year?")
        if st.form_submit_button("Ask", type="primary", icon=":material/send:"):
            _ask(question)

    for item in reversed(history[-20:]):
        with st.chat_message("user"):
            st.write(item["question"])
        with st.chat_message("assistant"):
            st.write(item["answer"])
            st.caption(f"Matched intent: {item['intent']}")

    if history and st.button("Clear conversation", key="assistant_clear", icon=":material/delete_sweep:"):
        st.session_state["assistant_history"] = []
        st.rerun()


def _ask(question: str) -> None:
    if not question.strip():
        return
    try:
        reply = answer(question)
        text, intent = reply.text, reply.intent
    except Exception:
        text, intent = "I could not read your records just now. Nothing was changed.", "error"
    st.session_state["assistant_history"].append({"question": question, "answer": text, "intent": intent})
