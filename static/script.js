/**
 * Policy Assistant Frontend Controller
 * Communicates with Flask backend via POST /ask and renders the RAG + Two-Agent dashboard.
 */

const LOADING_MESSAGES = [
  "Retrieving relevant information...",
  "Generating answer...",
  "Checking answer...",
  "Preparing final response...",
];

const CHUNK_PREVIEW_LIMIT = 260;

const askForm = document.getElementById("ask-form");
const questionInput = document.getElementById("question-input");
const askBtn = document.getElementById("ask-btn");
const clearBtn = document.getElementById("clear-btn");
const chipButtons = document.querySelectorAll(".chip-btn");

const errorBanner = document.getElementById("error-banner");
const errorTitle = document.getElementById("error-title");
const errorMessage = document.getElementById("error-message");

const loadingSection = document.getElementById("loading-section");
const loadingStepText = document.getElementById("loading-step-text");
const progressItems = document.querySelectorAll(".progress-item");

const resultsSection = document.getElementById("results-section");
const displayQuestion = document.getElementById("display-question");

const finalAnswerCard = document.getElementById("final-answer-card");
const finalStatusBadge = document.getElementById("final-status-badge");
const notFoundNotice = document.getElementById("not-found-notice");
const finalAnswerBody = document.getElementById("final-answer-body");
const finalSourcesList = document.getElementById("final-sources-list");

const answererBody = document.getElementById("answerer-body");
const answererSourcesList = document.getElementById("answerer-sources-list");

const checkerStatusBadge = document.getElementById("checker-status-badge");
const checkerFeedbackWrap = document.getElementById("checker-feedback-wrap");
const checkerFeedbackList = document.getElementById("checker-feedback-list");
const checkerApprovedNote = document.getElementById("checker-approved-note");

const revisionSection = document.getElementById("revision-section");
const revisionFirstPass = document.getElementById("revision-first-pass");
const revisionList = document.getElementById("revision-list");

const chunksGrid = document.getElementById("chunks-grid");

let loadingTimer = null;

function showError(title, message) {
  errorTitle.textContent = title;
  errorMessage.textContent = message;
  errorBanner.classList.remove("hidden");
}

function hideError() {
  errorBanner.classList.add("hidden");
}

function setLoading(isLoading) {
  if (loadingTimer) {
    clearInterval(loadingTimer);
    loadingTimer = null;
  }

  askBtn.disabled = isLoading;
  clearBtn.disabled = isLoading;
  questionInput.disabled = isLoading;

  if (!isLoading) {
    loadingSection.classList.add("hidden");
    return;
  }

  let stepIndex = 0;
  updateLoadingStep(stepIndex);
  loadingSection.classList.remove("hidden");

  loadingTimer = setInterval(() => {
    if (stepIndex < LOADING_MESSAGES.length - 1) {
      stepIndex += 1;
      updateLoadingStep(stepIndex);
    }
  }, 1400);
}

function updateLoadingStep(activeIndex) {
  loadingStepText.textContent = LOADING_MESSAGES[activeIndex];
  progressItems.forEach((item, idx) => {
    item.classList.remove("active", "done");
    if (idx < activeIndex) {
      item.classList.add("done");
    } else if (idx === activeIndex) {
      item.classList.add("active");
    }
  });
}

/**
 * Normalize backend JSON so the UI works seamlessly with the standard /ask contract
 * as well as alternate field names (e.g., chunks/rounds from Python RAG pipelines).
 */
