"""PDF ingestion pipeline: extract text per page, chunk, embed, and store in ChromaDB."""

from pathlib import Path
import chromadb
from pypdf import PdfReader

import config
from retrieval import get_embedding_model


def extract_pages(pdf_path: Path) -> list[dict]:
    """Load the PDF and extract cleaned text along with its 1-based page number."""
    if not pdf_path.exists():
        raise FileNotFoundError(
            f"Policy PDF not found at '{pdf_path}'. "
            "Please place the PDF inside data/policy.pdf and try again."
        )

    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:
        raise RuntimeError(f"Failed to read PDF file '{pdf_path}': {exc}") from exc

    if len(reader.pages) == 0:
        raise ValueError(f"The PDF file '{pdf_path}' has 0 pages.")

    pages = []
    for index, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        # Normalize extra whitespace while preserving line breaks for readability
        lines = [" ".join(line.split()) for line in raw_text.splitlines()]
        cleaned_text = "\n".join(line for line in lines if line).strip()
        if cleaned_text:
            pages.append({"page": index, "text": cleaned_text})

    if not pages:
        raise ValueError(
            f"No readable text could be extracted from '{pdf_path}'. "
            "The PDF may be empty or scanned as images without OCR text."
        )

    return pages


def chunk_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split text into overlapping character chunks without cutting words mid-way."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size.")

    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)

        # Prefer breaking at a newline or space so words stay intact
        if end < text_length:
            split_at = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if split_at > start + chunk_size // 2:
                end = split_at

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        # Move forward while keeping the requested overlap
        next_start = end - chunk_overlap
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks


def build_chunks(pages: list[dict], source_name: str) -> list[dict]:
    """Create chunk records from extracted pages while preserving page metadata."""
    all_chunks = []
    for page_info in pages:
        page_num = page_info["page"]
        page_chunks = chunk_text(
            page_info["text"],
            chunk_size=config.CHUNK_SIZE,
            chunk_overlap=config.CHUNK_OVERLAP,
        )
        for idx, chunk in enumerate(page_chunks):
            all_chunks.append(
                {
                    "id": f"page_{page_num}_chunk_{idx}",
                    "text": chunk,
                    "metadata": {
                        "page": page_num,
                        "source": source_name,
                        "chunk_index": idx,
                    },
                }
            )
    return all_chunks


def ingest_pdf(
    pdf_path: Path = config.PDF_PATH,
    chroma_dir: Path = config.CHROMA_DIR,
) -> dict:
    """Run the full ingestion pipeline and return summary statistics."""
    pages = extract_pages(pdf_path)
    chunks = build_chunks(pages, source_name=config.PDF_SOURCE_NAME)

    print(f"Loaded {len(pages)} pages from {pdf_path.name}.")
    print(f"Created {len(chunks)} chunks (size={config.CHUNK_SIZE}, overlap={config.CHUNK_OVERLAP}).")

    print(f"Loading embedding model: {config.EMBEDDING_MODEL} ...")
    model = get_embedding_model()
    texts = [item["text"] for item in chunks]
    embeddings = model.encode(texts, show_progress_bar=False).tolist()

    try:
        chroma_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_dir))

        # Recreate collection on re-ingest so old chunks do not duplicate
        existing_names = [col.name for col in client.list_collections()]
        if config.COLLECTION_NAME in existing_names:
            client.delete_collection(name=config.COLLECTION_NAME)

        collection = client.get_or_create_collection(
            name=config.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

        collection.add(
            ids=[item["id"] for item in chunks],
            documents=texts,
            embeddings=embeddings,
            metadatas=[item["metadata"] for item in chunks],
        )
    except Exception as exc:
        raise RuntimeError(f"ChromaDB storage failed: {exc}") from exc

    return {
        "pages_count": len(pages),
        "chunks_count": len(chunks),
        "collection_name": config.COLLECTION_NAME,
        "chroma_dir": str(chroma_dir),
    }


if __name__ == "__main__":
    try:
        summary = ingest_pdf()
        print(
            f"Ingestion complete! Stored {summary['chunks_count']} chunks "
            f"from {summary['pages_count']} pages in collection '{summary['collection_name']}'."
        )
    except Exception as error:
        print(f"Ingestion failed: {error}")
        raise SystemExit(1)
