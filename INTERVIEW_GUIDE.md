# Interview Preparation Guide — RAG Policy Assistant

Simple, natural, interview-ready answers for all 20 core concepts in this project.

---

### 1. What is RAG?
**RAG (Retrieval-Augmented Generation)** is a pattern where, before asking an LLM to answer a question, we first search our own documents to retrieve the most relevant paragraphs and pass only those paragraphs into the LLM prompt. That way, the LLM answers using our verified document instead of relying on its pre-trained memory.

### 2. Why did you use RAG?
Because an LLM trained on the public internet does not know a specific company's internal HR leave rules—or worse, it might guess generic numbers and sound confident. RAG grounds the assistant in our exact policy PDF (`HR India – Leave and Holiday Policy`), keeps answers traceable to page numbers, and avoids retraining or fine-tuning a model.

### 3. What is chunking?
Chunking is splitting a document's text into smaller, manageable pieces (chunks) before storing them in a vector database. In this project, we extract text page-by-page and split each page into `700`-character chunks with a `100`-character overlap.

### 4. Why do we chunk documents?
Two main reasons:
1. **Embedding model limits**: `all-MiniLM-L6-v2` only reads up to 256 tokens at a time, so whole pages or documents would get cut off.
2. **Retrieval precision**: If a user asks about "Casual Leave", we want to retrieve the exact paragraph about Casual Leave rather than a huge block of unrelated rules that would distract the LLM.

### 5. What are embeddings?
Embeddings are lists of numbers (vectors) that represent the *meaning* of a piece of text. Texts with similar meanings—for example, "annual vacation days" and "Privilege Leave: 22 Days per annum"—produce vectors that point in a similar direction, even if they don't share the exact same keywords.

### 6. Why use `all-MiniLM-L6-v2`?
`all-MiniLM-L6-v2` is a lightweight, fast, open-source Sentence Transformers model. It runs locally on CPU with no API cost, converts each chunk into a 384-dimensional vector, and gives strong semantic search quality for English enterprise documents like HR policies.

### 7. What is ChromaDB?
ChromaDB is an open-source, developer-friendly vector database. In this project, it runs locally (`chroma_db/`), stores our chunk text, embeddings, and metadata (`page` and `source`), and lets us query the top 3 closest chunks with cosine similarity.

### 8. Why use a vector database?
A regular SQL database or keyword search looks for exact word matches. A vector database indexes semantic embeddings so we can search by *meaning*—for example, matching "medical proof for sickness" to "Medical Certificate / Doctor's prescription"—and persist those vectors on disk so we don't re-embed the PDF on every question.

### 9. How does retrieval work?
When the user submits a question, we embed the question using the exact same `all-MiniLM-L6-v2` model, then ask ChromaDB to compare that query vector against all stored chunk vectors using cosine distance and return the 3 closest matches along with their metadata (`page`, `source`).

### 10. Why retrieve top 3 chunks?
Top 3 is a sweet spot for a 5-page policy: it gives enough context when a rule spans adjacent chunks or sections, while keeping the prompt short, focused, fast, and cheap in tokens. Sending too many chunks adds noise and increases the chance of the LLM mixing up rules.

### 11. What is Agent 1?
**Agent 1 (Answerer)** is the responder agent. It receives the user's question and the top 3 retrieved chunks, and its prompt forces it to answer **only** from those chunks, cite page numbers for every factual claim, and say *"The provided policy document does not contain information needed to answer this question."* if the evidence isn't there.

### 12. What is Agent 2?
**Agent 2 (Checker)** is the verification agent. It receives the original question, the same top 3 chunks, and Agent 1's draft answer. Its sole job is to check every single factual statement in Agent 1's answer against the chunks—marking each claim as Supported, Partially supported, or Unsupported—and return structured JSON (`approved` + `feedback`).

### 13. Why do we need the Checker?
Even with a strict prompt, a single LLM call can occasionally extrapolate, round a number differently, or pull in outside assumptions. Separating generation (Answerer) from verification (Checker) creates an independent second pass that catches unsupported claims before the user ever sees the answer.

### 14. What happens when an answer is unsupported?
If the Checker finds any unsupported or partially supported claim, it sets `"approved": false` and returns specific feedback explaining what was wrong. That feedback and the previous draft are sent back to the Answerer, which revises the answer to remove or fix the unsupported statements, and the Checker verifies it again.

### 15. Why maximum 2 revision rounds?
Limiting revisions to 2 rounds prevents infinite loops, keeps latency and API usage predictable, and ensures the app always terminates cleanly. If the Checker still cannot approve the answer after 2 revision rounds, the system refuses to guess and returns a safe statement that the document does not provide sufficient verified support.

### 16. How does the system prevent hallucination?
Through **four layers of defense**:
1. **Strict grounding via RAG**: Only the top 3 retrieved chunks are provided (not general world knowledge).
2. **Low temperature (`0.0`)**: Makes the LLM deterministic rather than creative.
3. **Explicit refusal instruction**: Both agents are instructed to refuse when evidence is missing.
4. **Two-agent verification loop**: Agent 2 inspects every claim against the retrieved chunks and forces a revision or safe fallback if anything isn't backed by the text.

### 17. What happens if the document doesn't contain the answer?
The system does **not** make up an answer. Either Agent 1 immediately outputs `"The provided policy document does not contain information needed to answer this question."` (which Agent 2 approves), or if Agent 1 tried to guess, Agent 2 rejects it and forces a grounded refusal. The UI also distinguishes between *Relevant information found*, *Insufficient information*, and *Completely unrelated question* based on retrieval similarity and verification outcome.

### 18. Why store page numbers?
Storing `"page": <number>` in ChromaDB metadata lets the system cite exact page numbers in every answer and show the user which page each retrieved chunk came from. That makes the assistant auditable—an employee or HR reviewer can open `data/policy.pdf` to that exact page and verify the rule in seconds.

### 19. Why not send the entire PDF directly to the LLM?
For a 5-page PDF it might fit in today's context window, but:
1. Real enterprise policy libraries are dozens or hundreds of pages, which won't fit cheaply or quickly.
2. Sending everything increases latency, token cost, and "lost in the middle" attention errors.
3. Retrieval gives us exact source chunks with page metadata so the Checker can verify claims tightly.

### 20. What would you improve in a production version?
- **Table-aware PDF parsing** (e.g., `pdfplumber` or `PyMuPDF` layout extraction) so multi-column HR tables always preserve row-to-column alignment.
- **Hybrid search** (combining semantic vector search with BM25 keyword search) so exact policy codes like `KB0044163` or `LOP>1` match accurately.
- **Multi-document support** with document-level metadata filters (e.g., Parenting Benefits Policy alongside Leave Policy).
- **Automated evaluation suite** (RAGAS / golden Q&A test set) and structured logging/observability in production.
