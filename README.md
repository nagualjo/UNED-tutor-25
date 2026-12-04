
🎓 UNED +25 AI Study Tutor (uned-tutor-25)

An AI-powered exam simulator and study assistant built in Python for the UNED University Access Exam (+25) in Spain (Engineering & Sciences track: Advanced Mathematics, Physics, Spanish, and English).
This project ingests full textbooks, study guides, and past exam problem sets in PDF format, indexes them persistently in SQLite, dynamically generates isomorphic multiple-choice exams following official UNED grading rules, verifies mathematical and conceptual accuracy using a hybrid neuro-symbolic verification pipeline (SymPy + Blind LLM-as-a-Judge), and logs performance metrics for spaced-repetition review.

🏗️ Engineering Evolution & Architectural Decisions (v1.0 → v2.0-beta)

Rather than building a monolithic wrapper around an LLM, uned-tutor-25 was engineered iteratively to solve real-world production challenges in AI systems: hallucinations in symbolic math, autoregressive confirmation bias, full-corpus retrieval latency, and perceived inference wait times.

1. From Monolith to Modular Contracts (v2.0-alpha — ADR-001)

• Problem: Early versions (v1.0–v1.8) lived inside a single procedural script (tutor_uned.py), making unit testing impossible without burning API tokens and leaving JSON parsing vulnerable to LLM formatting drift.
• Decision & Trade-offs: Decomposed the codebase into pure, single-responsibility modules under src/ (config, schemas, pdf_loader, llm_client, auditor, math_verifier, progressive_loader, scoring, database), enforced strict runtime validation via Pydantic v2, and introduced subject-level folder routing (apuntes/<subject>/).

2. Hybrid Verification: SymPy + Reasoning-First + Blind LLM-as-a-Judge (v2.0-beta — ADR-002)

• Problem: Large Language Models struggle with exact symbolic algebra (determinants, derivatives, integrals, kinematics) and exhibit autoregressive confirmation bias when asked to double-check their own answers inside the same generation pass.
• Decision & Trade-offs: Designed a dual-branch verification router instead of trusting single-pass outputs:
	• Reasoning-First Schema Ordering (Pydantic v2): Forced the model to generate explicacion (step-by-step derivation) before committing to the final answer key (correcta), raising zero-shot accuracy at zero extra token cost.
	• Symbolic Branch (SymPy): For Mathematics and Physics questions containing a sympy_expr, Python deterministically evaluates the exact expression and compares it symbolically/numerically against the selected option. If a discrepancy is detected, an automated self-correction loop feeds the exact mathematical error back to the LLM for regeneration.
	• Conceptual Branch (Blind LLM-as-a-Judge): For Spanish, English, and pure theory questions where symbolic math does not apply, src/auditor.py strips out correcta and explicacion and queries the model blindly with only the question stem and options. Questions are certified (verified = True) only when the blind judge independently arrives at the same answer.

3. Persistent SHA-256 + BM25 / FTS5 Textbook Indexer (v2.0-beta — ADR-003)

• Problem: Linearly reading and truncating 15+ multi-chapter PDF textbooks (~800+ pages) on every startup caused heavy I/O overhead while leaving later chapters completely blind to the generator. Heavyweight vector databases (FAISS/ChromaDB) were evaluated and rejected to avoid 500MB+ embedding dependencies and poor symbolic formula matching.
• Decision & Trade-offs: Built a zero-dependency lexical search engine inside SQLite (FTS5 / BM25) paired with SHA-256 file fingerprinting:
	• On first run (or whenever a new/modified PDF is added), all pages are extracted, chunked, and indexed in data/uned_tutor.db (~15s one-time cost).
	• On subsequent runs, SHA-256 hashes match in 0ms, skipping PDF parsing entirely and retrieving the highest-scoring topic chunks across the entire library in <20ms.

4. Progressive 1 + 4 Generation & Adaptive Context (v2.0-beta)

