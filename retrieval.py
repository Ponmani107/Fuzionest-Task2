"""Vector retrieval module for querying the top-K relevant policy chunks from ChromaDB."""

from pathlib import Path
import chromadb

import config

# Module-level cache so repeated queries do not reload the embedding model
_embedding_model = None


def get_embedding_model():
    """Load and cache the SentenceTransformer embedding model (local cache first)."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer

        try:
            _embedding_model = SentenceTransformer(config.EMBEDDING_MODEL, local_files_only=True)
        except Exception:
            _embedding_model = SentenceTransformer(config.EMBEDDING_MODEL)
    return _embedding_model


def get_collection(chroma_dir: Path = config.CHROMA_DIR):
    """Connect to ChromaDB and return the policy_documents collection."""
    if not chroma_dir.exists():
        raise RuntimeError(
            "ChromaDB directory not found. Please run 'python ingest.py' first to index the policy PDF."
        )

    try:
        client = chromadb.PersistentClient(path=str(chroma_dir))
        existing_names = [col.name for col in client.list_collections()]
        if config.COLLECTION_NAME not in existing_names:
            raise RuntimeError(
                f"Collection '{config.COLLECTION_NAME}' does not exist yet. "
                "Please run 'python ingest.py' first."
            )
        collection = client.get_collection(name=config.COLLECTION_NAME)
        if collection.count() == 0:
            raise RuntimeError(
                f"Collection '{config.COLLECTION_NAME}' is empty. "
                "Please run 'python ingest.py' to populate it."
            )
        return collection
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Failed to access ChromaDB: {exc}") from exc


def retrieve_top_chunks(question: str, top_k: int = config.TOP_K) -> list[dict]:
    """Embed the user question and retrieve the top-K most relevant policy chunks."""
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        raise ValueError("Please enter a non-empty question.")

    collection = get_collection()
    model = get_embedding_model()

    query_embedding = model.encode([cleaned_question], show_progress_bar=False).tolist()
    n_results = min(top_k, collection.count())

    try:
        results = collection.query(
            query_embeddings=query_embedding,
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        raise RuntimeError(f"ChromaDB query failed: {exc}") from exc

    ids = results.get("ids", [[]])[0]
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    chunks = []
    for chunk_id, doc_text, meta, dist in zip(ids, documents, metadatas, distances):
        cosine_distance = float(dist)
        similarity = round(max(0.0, 1.0 - cosine_distance), 4)
        chunks.append(
            {
                "id": chunk_id,
                "text": doc_text,
                "page": meta.get("page", "Unknown"),
                "source": meta.get("source", config.PDF_SOURCE_NAME),
                "distance": round(cosine_distance, 4),
                "similarity": similarity,
            }
        )

    return chunks


def format_chunks_for_prompt(chunks: list[dict]) -> str:
    """Format retrieved chunks with explicit source and page labels for LLM prompts."""
    if not chunks:
        return "No chunks retrieved."

    formatted_parts = []
    for index, chunk in enumerate(chunks, start=1):
        formatted_parts.append(
            f"[Chunk {index} | Source: {chunk['source']} | Page {chunk['page']}]\n"
            f"{chunk['text']}"
        )
    return "\n\n---\n\n".join(formatted_parts)