function normalizeApiResponse(raw, fallbackQuestion) {
  if (!raw || typeof raw !== "object") {
    throw new Error("Invalid response format received from server.");
  }

  const chunksSource = Array.isArray(raw.retrieved_chunks)
    ? raw.retrieved_chunks
    : Array.isArray(raw.chunks)
      ? raw.chunks
      : [];

  const retrievedChunks = chunksSource.slice(0, 3).map((chunk) => ({
    page: chunk && chunk.page !== undefined ? chunk.page : "?",
    text: chunk && typeof chunk.text === "string" ? chunk.text : "",
  }));

  const rounds = Array.isArray(raw.rounds) ? raw.rounds : null;
  const firstRound = rounds && rounds.length > 0 ? rounds[0] : null;

  const answererObj = raw.answerer && typeof raw.answerer === "object" ? raw.answerer : {};
  const answererText =
    typeof answererObj.answer === "string"
      ? answererObj.answer
      : firstRound && typeof firstRound.answer === "string"
        ? firstRound.answer
        : typeof raw.final_answer === "string"
          ? raw.final_answer
          : "";

  const answererSources = Array.isArray(answererObj.sources)
    ? answererObj.sources
    : Array.isArray(raw.sources)
      ? raw.sources
      : [];

  const checkerObj = raw.checker && typeof raw.checker === "object" ? raw.checker : {};
  const lastRound = rounds && rounds.length > 0 ? rounds[rounds.length - 1] : null;
  const lastRoundChecker = lastRound && lastRound.checker ? lastRound.checker : {};

  const approved =
    typeof checkerObj.approved === "boolean"
      ? checkerObj.approved
      : typeof raw.approved === "boolean"
        ? raw.approved
        : typeof lastRoundChecker.approved === "boolean"
          ? lastRoundChecker.approved
          : false;

  const feedback = Array.isArray(checkerObj.feedback)
    ? checkerObj.feedback
    : Array.isArray(lastRoundChecker.feedback)
      ? lastRoundChecker.feedback
      : [];

  let revisions = null;
  if (Array.isArray(raw.revisions)) {
    revisions = raw.revisions;
  } else if (rounds) {
    revisions = rounds.length > 1
      ? rounds.map((r, idx) => ({
          round: idx + 1,
          answer: r.answer || "",
          approved: Boolean(r.checker && r.checker.approved),
          feedback: (r.checker && Array.isArray(r.checker.feedback) && r.checker.feedback) || [],
        }))
      : [];
  }

  return {
    question: typeof raw.question === "string" && raw.question.trim() ? raw.question : fallbackQuestion,
    retrieved_chunks: retrievedChunks,
    answerer: {
      answer: answererText,
      sources: answererSources,
    },
    checker: {
      approved,
      feedback,
    },
    revisions,
    final_answer: typeof raw.final_answer === "string" ? raw.final_answer : answererText,
    sources: Array.isArray(raw.sources) ? raw.sources : [],
    outcome_category: typeof raw.outcome_category === "string" ? raw.outcome_category : "",
  };
}

function isNotFoundAnswer(data) {
  const text = (data.final_answer || "").toLowerCase();
  const outcome = (data.outcome_category || "").toLowerCase();
  return (
    text.includes("does not contain") ||
    text.includes("not found in policy") ||
    text.includes("information not available") ||
    text.includes("insufficient verified support") ||
    outcome.includes("insufficient") ||
    outcome.includes("unrelated")
  );
}

function renderSourcePills(container, sources) {
  container.innerHTML = "";
  const validSources = (sources || []).filter((s) => s !== null && s !== undefined && String(s).trim() !== "");

  if (validSources.length === 0) {
    const emptyPill = document.createElement("span");
    emptyPill.className = "source-pill source-pill-empty";
    emptyPill.textContent = "None";
    container.appendChild(emptyPill);
    return;
  }

  validSources.forEach((src) => {
    const pill = document.createElement("span");
    pill.className = "source-pill";
    pill.textContent = String(src);
    container.appendChild(pill);
  });
}