• Problem: Generating and verifying 5 complex questions in a single monolithic request against a 120B reasoning model (nvidia/nemotron-3.5-super-vl-120b-a12b) introduced ~25–30 seconds of blocking wait time before the student saw the first question.
• Decision & Trade-offs: Implemented src/progressive_loader.py using concurrent.futures.ThreadPoolExecutor:
	• Fast-Start Question #1: Fetches and verifies 1 initial question using a tight context budget (max_chars=1200, top-1 BM25 chunk) so the student begins solving immediately.
	• Parallel Background Batch (#2–#5): While the student works through Question #1, a background worker generates and verifies the remaining 4 questions using broader context (max_chars=3500, top-3 chunks), passing Question #1 into preguntas_previas to guarantee zero duplication.

 

📊 System Architecture Flow (v2.0-beta)

 ```mermaid
flowchart TD
    A["apuntes/subject/*.pdf"] --> B{"SHA-256 Hash Check<br/>pdf_loader.py"}
    B -->|New / Modified PDF| C["Full-Text Extraction & Chunking"]
    C --> D[("SQLite FTS5 / BM25 Index<br/>data/uned_tutor.db")]
    B -->|Unchanged| D

    D -->|"Adaptive Retrieval<br/>1200 / 3500 chars"| E["ProgressiveExamGenerator<br/>1 Fast + 4 Background Thread"]
    E --> F["NVIDIA NIM LLM<br/>Reasoning-First JSON"]
    F --> G["Pydantic v2 Validation<br/>schemas.py"]

    G --> H{"Verification Router"}
    H -->|Math / Physics| I["SymPy Symbolic Verifier<br/>+ Self-Correction Loop"]
    H -->|Language / Theory| J["Blind LLM-as-a-Judge<br/>auditor.py"]

    I --> K["Verified Exam Session<br/>main.py"]
    J --> K
    K --> L["Official UNED Scoring<br/>scoring.py"]
    L --> M[("SQLite Performance &<br/>Mistake History")]
```



✨ Key Features

• 77 Automated Unit & Integration Tests (pytest): Full deterministic coverage across SymPy symbolic verification, Blind LLM-as-a-Judge prompt isolation, SQLite SHA-256/BM25 indexing, progressive 1 + 4 thread orchestration, Pydantic parsing, and UNED grading rules—running in <2s with zero API calls.
• Hybrid Quality Certification: Every generated question tracks its verification_method ("sympy", "llm_judge", or "unverified").
• Incremental SQLite Knowledge Base: Automatically detects added, modified, or removed PDFs in apuntes/ without reprocessing unchanged books.
• Official Subject-Specific UNED Scoring:
	• Advanced Mathematics: 3-option format (A, B, C) solvable without a calculator (+1.25 correct / -0.30 incorrect).
	• General Track & Sciences: 4-option format (A, B, C, D) with net penalty scoring (Correct - Incorrect / 3).
• Architecture Decision Records (docs/ADR-*.md): Full engineering rationale documented across ADR-001, ADR-002, and ADR-003.

🚀 Installation & Quickstart

1. Clone the repository:bash
git clone https://github.com
cd UNED-tutor-25
Usa el código con precaución.
2. Install dependencies:bash
pip install -r requirements.txt
Usa el código con precaución.
3. Organize your study PDFs in /apuntes:
Place your .pdf textbooks or past exam sets into subject subfolders (matematicas, fisica, lengua, ingles) or directly inside apuntes/:Mostrar código
Descargar SVG del diagrama
4. Configure your NVIDIA NIM API Key:bash
cp .env.example .env
# Edit .env and set NVIDIA_API_KEY=your_actual_key
Usa el código con precaución.
5. Run the 77-test suite and start practicing:bash
python -m pytest
python main.py
Usa el código con precaución.

🗺️ Roadmap

• v1.0 – v1.8: CLI exam simulator, PDF parser, UNED penalty calculator, isomorphic variations, and mistake logger.
• v2.0-alpha: Modular src/ architecture, Pydantic v2 validation, subject folder partitioning, pytest suite, and ADR-001.
• v2.0-beta: Deterministic mathematical verification (SymPy) with self-correction loop, Blind LLM-as-a-Judge, persistent SQLite FTS5 / SHA-256 textbook indexer, progressive 1 + 4 generation, 77 unit tests, and ADR-002 / ADR-003.
• v2.0 (Next): Interactive visual dashboard (Streamlit) with LaTeX rendering, mistake review mode, progress analytics, automated evaluation pipeline (Evals), and GitHub Actions CI.

📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

🎓 Tutor de Estudio con IA para Acceso UNED +25 (uned-tutor-25) — Resumen en Español

Simulador de exámenes y asistente de estudio con IA en Python para la Prueba de Acceso a la Universidad para Mayores de 25 años de la UNED (Rama de Ingeniería y Ciencias: Matemáticas Avanzadas, Física, Lengua Castellana e Inglés).

Evolución de Ingeniería (v1.0 → v2.0-beta)

• Arquitectura Modular y Contratos Tipados (v2.0-alpha — ADR-001): Refactorización completa desde un script monolítico hacia módulos desacoplados en src/ con validación estricta mediante Pydantic v2.
• Verificación Híbrida Neuro-Simbólica (v2.0-beta — ADR-002):
	• Ordenamiento Causal (Reasoning-First): El esquema exige generar la explicación paso a paso antes de elegir la letra correcta, eliminando el sesgo de confirmación autorregresivo.
	• Motor Simbólico (SymPy): Verifica algebraicamente los problemas de Matemáticas y Física, activando un bucle automático de autocorrección si detecta un error de cálculo.
	• Auditor Ciego (Blind LLM-as-a-Judge): En Lengua, Inglés y teoría, audita cada pregunta ocultando la respuesta original para confirmar que una resolución independiente coincide.
• Indexador Persistente en SQLite con SHA-256 y BM25 (v2.0-beta — ADR-003): Indexa el 100% de las páginas de todos los libros una sola vez mediante huella digital SHA-256 y recupera los fragmentos más relevantes en <20ms en sesiones futuras.
• Generación Progresiva 1 + 4 y Suite de 77 Tests (pytest): Entrega una primera pregunta rápida con contexto acotado mientras genera y verifica las 4 restantes en un hilo paralelo en segundo plano, respaldado por 77 tests automatizados.

Evolución de Ingeniería (v1.0 → v2.0-beta)

• Arquitectura Modular y Contratos Tipados (v2.0-alpha — ADR-001): Refactorización completa desde un script monolítico hacia módulos desacoplados en src/ con validación estricta mediante Pydantic v2.
• Verificación Híbrida Neuro-Simbólica (v2.0-beta — ADR-002):
	• Ordenamiento Causal (Reasoning-First): El esquema exige generar la explicación paso a paso antes de elegir la letra correcta, eliminando el sesgo de confirmación autorregresivo.
	• Motor Simbólico (SymPy): Verifica algebraicamente los problemas de Matemáticas y Física, activando un bucle automático de autocorrección si detecta un error de cálculo.
	• Auditor Ciego (Blind LLM-as-a-Judge): En Lengua, Inglés y teoría, audita cada pregunta ocultando la respuesta original para confirmar que una resolución independiente coincide.
• Indexador Persistente en SQLite con SHA-256 y BM25 (v2.0-beta — ADR-003): Indexa el 100% de las páginas de todos los libros una sola vez mediante huella digital SHA-256 y recupera los fragmentos más relevantes en <20ms en sesiones futuras.
• Generación Progresiva 1 + 4 y Suite de 77 Tests (pytest): Entrega una primera pregunta rápida con contexto acotado mientras genera y verifica las 4 restantes en un hilo paralelo en segundo plano, respaldado por 77 tests automatizados.
