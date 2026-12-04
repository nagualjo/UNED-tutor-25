Reemplaza el contenido completo de `README.md` con la siguiente versión limpia, profesional y sin secciones duplicadas, y realiza un commit con el mensaje `refactor(arch): modularize codebase into src/, add Pydantic schemas, namespace partitioning and ADR-001`.

Asegúrate de incluir exactamente este contenido en `README.md`:

# 🎓 UNED +25 AI Study Tutor (`uned-tutor-25`)

An AI-powered exam simulator and study assistant built in Python for the **UNED University Access Exam (+25)** in Spain (Engineering & Sciences track: Advanced Mathematics, Physics, Spanish, and English).

This project processes official study guides, textbooks, and past exam problem sets in PDF format, dynamically generates isomorphic multiple-choice tests following real UNED grading rules, provides step-by-step explanations, and logs mistakes for spaced-repetition review.

---

## 🏗️ Why We Refactored: From Monolith to Production Architecture (`v2.0-alpha`)

In versions `v1.0–v1.8`, the entire application lived inside a single procedural script (`tutor_uned.py`). While fast for prototyping, a monolithic design creates **tight coupling**, makes automated testing impossible without burning API tokens, and exposes the system to silent LLM output failures.

In **`v2.0-alpha`**, we re-engineered the system following industry software architecture standards (documented in [`docs/ADR-001-modular-architecture.md`](docs/ADR-001-modular-architecture.md)):

* **Separation of Concerns (`src/`):** Decoupled PDF ingestion, LLM inference, UNED scoring logic, and CLI presentation into pure, single-responsibility modules.
* **Strict Data Contracts (`Pydantic v2`):** Replaced fragile `json.loads()` parsing with typed schemas (`Question`, `ExamResult`) that validate option counts and answer keys before reaching the user.
* **Namespace Context Partitioning:** Added subject-level folder routing (`apuntes/<subject>/`) with graceful root fallback, cutting cross-subject context pollution and reducing token usage.
* **Zero-Cost Unit Testing (`pytest`):** Isolated business logic (UNED penalty formulas, `<think>` tag sanitization, folder routing) so core behavior is verified deterministically in milliseconds without API calls.
* **Secret Hygiene:** Removed fallback keys from source code and enforced environment-based configuration via `python-dotenv` (fail-fast if `NVIDIA_API_KEY` is missing).

### System Architecture Flow

```mermaid
flowchart LR
    A[apuntes/subject/*.pdf] --> B[pdf_loader.py<br/>Namespace Partitioning]
    B --> C[llm_client.py<br/>NVIDIA NIM + Isomorphic Prompt]
    C --> D[schemas.py<br/>Pydantic v2 Validation]
    D --> E[main.py<br/>CLI Orchestrator]
    E --> F[scoring.py<br/>Official UNED Grading]
    E --> G[(historial_fallos.txt<br/>Spaced Repetition Log)]
```

---

## Key Features (`v2.0-alpha`)

* **Modular Typed Architecture (`src/`):** Clean separation of configuration, Pydantic schemas, PDF ingestion, NVIDIA NIM client, UNED scoring, and CLI orchestration (`main.py`).
* **Smart Subject Namespace Partitioning (`pypdf`):** Maps the chosen topic to `apuntes/<subject>/` (`matematicas`, `fisica`, `lengua`, `ingles`) to avoid cross-subject context pollution and save tokens, with graceful fallback to the `apuntes/` root.
* **Isomorphic Exam Generation & Anti-Repetition Memory:** Generates 5-question tests with numerical/structural variations while tracking previous questions to prevent repetition.
* **Official Subject-Specific UNED Scoring:**
  * **Advanced Mathematics:** 3-option format (`A, B, C`) solvable without a calculator, applying the exact UNED grading formula (`+1.25` correct / `-0.30` incorrect).
  * **General Track & Sciences:** 4-option format (`A, B, C, D`) with net penalty scoring (`Correct - Incorrect / 3`).
* **Continuous Training Loop & Review Logger:** Allows unlimited rounds or topic switching, logging missed questions into `historial_fallos.txt` with an end-of-session summary.

---

## Engineering Evolution

