# ADR-001: Modular Architecture & Subject Namespace Partitioning (v2.0-alpha)

- **Status:** Accepted
- **Date:** 2026-12-03
- **Deciders:** Engineering Team (`uned-tutor-25`)

## Context

The initial `v1.8` implementation lived in a single monolithic script (`tutor_uned.py`) that combined environment configuration, PDF ingestion, prompt construction, NVIDIA NIM API calls, regex/JSON output parsing, UNED grading calculations, and interactive CLI I/O.

This monolithic design introduced several engineering limitations:

1. **Tight Coupling & Untestable Logic:** Pure business rules—such as UNED subject-specific penalty formulas (`+1.25 / -0.30` for Advanced Mathematics and `Correct - Incorrect / 3` for 4-option exams) and `<think>` block sanitization—were embedded inside an interactive `input()`/`print()` loop, preventing automated unit testing.
2. **Credential Risk:** The script used a placeholder fallback string alongside `os.getenv("NVIDIA_API_KEY")`, creating risk of accidental credential commits and silent misconfiguration instead of failing fast.
3. **Fragile LLM Output Parsing:** Raw `json.loads()` calls lacked schema validation, allowing malformed question objects, missing fields, or out-of-range answer letters (e.g., `"D"` on a 3-option Mathematics question) to crash mid-session.
4. **Cross-Subject Context Pollution & Token Waste:** Loading up to 15 pages from *every* PDF in `apuntes/` regardless of the requested topic mixed unrelated subjects (e.g., Spanish Literature or Physics alongside Matrices), inflating prompt token consumption and degrading retrieval relevance.

## Decision

We decouple `tutor_uned.py` into a typed, modular `src/` package orchestrated by a thin CLI entry point (`main.py`), accompanied by an automated `pytest` suite:

- **`src/config.py`:** Centralizes NVIDIA NIM model parameters, math-detection keywords, topic-to-subject namespace mappings (`matematicas`, `fisica`, `lengua`, `ingles`), and strict secret loading via `python-dotenv` (`get_nvidia_api_key()` raises a descriptive `ValueError` if `NVIDIA_API_KEY` is missing).
- **`src/schemas.py`:** Defines strict `Pydantic v2` contracts (`Question` and `ExamResult`), normalizing answer letters, enforcing non-empty fields, and validating that `correcta` is within the bounds of `opciones`.
- **`src/pdf_loader.py`:** Implements **Subject Namespace Partitioning**. When a requested topic maps to a subject directory (`apuntes/<asignatura>/`) containing PDFs, only those files are ingested. If the subfolder does not exist or contains no PDFs, the loader performs a graceful fallback to the `apuntes/` root directory.
- **`src/llm_client.py`:** Encapsulates prompt construction (`build_isomorphic_prompt`), `<think>` tag removal and Pydantic validation (`clean_and_parse_questions`), and the injectable `NIMExamClient` wrapper over the OpenAI-compatible NVIDIA NIM client.
- **`src/scoring.py`:** Isolates official UNED grading calculations (`calculate_uned_score` and `evaluate_exam`) as pure, deterministic functions.
- **`tests/`:** Adds `test_scoring.py` and `test_parser.py` covering boundary scoring cases, `<think>` sanitization, Pydantic validation errors, and partitioned vs. fallback PDF selection.

## Consequences

### Positive
- **Reduced Token Consumption & Context Pollution:** Subject-specific PDF loading ensures prompts contain only relevant course material while remaining backward-compatible via root fallback.
- **Deterministic Testability:** Core grading, parsing, and folder-selection rules are verified automatically in milliseconds without live API calls.
- **Fail-Fast Security:** Credentials are strictly sourced from `.env` / environment variables with `.env` and `apuntes/` excluded via `.gitignore` and documented in `.env.example`.
- **Future Extensibility:** Separating domain logic from CLI I/O enables upcoming roadmap milestones—deterministic math verification (`SymPy`), `SQLite` mistake/session persistence, and a `Streamlit` visual UI—without modifying core business rules.

### Trade-offs
- Slightly higher directory overhead (`src/`, `tests/`, `docs/`) compared to a single-file script, requiring `requirements.txt` installation (`pydantic>=2.0`, `python-dotenv`, `pytest`) prior to execution.
