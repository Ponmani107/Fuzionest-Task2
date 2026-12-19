"""Two-agent verification pipeline: Agent 1 (Answerer) and Agent 2 (Checker)."""

import json
import re
from groq import Groq

import config
from retrieval import format_chunks_for_prompt, retrieve_top_chunks

NO_ANSWER_MESSAGE = (
    "The provided policy document does not contain information needed to answer this question."
)

SAFE_UNVERIFIED_MESSAGE = (
    "The provided policy document does not provide sufficient verified support "
    "to answer this question reliably after review."
)


def call_llm(system_prompt: str, user_prompt: str, temperature: float = 0.0) -> str:
    """Isolated LLM wrapper using Groq so the provider can be swapped easily."""
    api_key = (config.LLM_API_KEY or "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        raise RuntimeError(
            "Missing LLM_API_KEY. Copy '.env.example' to '.env' and set your free Groq API key "
            "(get one at https://console.groq.com/keys)."
        )

    try:
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=config.LLM_MODEL,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content
        return (content or "").strip()
    except Exception as exc:
        error_text = str(exc).lower()
        if "401" in error_text or "invalid api key" in error_text or "authentication" in error_text:
            raise RuntimeError(
                "Invalid LLM_API_KEY. Please verify your Groq API key in the '.env' file."
            ) from exc
        raise RuntimeError(f"LLM API call failed: {exc}") from exc


def run_answerer(
    question: str,
    chunks: list[dict],
    previous_answer: str | None = None,
    checker_feedback: list[str] | None = None,
) -> str:
    """Agent 1 (Answerer): Answer strictly from the retrieved chunks with page citations."""
    context_text = format_chunks_for_prompt(chunks)

    system_prompt = (
        "You are Agent 1 (Answerer) in a strict HR Policy Assistant.\n"
        "Rules you MUST follow:\n"
        "1. Use ONLY the provided retrieved policy chunks.\n"
        "2. Do NOT use outside knowledge, assumptions, or general HR practices.\n"
        "3. Do NOT guess or fill in missing details.\n"
        "4. If the retrieved chunks do NOT contain the answer, reply with this exact sentence:\n"
        f"   {NO_ANSWER_MESSAGE}\n"
        "5. Every factual claim must cite its page number in parentheses, e.g., (Page 2).\n"
        "6. Format your response cleanly as:\n"
        "   Answer:\n"
        "   <your grounded answer or the exact no-information sentence>\n\n"
        "   Source:\n"
        "   <comma-separated Page numbers used, e.g. Page 2, Page 4, or 'None'>\n"
    )

    if checker_feedback and previous_answer:
        feedback_bullets = "\n".join(f"- {item}" for item in checker_feedback)
        user_prompt = (
            f"User Question:\n{question}\n\n"
            f"Retrieved Policy Chunks:\n{context_text}\n\n"
            f"Your Previous Answer:\n{previous_answer}\n\n"
            f"Agent 2 (Checker) Feedback on what was unsupported or needs fixing:\n{feedback_bullets}\n\n"
            "Revise your answer so every single statement is 100% supported by the retrieved chunks. "
            "Remove any unsupported details. If the chunks do not support an answer, respond with:\n"
            f"{NO_ANSWER_MESSAGE}"
        )
    else:
        user_prompt = (
            f"User Question:\n{question}\n\n"
            f"Retrieved Policy Chunks:\n{context_text}\n\n"
            "Provide a clear, concise answer strictly based on the retrieved chunks above."
        )

    return call_llm(system_prompt, user_prompt, temperature=0.0)


