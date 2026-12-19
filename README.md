# Policy Assistant — RAG + Two-Agent Verification

## 1. Problem

Organizations maintain HR and leave policy documents that employees frequently query (e.g., leave entitlements, carry-forward caps, medical certificate rules, or encashment conditions). Standard LLM chatbots can hallucinate policy numbers or rely on generic outside assumptions.

This application answers questions **strictly from a real policy PDF** using **Retrieval-Augmented Generation (RAG)** and verifies every generated answer against the retrieved evidence using **two AI agents** before presenting the final response.

---

## 2. Architecture

```text
PDF (data/policy.pdf)
 ↓
Text Extraction (page-by-page with page numbers)
 ↓
Chunking (size = 700 chars, overlap = 100 chars)
 ↓
Embeddings (sentence-transformers/all-MiniLM-L6-v2)
 ↓
ChromaDB (collection: policy_documents)
 ↓
User Question
 ↓
Top 3 Retrieval (most relevant chunks + page metadata)
 ↓
Agent 1 — Answerer (answers strictly from retrieved chunks + citations)
 ↓
Agent 2 — Checker (verifies every factual claim against the same chunks)
 ↓
Revision if needed (up to 2 rounds maximum)
 ↓
Final Answer + Sources
```

---

## 3. Technologies

- **Python**: Core programming language for ingestion, retrieval, agent orchestration, and UI.
- **ChromaDB**: Lightweight local vector database storing chunk text, embeddings, page numbers, and source filenames.
- **Sentence Transformers (`all-MiniLM-L6-v2`)**: Free, fast, local embedding model that converts text into 384-dimensional semantic vectors.
- **Groq API (`openai/gpt-oss-120b`)**: Free-tier LLM API used by both the Answerer and Checker agents (isolated in `call_llm()` inside `agents.py` so the provider can be changed easily).
- **pypdf**: Extracts text page-by-page from the PDF while preserving page numbers.
- **Frontend**: Clean **HTML + CSS + Vanilla JavaScript** dashboard (`templates/index.html`, `static/style.css`, `static/script.js`) for Flask (`POST /ask`), plus a **Streamlit** UI (`app.py`).
- **Streamlit**: Clean, interactive web UI to ask questions, inspect top 3 retrieved chunks, view the two-agent conversation log, and see final verified answers.

---

## 4. How RAG Works

### What is Chunking, Why is it Necessary, and Why is Overlap Useful?
- **What chunking means**: Splitting a long document into smaller, focused passages (here, `700` characters per chunk with `100` characters overlap, processed page-by-page).
- **Why chunking is necessary**: Embedding models like `all-MiniLM-L6-v2` have a finite token window (256 tokens), and retrieving small focused passages gives the LLM exact evidence instead of diluting relevant facts inside whole pages.
- **Why overlap is useful**: Repeating the last `100` characters of one chunk at the start of the next prevents important rules or sentences (like a leave entitlement and its condition) from being split awkwardly across a boundary.

### Embeddings
Each chunk is passed through `all-MiniLM-L6-v2` to produce a numerical vector that captures semantic meaning (so "annual vacation days" matches "Privilege Leave: 22 Days per annum").

### Vector Database (ChromaDB)
ChromaDB persists all chunk texts, embeddings, and metadata (`{"page": 2, "source": "policy.pdf"}`) locally inside `chroma_db/` using cosine similarity.

### Retrieval
When a user asks a question, the question is embedded with the same model and ChromaDB returns the **top 3 most relevant chunks**.

### Generation & Verification
Only those 3 chunks are sent to Agent 1 (Answerer) to draft an answer with page citations, and then Agent 2 (Checker) checks every claim against the same 3 chunks.

---

## 5. Two-Agent Design

- **Agent 1 — Answerer**: Receives the user question and the top 3 retrieved chunks. It must answer strictly from those chunks, cite page numbers, and refuse if the policy does not contain the answer.
- **Agent 2 — Checker**: Receives the original question, the same top 3 chunks, and Agent 1's draft answer. It checks every factual claim as **Supported**, **Partially supported**, or **Unsupported** using zero outside knowledge.

