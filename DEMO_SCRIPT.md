# Demo Script (5–8 Minute Screen Recording)

A natural, conversational walkthrough for your Fuzionest Task 2 demo video.

---

### Part 1: Briefly Explain the Problem (~45 seconds)
> "Hi, I'm demonstrating my Policy Assistant built with RAG and a two-agent verification workflow. The problem it solves is simple: employees often ask questions about HR leave policies, and normal AI chatbots can hallucinate or guess numbers from general training data. My goal was to build a clean, explainable assistant that answers strictly from a real company leave policy PDF and checks its own answer before showing it to the user."

*(Show `data/policy.pdf` or the app header mentioning AstraZeneca India's 5-page HR Leave and Holiday Policy.)*

---

### Part 2: Explain the Architecture (~60 seconds)
> "Let's quickly look at the architecture in `README.md` and the codebase. First, `ingest.py` reads the 5-page PDF page-by-page, splits it into chunks, generates embeddings with `all-MiniLM-L6-v2`, and saves everything in ChromaDB. Then at query time in `app.py` and `agents.py`, the user's question retrieves the top 3 most relevant chunks. Agent 1—the Answerer—drafts an answer using only those 3 chunks with page citations. Next, Agent 2—the Checker—verifies every single factual claim against the same 3 chunks. If anything is unsupported, it sends feedback back to the Answerer for up to 2 revision rounds before returning the final answer and sources."

---

### Part 3: Explain Chunking, Embeddings & ChromaDB (~60 seconds)
> "Briefly on how the ingestion works in `ingest.py` and `config.py`: we extract text page-by-page using `pypdf` so we never lose the page number. We split text into 700-character chunks with a 100-character overlap—chunking keeps each passage focused and fits cleanly inside `all-MiniLM-L6-v2`'s 256-token window, while overlap prevents sentences from being cut in half across boundaries. Each chunk is embedded into a 384-dimensional vector and stored in ChromaDB inside the `policy_documents` collection along with `page` and `source` metadata."

*(Optionally show `python ingest.py` output in the terminal: 5 pages extracted, 14 chunks stored in ChromaDB.)*

---

### Part 4: Ask Question 1 — Clearly Answered by the Policy (~60 seconds)
Click **Demo Q1** (or type):
> *"How many days of Privilege Leave and Casual/Sick Leave are employees entitled to per annum?"*

Click **ASK**. While/after it runs, walk through the UI:
> "Here you can see the Retriever fetched the top 3 chunks—including Page 2 with the exact leave table. Agent 1 answered strictly from Page 2: Privilege Leave is 22 days per annum, and Casual/Sick Leave is 12 days per annum. Agent 2—the Checker—verified every statement against the retrieved chunks and approved it on the first round."

---

### Part 5: Ask Question 2 — Another Policy Question (~60 seconds)
Click **Demo Q2** (or type):
> *"What are the rules for Leave Carry forward and Leave Encashment?"*

Click **ASK**. Walk through the UI:
> "For Question 2, the Retriever pulled Page 4 where Leave Carry forward and Leave Encashment are defined. Agent 1 explains the 90-day carry-forward cap for Privilege Leave and that encashment of Earned Leave is only allowed on resignation or termination based on basic salary. Again, we see the exact Page 4 source citation and the Checker's verification."

---

### Part 6: Ask Question 3 — Out-of-Document Question (~60 seconds)
Click **Demo Q3** (or type):
> *"What is the monthly Work From Home internet reimbursement allowance in this policy?"*

Click **ASK**. Point out the result:
> "Now let's test a question that is NOT in the policy document. Even though ChromaDB always returns the top 3 closest chunks, none of them mention an internet reimbursement allowance. Instead of inventing a rupee amount, the system clearly responds: 'The provided policy document does not contain information needed to answer this question.' And the Sources section says None."

---

### Part 7: Show the Answerer & Checker Conversation (~45 seconds)
Scroll down to the **Agent 1 — Answerer** and **Agent 2 — Checker** columns:
> "Here we can see the side-by-side output of Agent 1 (Answerer) and Agent 2 (Checker), including the claim-by-claim verification expander, whether any revision round was triggered, and how the flow enforces a maximum of 2 revision rounds so it never loops infinitely."

---

### Part 8: Explain Why the System Does Not Hallucinate (~45 seconds)
> "To summarize why this system avoids hallucination: first, it uses RAG so the LLM only sees the top 3 verified policy chunks instead of guessing from memory; second, we run the LLM at temperature 0.0; third, both agents have explicit refusal rules for missing information; and fourth, Agent 2 independently checks every factual statement against the retrieved text with a strict 2-round revision cap. Thank you for watching!"