function renderFinalAnswer(data) {
  const notFound = isNotFoundAnswer(data);
  const verified = data.checker.approved === true && !notFound;

  finalAnswerCard.classList.remove("is-verified", "is-warning");
  finalStatusBadge.classList.remove("badge-verified", "badge-warning");

  if (notFound) {
    finalAnswerCard.classList.add("is-warning");
    finalStatusBadge.classList.add("badge-warning");
    finalStatusBadge.textContent = "Information not found in policy";
    notFoundNotice.classList.remove("hidden");
  } else if (verified) {
    finalAnswerCard.classList.add("is-verified");
    finalStatusBadge.classList.add("badge-verified");
    finalStatusBadge.textContent = "✓ Verified against policy";
    notFoundNotice.classList.add("hidden");
  } else {
    finalAnswerCard.classList.add("is-warning");
    finalStatusBadge.classList.add("badge-warning");
    finalStatusBadge.textContent = "⚠ Revision required";
    notFoundNotice.classList.add("hidden");
  }

  finalAnswerBody.textContent =
    data.final_answer || "The provided policy document does not contain enough information to answer this question.";
  renderSourcePills(finalSourcesList, notFound ? [] : data.sources);
}

function renderAgents(data) {
  // Agent 1 — Answerer
  answererBody.textContent = data.answerer.answer || "No draft answer returned.";
  renderSourcePills(answererSourcesList, data.answerer.sources);

  // Agent 2 — Checker
  checkerStatusBadge.classList.remove("badge-verified", "badge-warning");
  if (data.checker.approved) {
    checkerStatusBadge.classList.add("badge-verified");
    checkerStatusBadge.textContent = "✓ APPROVED";
  } else {
    checkerStatusBadge.classList.add("badge-warning");
    checkerStatusBadge.textContent = "⚠ REVISION REQUIRED";
  }

  checkerFeedbackList.innerHTML = "";
  if (data.checker.feedback && data.checker.feedback.length > 0) {
    data.checker.feedback.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = String(item);
      checkerFeedbackList.appendChild(li);
    });
    checkerFeedbackWrap.classList.remove("hidden");
    checkerApprovedNote.classList.add("hidden");
  } else {
    checkerFeedbackWrap.classList.add("hidden");
    if (data.checker.approved) {
      checkerApprovedNote.classList.remove("hidden");
    } else {
      checkerApprovedNote.classList.add("hidden");
    }
  }
}

function renderRevisions(revisions) {
  revisionList.innerHTML = "";

  if (revisions === null) {
    revisionSection.classList.add("hidden");
    return;
  }

  revisionSection.classList.remove("hidden");

  if (revisions.length === 0) {
    revisionFirstPass.classList.remove("hidden");
    return;
  }

  revisionFirstPass.classList.add("hidden");

  revisions.forEach((rev, index) => {
    const roundNumber = rev.round !== undefined ? rev.round : index + 1;
    const isApproved = Boolean(rev.approved);
    const feedbackItems = Array.isArray(rev.feedback)
      ? rev.feedback
      : rev.feedback
        ? [rev.feedback]
        : [];

    const item = document.createElement("div");
    item.className = "revision-item";

    const header = document.createElement("div");
    header.className = "revision-item-header";

    const title = document.createElement("strong");
    title.textContent = `Round ${roundNumber}`;

    const badge = document.createElement("span");
    badge.className = `status-badge ${isApproved ? "badge-verified" : "badge-warning"}`;
    badge.textContent = isApproved ? "Approved" : "Revision required";

    header.appendChild(title);
    header.appendChild(badge);
    item.appendChild(header);

    if (rev.answer) {
      const ansField = document.createElement("div");
      ansField.className = "revision-field";
      const label = document.createElement("strong");
      label.textContent = "Answerer";
      const text = document.createElement("div");
      text.className = "revision-text";
      text.textContent = rev.answer;
      ansField.appendChild(label);
      ansField.appendChild(text);
      item.appendChild(ansField);
    }

    if (feedbackItems.length > 0) {
      const fbField = document.createElement("div");
      fbField.className = "revision-field";
      const label = document.createElement("strong");
      label.textContent = "Feedback";
      const text = document.createElement("div");
      text.className = "revision-text";
      text.textContent = feedbackItems.join(" ");
      fbField.appendChild(label);
      fbField.appendChild(text);
      item.appendChild(fbField);
    }

    revisionList.appendChild(item);
  });
}

