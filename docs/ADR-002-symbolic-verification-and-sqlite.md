# ADR-002: Symbolic Mathematical Verification (SymPy) and SQLite Persistence (v2.0-beta)

- **Status:** Accepted
- **Date:** 2026-12-03
- **Deciders:** Engineering Team (`uned-tutor-25`)
- **Supersedes / Extends:** [ADR-001](ADR-001-modular-architecture.md)

## Context

While `v2.0-alpha` decoupled the codebase into testable modules and reduced cross-subject context pollution, two critical reliability and data-management gaps remained:

1. **Probabilistic Math Hallucinations:** Large Language Models (LLMs) remain probabilistic next-token predictors. Even strong reasoning models occasionally make arithmetic or sign errors in matrix determinants, derivatives, definite integrals, or equation solving—or misalign the computed value with the letter marked in `"correcta"`. In a high-stakes university access simulator (`UNED +25`), presenting an erroneous solution key undermines student trust and reinforces wrong mental models.
2. **Unstructured Flat-File Persistence (`historial_fallos.txt`):** Appending mistakes to a plain `.txt` file prevents structured analytics, per-topic accuracy tracking, verification auditing, and filtered queries required by upcoming spaced-repetition and `Streamlit` dashboard features.

## Decision

We introduce a neuro-symbolic verification pipeline with `SymPy` and relational persistence with `SQLite`:

1. **Hybrid Verification Router (`SymPy` + `Blind LLM-as-a-Judge`) & Reasoning-First Schema (`src/schemas.py`, `src/math_verifier.py`, `src/auditor.py`, `src/llm_client.py`):**
   - **Reasoning-First Field Ordering:** Reorder `Question` so `explicacion` precedes `correcta`, prompting the generator model to reason step by step before committing to an option letter, and add `verification_method: Literal["sympy", "llm_judge", "unverified"] = "unverified"`.
   - **Deterministic Symbolic Path (`sympy_expr` present):** Prompt the LLM to emit a pure Python/SymPy expression (`sympy_expr`) for computational math/physics problems. Evaluate it inside an AST-whitelisted, empty-builtins SymPy sandbox (`safe_eval_sympy`), and compare both symbolic equivalence (`simplify(expr_sympy - expr_opcion) == 0`) and numeric tolerance against the option body (e.g., `"A) x = 2"`, `"B) 2/3"`). On match, set `verified=True` and `verification_method="sympy"`. On mismatch, trigger a fast bounded self-correction (`max_retries=1`).
   - **Blind LLM-as-a-Judge Path (`sympy_expr is None`):** For conceptual, Spanish Language, and English questions, route the item to `audit_conceptual_question()`, which sends *only* `pregunta` and `opciones` (withholding `correcta` and `explicacion`) to an independent judge call (`temperature=0.0`). When the judge's chosen letter matches `question.correcta`, mark `verified=True` and `verification_method="llm_judge"`.
   - **Latency & Windows Console Resilience:** Suppress noisy `pypdf` font/line warnings (`logging.getLogger("pypdf").setLevel(logging.ERROR)`), reduce prompt reference context to `8000` characters, configure `timeout=30.0` and `max_retries=0` on the OpenAI client to avoid silent network stalls, and pass `flush=True` on all progress `print()` calls.

2. **Relational Persistence (`src/database.py`):**
   - Store structured telemetry in `data/uned_tutor.db` (excluded via `.gitignore`) across two normalized tables:
     - `sessions(id, timestamp, topic, is_math, total_questions, correct_count, uned_score)`
     - `question_logs(id, session_id, topic, question_text, user_answer, correct_answer, is_correct, explanation, is_verified)`
   - Expose `TutorDatabase` with clean methods for persisting rounds (`save_session`), recording individual answers (`log_question`), aggregating topic accuracy/scores (`get_topic_stats`), and retrieving mistakes for spaced-repetition review (`get_pending_mistakes`).
   - Connect `main.py` to `TutorDatabase` while preserving append-only `historial_fallos.txt` output for backward compatibility.

## Consequences

### Positive
- **Mathematical Correctness Guarantees:** Computational questions verified by `SymPy` carry a deterministic `verified=True` audit flag, while hallucinated keys are automatically caught and corrected before reaching the student.
- **Defense-in-Depth Execution:** AST whitelisting plus an empty `__builtins__` evaluation scope prevents code injection even if an untrusted `sympy_expr` string is generated.
- **Queryable Learning Analytics:** `SQLite` unlocks instant topic performance metrics, historical score progression, and filtered mistake queues—directly enabling the upcoming `v2.0` visual UI without further schema redesign.
- **Zero-Footprint Testing:** All verification, retry-loop, security, and SQLite tests run offline in milliseconds using mocked LLM responses and `:memory:` databases.

### Trade-offs
- Adds `sympy` as a runtime dependency and introduces up to `max_retries=1` extra LLM call when a generated math item fails deterministic verification, plus one lightweight blind-judge call per conceptual item.
- Blind LLM auditing improves reliability on non-mathematical subjects (`verification_method="llm_judge"`), though unlike `SymPy` (`verification_method="sympy"`) it remains probabilistic rather than formally proven.
