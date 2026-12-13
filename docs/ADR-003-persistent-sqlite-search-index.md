# ADR-003: Persistent SQLite Search Index with SHA-256 Change Detection & FTS5/BM25 Retrieval

- **Status:** Accepted
- **Date:** 2026-12-03
- **Deciders:** Engineering Team (`uned-tutor-25`)
- **Extends:** [ADR-001](ADR-001-modular-architecture.md), [ADR-002](ADR-002-symbolic-verification-and-sqlite.md)

## Context

In `v1.8` through `v2.0-beta`, `load_pdfs()` performed linear, truncated in-memory ingestion on every run—extracting only the first 15 pages (`pages[:15]`) of each PDF and slicing the resulting string at `8000`–`14000` characters. This approach created three major bottlenecks:

1. **Blind Spot Beyond Page 15:** Topics located later in full textbooks (e.g., Integrals, Differential Calculus, or late Physics chapters) were silently omitted from the prompt context regardless of the topic requested by the student.
2. **Repeated I/O Overhead:** Every session and topic switch re-opened and re-parsed every PDF via `pypdf`, wasting seconds of CPU/I/O even when no study files had changed.
3. **Naïve Context Truncation:** Concatenating pages linearly from the first PDF often filled the entire character budget before later books were even represented.

## Decision

We replace truncated linear PDF reading with a **Persistent SQLite Index and Lexical Retrieval Engine** in `src/database.py` and `src/pdf_loader.py`:

1. **SHA-256 Change-Detection Registry (`indexed_files`):**
   - Before opening any PDF with `PdfReader`, `sync_pdf_index()` computes a streaming `SHA-256` digest.
   - Files whose path and `file_hash` already match `indexed_files` are skipped completely (`0ms` PDF I/O), printing an instant cache-hit confirmation.
   - New or modified PDFs trigger full-book extraction across *all* pages with real-time `flush=True` progress output (`[i/N] Indexando ...`). Deleted files are automatically purged from the index.

2. **Full-Text Search Index (`document_chunks` via SQLite `FTS5` + `BM25`):**
   - Store every non-empty page chunk `(file_path, subject, page_num, content)` in an `FTS5` virtual table configured with `tokenize='unicode61 remove_diacritics 2'` for accent-insensitive Spanish/English matching.
   - Retrieve relevant chunks for the requested `topic` ranked by `bm25(document_chunks)`, scoped to the mapped subject namespace (`matematicas`, `fisica`, `lengua`, `ingles`) when documents exist there, with automatic global fallback.
   - Apply a two-pass diverse selection (`_select_diverse_chunks`) within the `8000`-character prompt budget: first selecting the top-ranked chunk from each distinct matching book, then filling remaining capacity by global BM25 relevance.

3. **Progressive `1 + 4` Adaptive Context (`src/progressive_loader.py`):**
   - To minimize perceived time-to-first-question, `ProgressiveExamGenerator.fetch_first()` requests `max_chars=1200` (`top_k=1` chunk) and generates Question 1 synchronously (`num_preguntas=1`).
   - Immediately afterward, `start_background_batch()` uses a `ThreadPoolExecutor(max_workers=1)` with a thread-local `OpenAI` client and `TutorDatabase` connection (`PRAGMA busy_timeout=5000`) to retrieve `max_chars=3500` (`top_k=3` chunks) and generate/verify Questions 2–5 (`num_preguntas=4`) in parallel while the student answers Question 1.

4. **Network & Console Resilience:**
   - Maintain `timeout=75.0` and `max_retries=0` on the OpenAI-compatible NVIDIA NIM client (`src/config.py`, `src/llm_client.py`), `flush=True` across all progress prints, and `logging.getLogger("pypdf").setLevel(logging.ERROR)` to keep console output clean.

## Consequences

### Positive
- **Full-Textbook Coverage:** Concepts on page 20 or page 400 are retrieved directly whenever relevant to the user's query, overcoming the 15-page truncation ceiling.
- **Instant Warm Starts:** Unchanged PDFs incur zero parsing latency across sessions and mid-session topic switches.
- **Zero Extra Infrastructure:** SQLite `FTS5` with `BM25` provides fast, offline lexical retrieval using Python's standard library without external vector databases or embedding model downloads.
- **Multi-Book Representation:** Diverse chunk selection guarantees that all relevant textbooks in a subject contribute context within the `8000`-character LLM budget.

### Trade-offs
- First-time indexing of large textbooks takes longer than reading 15 pages because every page is extracted once, mitigated by clear upfront console feedback and persistent caching thereafter.
- Lexical `BM25` relies on keyword/stem overlap rather than semantic vector embeddings; future `v2.5` milestones can layer embeddings on top of the existing `document_chunks` store if needed.