function renderRetrievedChunks(chunks) {
  chunksGrid.innerHTML = "";

  if (!chunks || chunks.length === 0) {
    const empty = document.createElement("p");
    empty.className = "muted-meta";
    empty.textContent = "No policy chunks were returned for this query.";
    chunksGrid.appendChild(empty);
    return;
  }

  chunks.forEach((chunk, index) => {
    const card = document.createElement("article");
    card.className = "chunk-card";

    const header = document.createElement("div");
    header.className = "chunk-card-header";

    const title = document.createElement("span");
    title.className = "chunk-title";
    title.textContent = `Source ${index + 1}`;

    const pageBadge = document.createElement("span");
    pageBadge.className = "page-badge";
    pageBadge.textContent = `Page ${chunk.page}`;

    header.appendChild(title);
    header.appendChild(pageBadge);
    card.appendChild(header);

    const fullText = chunk.text || "";
    const isLong = fullText.length > CHUNK_PREVIEW_LIMIT;
    const textEl = document.createElement("p");
    textEl.className = "chunk-text";
    textEl.textContent = isLong ? `${fullText.slice(0, CHUNK_PREVIEW_LIMIT)}...` : fullText;
    card.appendChild(textEl);

    if (isLong) {
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "toggle-text-btn";
      toggleBtn.textContent = "Show full text";
      toggleBtn.setAttribute("aria-expanded", "false");

      toggleBtn.addEventListener("click", () => {
        const expanded = toggleBtn.getAttribute("aria-expanded") === "true";
        if (expanded) {
          textEl.textContent = `${fullText.slice(0, CHUNK_PREVIEW_LIMIT)}...`;
          toggleBtn.textContent = "Show full text";
          toggleBtn.setAttribute("aria-expanded", "false");
        } else {
          textEl.textContent = fullText;
          toggleBtn.textContent = "Show less";
          toggleBtn.setAttribute("aria-expanded", "true");
        }
      });
      card.appendChild(toggleBtn);
    }

    chunksGrid.appendChild(card);
  });
}

function renderResults(data) {
  displayQuestion.textContent = data.question;
  renderFinalAnswer(data);
  renderAgents(data);
  renderRevisions(data.revisions);
  renderRetrievedChunks(data.retrieved_chunks);

  resultsSection.classList.remove("hidden");
  resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function handleAskSubmit(event) {
  event.preventDefault();
  hideError();

  const question = questionInput.value.trim();
  if (!question) {
    showError("Please enter a question.", "Type a question about the policy before submitting.");
    questionInput.focus();
    return;
  }

  resultsSection.classList.add("hidden");
  setLoading(true);

  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ question }),
    });

    if (!response.ok) {
      const errorText = await response.text().catch(() => "");
      console.error("Backend returned HTTP error:", response.status, errorText);
      throw new Error(`Server responded with status ${response.status}`);
    }

    let payload;
    try {
      payload = await response.json();
    } catch (parseErr) {
      console.error("Failed to parse JSON response from /ask:", parseErr);
      throw new Error("Invalid JSON returned by server.");
    }

    const normalized = normalizeApiResponse(payload, question);
    renderResults(normalized);
  } catch (err) {
    console.error("Policy Assistant request failed:", err);
    showError("Unable to process the question.", "Please try again.");
  } finally {
    setLoading(false);
  }
}

function handleClear() {
  questionInput.value = "";
  hideError();
  resultsSection.classList.add("hidden");
  setLoading(false);
  questionInput.focus();
}

askForm.addEventListener("submit", handleAskSubmit);
clearBtn.addEventListener("click", handleClear);

chipButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    const suggested = btn.getAttribute("data-question") || btn.textContent.trim();
    questionInput.value = suggested;
    hideError();
    questionInput.focus();
  });
});