### Why the Checker is Needed
A single LLM call can occasionally extrapolate, merge two clauses incorrectly, or state numbers not present in the context. Having a dedicated Checker agent enforces an independent verification step and triggers up to **2 revision rounds** if any claim lacks support.

---

## 6. Source Document

This system uses a real, publicly available corporate HR policy PDF (5 pages) as its knowledge source:

- **Document Name**: HR India – Leave and Holiday Policy (PIL)
- **Organization / Source**: AstraZeneca India
- **Public URL**: https://www.astrazeneca.in/content/dam/az-in/II-2024/Leave-and-Holiday-Policy.pdf
- **Number of Pages**: 5 pages
- **Date Accessed**: December 18, 2026
- **Local File Path**: `data/policy.pdf`

---

## 7. Installation

Create and activate a virtual environment, then install dependencies:

```bash
python -m venv venv
```

**Windows (PowerShell / CMD):**
```bash
venv\Scripts\activate
```

**macOS / Linux:**
```bash
source venv/bin/activate
```

Install the required packages:
```bash
pip install -r requirements.txt
```

---

## 8. Environment Variables

1. Copy `.env.example` to `.env`:
   ```bash
   copy .env.example .env
   ```
   *(On macOS/Linux: `cp .env.example .env`)*
2. Get a free Groq API key from [https://console.groq.com/keys](https://console.groq.com/keys).
3. Open `.env` and replace the placeholder with your real key:
   ```env
   LLM_API_KEY=gsk_your_actual_key_here
   LLM_MODEL=openai/gpt-oss-120b
   ```

Never commit `.env` to GitHub (it is listed in `.gitignore`).

---

## 9. Ingest the Document

Run the ingestion script once (or whenever `data/policy.pdf` changes):

```bash
python ingest.py
```

This extracts all 5 pages, creates overlapping chunks with page metadata, generates embeddings via `all-MiniLM-L6-v2`, and saves them into `chroma_db/`.

---

## 10. Run the Application

### Option A: Streamlit UI
```bash
streamlit run app.py
```
Then open the local URL shown in your terminal (usually `http://localhost:8501`).

### Option B: Flask + HTML/CSS/JS Frontend
Serve `templates/index.html` and `static/` from your Flask app with a `POST /ask` endpoint that calls `run_policy_assistant(question)` from `agents.py`, then open `http://127.0.0.1:5000`.

---

## 11. Example Questions (for Demo)

1. **Question 1 (Clearly answered — Page 2):**
   > *"How many days of Privilege Leave and Casual/Sick Leave are employees entitled to per annum?"*
   - **Expected behavior**: Retrieves Page 2, states **22 days per annum** for Privilege Leave and **12 days per annum** for Casual Leave/Sick Leave, cites Page 2, and Checker approves on Round 0.

2. **Question 2 (Clearly answered — Page 4):**
   > *"What are the rules for Leave Carry forward and Leave Encashment?"*
   - **Expected behavior**: Retrieves Page 4, states that unused Privilege Leave can be carried forward up to a maximum of **90 days** (excess lapses automatically) and accumulated Earned Leave can be encashed only upon resignation/termination based on basic salary subject to prevailing tax laws, cites Page 4, and Checker approves.

3. **Question 3 (Not answered by the policy):**
   > *"What is the monthly Work From Home internet reimbursement allowance in this policy?"*
   - **Expected behavior**: System detects that the policy does not contain this information, clearly responds: *"The provided policy document does not contain information needed to answer this question."*, lists Sources as `None`, and does not hallucinate.

---

## 12. Limitations

- **Table layout sensitivity**: PDF table extraction with `pypdf` reads cells sequentially; very complex multi-column tables can occasionally lose visual grid alignment.
- **Fixed Top-3 retrieval**: Always retrieving 3 chunks keeps the pipeline simple and explainable, though questions spanning more than 3 separate sections may miss a 4th relevant chunk.
- **Cross-referenced policies**: Some rows in AstraZeneca's policy explicitly defer details to another document (e.g., *"Maternity/Adoption Leave: As per Parenting Benefits Policy"*), which is outside this single 5-page PDF.
- **Single-document scope**: Built specifically for one policy PDF (`data/policy.pdf`) rather than multi-tenant document management.
