"""Central configuration for the Policy Assistant RAG system."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

# Project paths
BASE_DIR = Path(__file__).resolve().parent
PDF_PATH = BASE_DIR / "data" / "policy.pdf"
PDF_SOURCE_NAME = "policy.pdf"
CHROMA_DIR = BASE_DIR / "chroma_db"

# Vector database and embedding settings
COLLECTION_NAME = "policy_documents"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# Chunking settings (character-based, fits comfortably inside all-MiniLM-L6-v2's 256-token limit)
CHUNK_SIZE = 700
CHUNK_OVERLAP = 100

# Retrieval and agent loop settings
TOP_K = 3
MAX_REVISION_ROUNDS = 2

# LLM configuration (Groq free tier)
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("GROQ_API_KEY") or ""
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
