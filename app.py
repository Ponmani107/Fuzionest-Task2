"""Streamlit web UI for the Policy Assistant (RAG + Two-Agent Verification)."""

import streamlit as st

import config
from agents import run_policy_assistant

DEMO_QUESTIONS = [
    "How many days of Privilege Leave and Casual/Sick Leave are employees entitled to per annum?",
    "What are the rules for Leave Carry forward and Leave Encashment?",
    "What is the monthly Work From Home internet reimbursement allowance in this policy?",
]

st.set_page_config(
    page_title="Policy Assistant — RAG + Two-Agent Verification",
    page_icon="📄",
    layout="wide",
)

st.title("Policy Assistant — RAG + Two-Agent Verification")
st.caption(
    "Knowledge Source: HR India – Leave and Holiday Policy (AstraZeneca India, 5 pages) | "
    "Embeddings: all-MiniLM-L6-v2 | Vector DB: ChromaDB"
)

# Sidebar: Demo Questions
with st.sidebar:
    st.header("Demo Questions")
    st.caption("Click any question to load it into the input box:")
    for idx, demo_q in enumerate(DEMO_QUESTIONS, start=1):
        if st.button(f"Demo Q{idx}: {demo_q[:48]}...", key=f"demo_{idx}", use_container_width=True):
            st.session_state["question_input"] = demo_q

# Main Question Input
if "question_input" not in st.session_state:
    st.session_state["question_input"] = ""

question = st.text_input(
    "Ask a question about the policy:",
    key="question_input",
    placeholder="e.g., How many days of Privilege Leave are employees entitled to per annum?",
)

ask_clicked = st.button("ASK", type="primary")

if ask_clicked:
    if not question.strip():
        st.warning("Please enter a question before clicking ASK.")
    else:
        try:
            with st.spinner("Retrieving top 3 chunks and running Answerer + Checker agents..."):
                result = run_policy_assistant(question)

            # 1. Final Answer & Sources
            st.subheader("Final Answer")
            outcome = result["outcome_category"]
            if outcome == "Relevant information found":
                st.success(f"Status: {outcome}")
            elif outcome == "Insufficient information":
                st.warning(f"Status: {outcome}")
            else:
                st.info(f"Status: {outcome}")

            st.markdown(result["final_answer"])

            sources = result["sources"]
            st.subheader("Sources")
            if sources:
                st.write(", ".join(sources))
            else:
                st.write("None (no supporting answer found in the retrieved policy sections)")

            # 2. Revision Round Summary
            st.subheader("Revision Round")
            revisions_used = result["revision_rounds_used"]
            if result["approved"] and revisions_used == 0:
                st.write("Approved by Agent 2 (Checker) on the **first round** (0 revisions needed).")
            elif result["approved"]:
                st.write(
                    f"Approved by Agent 2 (Checker) after **{revisions_used} revision round(s)** "
                    f"(max allowed: {config.MAX_REVISION_ROUNDS})."
                )
            else:
                st.error(
                    f"Not approved after maximum **{config.MAX_REVISION_ROUNDS} revision rounds**. "
                    "Returned safest fallback response."
                )

            # 3. Retrieved Sources (Top 3 Chunks)
            st.subheader("Retrieved Sources (Top 3 Chunks)")
            for idx, chunk in enumerate(result["chunks"], start=1):
                label = (
                    f"Chunk {idx} — {chunk['source']} | Page {chunk['page']} "
                    f"(Similarity: {chunk['similarity']:.2f})"
                )
                with st.expander(label, expanded=(idx == 1)):
                    st.text(chunk["text"])

            # 4. Agent 1 & Agent 2 Detailed Outputs per Round
            st.subheader("Two-Agent Verification Details")
            for round_data in result["rounds"]:
                r_num = round_data["round"]
                checker = round_data["checker"]
                round_label = "Initial Round" if r_num == 0 else f"Revision Round {r_num}"

                col1, col2 = st.columns(2)
                with col1:
                    with st.container(border=True):
                        st.markdown(f"#### 🤖 Agent 1 — Answerer ({round_label})")
                        st.markdown(round_data["answer"])

                with col2:
                    with st.container(border=True):
                        verdict = "✅ Approved" if checker["approved"] else "⚠️ Revision Required"
                        st.markdown(f"#### 🛡️ Agent 2 — Checker ({round_label})")
                        if checker["approved"]:
                            st.success(f"**Verdict:** {verdict} — All statements are supported by the retrieved chunks.")
                        else:
                            st.warning(f"**Verdict:** {verdict}")
                            for fb in checker["feedback"]:
                                st.markdown(f"- {fb}")

                        claims = checker.get("claims") or []
                        if claims:
                            with st.expander(f"Claim-by-claim verification ({len(claims)})", expanded=True):
                                for idx, item in enumerate(claims, start=1):
                                    if isinstance(item, dict):
                                        statement = item.get("statement") or item.get("claim") or ""
                                        status = item.get("status") or item.get("verdict") or "Checked"
                                        reason = item.get("reason") or ""
                                    else:
                                        statement = str(item)
                                        status = "Checked"
                                        reason = ""

                                    lowered_status = status.lower()
                                    if "unsupported" in lowered_status:
                                        badge = f"❌ {status}"
                                    elif "partial" in lowered_status:
                                        badge = f"⚠️ {status}"
                                    else:
                                        badge = f"✅ {status}"

                                    with st.container(border=True):
                                        st.markdown(f"**Claim {idx}:** {badge}")
                                        if statement:
                                            st.write(statement)
                                        if reason:
                                            st.caption(f"Reason: {reason}")

        except FileNotFoundError as err:
            st.error(f"Missing File Error: {err}")
        except ValueError as err:
            st.error(f"Input / Document Error: {err}")
        except RuntimeError as err:
            st.error(f"System Error: {err}")
        except Exception as err:
            st.error(f"Unexpected Error: {err}")