def _parse_checker_json(raw_text: str) -> dict:
    """Parse JSON returned by the Checker agent, handling optional markdown fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)

    try:
        parsed = json.loads(cleaned)
        approved = bool(parsed.get("approved", False))
        claims = parsed.get("claims", [])
        feedback = parsed.get("feedback", [])
        if not isinstance(claims, list):
            claims = []
        if not isinstance(feedback, list):
            feedback = [str(feedback)]
        return {
            "approved": approved,
            "claims": claims,
            "feedback": [str(item) for item in feedback if str(item).strip()],
        }
    except json.JSONDecodeError:
        return {
            "approved": False,
            "claims": [],
            "feedback": [
                "Checker output could not be parsed cleanly. Please ensure every claim is explicitly supported by the retrieved chunks."
            ],
        }


def run_checker(question: str, chunks: list[dict], answer_text: str) -> dict:
    """Agent 2 (Checker): Verify every factual statement in the answer against retrieved chunks."""
    context_text = format_chunks_for_prompt(chunks)

    system_prompt = (
        "You are Agent 2 (Checker) in a strict HR Policy Assistant.\n"
        "Your job is to verify EVERY factual statement in Agent 1's answer ONLY against the retrieved chunks.\n"
        "Rules you MUST follow:\n"
        "1. Do NOT use outside knowledge.\n"
        "2. Inspect every factual statement and citation in Agent 1's answer.\n"
        "3. Classify each statement as one of: 'Supported', 'Partially supported', or 'Unsupported'.\n"
        "4. If Agent 1 states that the policy document does not contain the information needed to answer, "
        "verify whether the retrieved chunks truly lack that information. If they do, set approved=true and feedback=[].\n"
        "5. If ANY statement is 'Partially supported' or 'Unsupported' (or cites a wrong page), "
        "set approved=false and explain clearly in feedback[] what is unsupported.\n"
        "6. Return ONLY valid JSON in this exact structure:\n"
        "{\n"
        '  "approved": true,\n'
        '  "claims": [\n'
        '    {"statement": "...", "status": "Supported", "reason": "..."}\n'
        "  ],\n"
        '  "feedback": []\n'
        "}"
    )

    user_prompt = (
        f"Original User Question:\n{question}\n\n"
        f"Retrieved Policy Chunks:\n{context_text}\n\n"
        f"Agent 1 (Answerer) Answer:\n{answer_text}\n\n"
        "Verify every claim strictly against the retrieved chunks and return JSON only."
    )

    raw_response = call_llm(system_prompt, user_prompt, temperature=0.0)
    return _parse_checker_json(raw_response)


def extract_cited_pages(answer_text: str, chunks: list[dict]) -> list[str]:
    """Extract cited page labels from the answer, or return 'None' if unanswered."""
    if NO_ANSWER_MESSAGE.lower() in answer_text.lower() or SAFE_UNVERIFIED_MESSAGE.lower() in answer_text.lower():
        return []

    pages = sorted({int(match) for match in re.findall(r"Page\s+(\d+)", answer_text, re.IGNORECASE)})
    if pages:
        return [f"Page {p}" for p in pages]

    # Fallback: show pages of retrieved chunks if answer gave content without explicit 'Page N' format
    fallback_pages = sorted({int(c["page"]) for c in chunks if isinstance(c.get("page"), int)})
    return [f"Page {p}" for p in fallback_pages]


def classify_outcome(chunks: list[dict], final_answer: str, approved: bool) -> str:
    """Distinguish between Relevant info found, Insufficient info, and Unrelated question."""
    max_similarity = max((c.get("similarity", 0.0) for c in chunks), default=0.0)
    lowered = final_answer.lower()
    is_refusal = (
        NO_ANSWER_MESSAGE.lower() in lowered
        or SAFE_UNVERIFIED_MESSAGE.lower() in lowered
        or "does not contain" in lowered
    )

    if is_refusal and max_similarity < 0.22:
        return "Completely unrelated question"
    if is_refusal or not approved:
        return "Insufficient information"
    return "Relevant information found"


def run_policy_assistant(question: str) -> dict:
    """Execute the full RAG + Two-Agent Verification pipeline with max 2 revision rounds."""
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        raise ValueError("Please enter a question about the policy.")

    chunks = retrieve_top_chunks(cleaned_question, top_k=config.TOP_K)
    if not chunks:
        return {
            "question": cleaned_question,
            "chunks": [],
            "rounds": [],
            "revision_rounds_used": 0,
            "approved": False,
            "final_answer": NO_ANSWER_MESSAGE,
            "sources": [],
            "outcome_category": "Insufficient information",
            "conversation_log": [
                {"step": "USER QUESTION", "detail": cleaned_question},
                {"step": "RETRIEVER", "detail": "No relevant chunks found in ChromaDB."},
                {"step": "FINAL ANSWER", "detail": NO_ANSWER_MESSAGE},
            ],
        }

    conversation_log = [
        {"step": "USER QUESTION", "detail": cleaned_question},
        {
            "step": "RETRIEVER",
            "detail": (
                f"Top {len(chunks)} chunks retrieved from "
                + ", ".join(f"Page {c['page']} (similarity={c['similarity']:.2f})" for c in chunks)
            ),
        },
    ]

    rounds = []
    feedback = None
    previous_answer = None
    approved = False
    final_answer = NO_ANSWER_MESSAGE

    # Round 0 = initial answer; Rounds 1..MAX_REVISION_ROUNDS = up to 2 revisions
    for round_index in range(config.MAX_REVISION_ROUNDS + 1):
        answer_text = run_answerer(
            question=cleaned_question,
            chunks=chunks,
            previous_answer=previous_answer,
            checker_feedback=feedback,
        )

        step_label = (
            "AGENT 1 — ANSWERER"
            if round_index == 0
            else f"AGENT 1 — REVISED ANSWER (Revision {round_index})"
        )
        conversation_log.append({"step": step_label, "detail": answer_text})

        check_result = run_checker(
            question=cleaned_question,
            chunks=chunks,
            answer_text=answer_text,
        )
        approved = check_result["approved"]
        feedback = check_result["feedback"]

        checker_label = (
            "AGENT 2 — CHECKER"
            if round_index == 0
            else f"AGENT 2 — CHECK (Revision {round_index})"
        )
        status_text = "Supported (Approved)" if approved else "Unsupported / Revision Required"
        conversation_log.append({"step": checker_label, "detail": status_text})

        rounds.append(
            {
                "round": round_index,
                "answer": answer_text,
                "checker": check_result,
            }
        )

        if approved:
            final_answer = answer_text
            break

        previous_answer = answer_text
        if round_index < config.MAX_REVISION_ROUNDS:
            feedback_summary = "; ".join(feedback) if feedback else "Unsupported claim detected."
            conversation_log.append({"step": "FEEDBACK", "detail": feedback_summary})

    # If still rejected after 2 revision rounds, fall back to a safe statement
    if not approved:
        final_answer = (
            f"Answer:\n{SAFE_UNVERIFIED_MESSAGE}\n\n"
            "Source:\nNone (insufficient verified support in retrieved sections)"
        )

    conversation_log.append({"step": "FINAL ANSWER", "detail": final_answer})

    sources = extract_cited_pages(final_answer, chunks)
    outcome_category = classify_outcome(chunks, final_answer, approved)

    return {
        "question": cleaned_question,
        "chunks": chunks,
        "rounds": rounds,
        "revision_rounds_used": max(0, len(rounds) - 1),
        "approved": approved,
        "final_answer": final_answer,
        "sources": sources,
        "outcome_category": outcome_category,
        "conversation_log": conversation_log,
    }