* **v1.0 – v1.3:** Initial Google Gemini prototype, migration to NVIDIA NIM (`nvidia/nemotron-3.5-super-vl-120b-a12b`) for stability, and `<think>` token limit/LaTeX fixes.
* **v1.5 – v1.8:** Added latency resilience (`timeout=90.0`), official UNED math scoring (`+1.25 / -0.30`), continuous multi-round practice, isomorphic variations, and session memory.
* **v2.0-alpha (Current):** Full architectural refactor into `src/`, `Pydantic v2` validation contracts, subject namespace partitioning, `pytest` unit test suite, and [`ADR-001`](docs/ADR-001-modular-architecture.md).

---

## Installation & Quickstart

1. **Clone the repository:**
   ```bash
   git clone https://github.com
   cd UNED-tutor-25
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Organize your study PDFs in `/apuntes`:**
   Place your `.pdf` files into subject subfolders (`matematicas`, `fisica`, `lengua`, `ingles`) for optimal token efficiency, or directly in `apuntes/` as a fallback:
   ```text
   UNED-tutor-25/
   ├── apuntes/
   │   ├── matematicas/
   │   │   └── matematicas_curso_cero.pdf
   │   └── fisica/
   │       └── fisica_temario.pdf
   ├── docs/
   │   └── ADR-001-modular-architecture.md
   ├── src/
   ├── tests/
   ├── main.py
   ├── .env.example
   ├── requirements.txt
   └── README.md
   ```

4. **Configure your NVIDIA NIM API Key:**
   ```bash
   cp .env.example .env
   # Edit .env and set NVIDIA_API_KEY=your_actual_key
   ```

5. **Run the test suite and start practicing:**
   ```bash
   pytest
   python main.py
   ```

---

## Roadmap

- [x] **v1.0 – v1.8:** CLI exam simulator, PDF parser, UNED penalty calculator, isomorphic variations, and mistake logger.
- [x] **v2.0-alpha:** Modular `src/` architecture, `Pydantic v2` validation, subject folder partitioning, `pytest` suite, and `ADR-001`.
- [ ] **v2.0-beta:** Deterministic mathematical verification (`SymPy`) with LLM self-correction loop and relational persistence (`SQLite`).
- [ ] **v2.0:** Interactive visual dashboard (`Streamlit`) with LaTeX rendering, mistake review mode, and progress analytics.
- [ ] **v2.5:** Automated evaluation pipeline (`Evals`) and local vector search (`FAISS` / `ChromaDB`) for full-textbook RAG.

---

## License

This project is licensed under the **MIT License** - see the [LICENSE](LICENSE) file for details.

---
---

# 🎓 Tutor de Estudio con IA para Acceso UNED +25 (`uned-tutor-25`)

Simulador de exámenes y asistente de estudio con IA en Python para la **Prueba de Acceso a la Universidad para Mayores de 25 años de la UNED** (Rama de Ingeniería y Ciencias: Matemáticas Avanzadas, Física, Lengua Castellana e Inglés).

### Por qué refactorizamos a una Arquitectura Modular (`v2.0-alpha`)

En las versiones `v1.0–v1.8`, todo el sistema residía en un único script (`tutor_uned.py`). En **`v2.0-alpha`** rediseñamos el proyecto bajo estándares reales de ingeniería de software (documentados en [`docs/ADR-001-modular-architecture.md`](docs/ADR-001-modular-architecture.md)):

* **Separación de Responsabilidades (`src/`):** Desacoplamiento de ingesta de PDFs, cliente LLM, lógica de calificación UNED e interfaz CLI (`main.py`).
* **Contratos de Datos Estrictos (`Pydantic v2`):** Validación tipada de cada pregunta generada antes de mostrarla al estudiante.
* **Particionado por Asignatura (`apuntes/<asignatura>/`):** Carga selectiva de PDFs según el tema para ahorrar tokens y evitar contaminación de contexto, con *fallback* automático a la raíz `apuntes/`.
* **Tests Automatizados (`pytest`):** Verificación determinista del cálculo de notas UNED, limpieza de etiquetas `<think>` y rutas de carpetas sin consumir cuota de API.
