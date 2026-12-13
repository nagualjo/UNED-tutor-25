# PROGRESS.md — Registro de Continuidad y Recuperación (`UNED-tutor-25`)

---

## 1. Estado General del Proyecto (Snapshot Real)

- **Repositorio:** `UNED-tutor-25` (`https://github.com/nagualjo/UNED-tutor-25`)
- **Versión / Fase actual:** `v2.0-beta` (backend modular, verificación híbrida, índice SQLite FTS5/SHA-256 y carga progresiva `1+4`)
- **Rama actual:** `main` (línea base trasladada desde `feat/v2-beta-experimental` y sincronizada con `origin/main`)
- **Rama de desarrollo previa:** `feat/v2-beta-experimental` en `aa2f0c3`
- **Commits clave en `main`:** `a5af3cd` (merge de `feat/v2-beta-experimental` como línea base `v2.0-beta`) → `97b7049` (`move active baseline from feat/v2-beta-experimental to main`)
- **Estado del working tree:** Limpio tras consolidar `v2.0-beta` y el protocolo de continuidad en `main`.
- **Última verificación `pytest`:** `python -m pytest -q` → **82 passed in 2.23s** (0 fallos, 0 omitidos; tests offline con mocks y SQLite `:memory:`).

---

## 2. Objetivo Actual y Alcance de Fase

Estabilizar la fase **`v2.0-beta`** con evidencia real en vivo (telemetría de latencia y prueba completa contra NVIDIA NIM) antes de dar paso a la fase **`v2.0`** (interfaz visual en **Streamlit** y pipeline de **Evals**).

---

## 3. Tabla de Hitos y Estado Real de Verificación

| Hito / Capacidad | Estado Real | Evidencia y Notas |
| --- | --- | --- |
| Arquitectura modular `src/`, `.env` fail-fast y particionado por asignatura (`v2.0-alpha`) | **VERIFICADO** | `tests/test_parser.py`, `tests/test_scoring.py` y `ADR-001`. |
| Fórmulas oficiales UNED (`+1.25/-0.30` Matemáticas y `Aciertos - Fallos/3` resto) | **VERIFICADO** | `src/scoring.py` cubierto en `tests/test_scoring.py`. |
| Esquema *Reasoning-First* (`explicacion` antes de `correcta`) + `verification_method` | **VERIFICADO** | `src/schemas.py` y prompts en `src/llm_client.py` validados en tests. |
| Verificador simbólico `SymPy` en sandbox AST + autocorrección (`max_retries=1`) | **VERIFICADO (con mocks)** | `src/math_verifier.py` y `tests/test_math_verifier.py` (incluye bloqueo de inyección). |
| Auditor Ciego (*Blind LLM-as-a-Judge*) para preguntas conceptuales | **VERIFICADO (con mocks)** | `src/auditor.py` y `tests/test_auditor.py` verifican aislamiento de `correcta`/`explicacion`. |
| Persistencia `SQLite` (`sessions`, `question_logs`) + índice `SHA-256` / `FTS5 BM25` | **VERIFICADO (con `:memory:` y `tmp_path`)** | `src/database.py`, `src/pdf_loader.py`, `tests/test_database.py` y `tests/test_indexer.py`. |
| Orquestador progresivo `1+4` con contexto adaptativo (`1200`/`3500` chars) | **VERIFICADO (con mocks) / PENDIENTE EN VIVO** | `src/progressive_loader.py` y `tests/test_progressive.py` pasan con mocks; falta validar latencia real en vivo con NVIDIA NIM. |
| Arranque de `main.py` y flujo CLI completo | **VERIFICADO (arranque + mock E2E) / PENDIENTE EN VIVO** | Arranque real llega al prompt de tema; flujo de ronda completa probado en `test_cli_runs_full_progressive_round_and_persists_results` con mock. |
| Telemetría de latencia y trazabilidad por fase en `src/llm_client.py` | **PENDIENTE DE VERIFICAR / NO INSTRUMENTADO** | Actualmente solo imprime mensajes de progreso (`flush=True`), sin medir tiempos (`perf_counter`) por etapa ni registrar duración/tokens. |
| Prueba interactiva completa en vivo contra NVIDIA NIM (`apuntes/` + `data/uned_tutor.db`) | **PENDIENTE DE VERIFICAR** | Requiere ejecutar una ronda real de 5 preguntas con usuario/API real y confirmar ausencia de timeouts o bloqueos. |
| Dashboard visual `Streamlit` + Pipeline de `Evals` (`v2.0`) | **PENDIENTE** | Próximo hito tras validar `v2.0-beta` en vivo. |

---

## 4. Inventario Real de Módulos y Pruebas

- **Entrada CLI:** `main.py` (`_format_verification_badge`, `_ask_and_grade_question`, `_prompt_topic`, `_run_round`, `run_exam`).
- **Paquete `src/`:**
  - `src/config.py`: modelo `nvidia/nemotron-3.5-super-vl-120b-a12b`, `NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"`, `REQUEST_TIMEOUT = 75.0`, `OPENAI_MAX_RETRIES = 0`, `MAX_STUDY_CHARS = 8000`, `MATH_KEYWORDS`, `SUBJECT_KEYWORDS`, `get_nvidia_api_key()`.
  - `src/schemas.py`: `Question` y `ExamResult`.
  - `src/scoring.py`: `calculate_uned_score()`, `evaluate_exam()`.
  - `src/pdf_loader.py`: `select_pdf_files()`, `discover_all_pdfs()`, `compute_file_sha256()`, `sync_pdf_index()`, `load_pdfs()` (alias `cargar_apuntes`).
  - `src/database.py`: `TutorDatabase` (`sessions`, `question_logs`, `indexed_files`, `document_chunks` FTS5).
  - `src/math_verifier.py`: `safe_eval_sympy()`, `verify_question()`.
  - `src/auditor.py`: `audit_conceptual_question()`.
  - `src/llm_client.py`: `clean_and_parse_questions()`, `build_isomorphic_prompt()`, `build_correction_prompt()`, `NIMExamClient` (`generate_test` / alias `generar_test`).
  - `src/progressive_loader.py`: `ProgressiveExamGenerator` (`fetch_first`, `start_background_batch`, `get_remaining`), `EmptyStudyMaterialError`.
- **Suite `tests/` (82 tests):** `test_auditor.py`, `test_database.py`, `test_indexer.py`, `test_math_verifier.py`, `test_parser.py`, `test_progressive.py`, `test_scoring.py`.

---

## 5. Decisiones Arquitectónicas (Referencia a ADRs)

Todas las decisiones estructurales están documentadas en `docs/` (sin duplicar su contenido aquí):

- [`docs/ADR-001-modular-architecture.md`](docs/ADR-001-modular-architecture.md) — Desacoplamiento modular (`src/`), esquemas Pydantic, secretos vía `.env` y particionado por carpeta de asignatura.
- [`docs/ADR-002-symbolic-verification-and-sqlite.md`](docs/ADR-002-symbolic-verification-and-sqlite.md) — Enrutador híbrido (`SymPy` en sandbox AST + *Blind LLM-as-a-Judge*), orden *Reasoning-First* y persistencia relacional en `SQLite`.
- [`docs/ADR-003-persistent-sqlite-search-index.md`](docs/ADR-003-persistent-sqlite-search-index.md) — Índice persistente `SHA-256` + `FTS5/BM25`, carga progresiva `1+4` con contexto adaptativo (`1200`/`3500`) y resiliencia de red/consola.

---

## 6. Verificación Honesta: Qué Funciona vs. Qué Falta

- **Qué está verificado y sólido:**
  - La lógica pura (cálculo UNED, parser `<think>`/JSON, validación Pydantic, AST sandbox de SymPy, aislamiento del juez ciego, indexado SHA-256/FTS5, selección adaptativa top-1 / top-3 y orquestación `1+4` con hilos aislados) pasa **82/82 tests en 1.93s**.
  - En disco existen `.env`, `apuntes/` (con 15 PDFs) y `data/uned_tutor.db`, pero **no** han sido validados en una corrida completa tras los cambios de contexto adaptativo `1200/3500`.
- **Qué falta / está pendiente de verificar:**
  1. Confirmar en ejecución real (`python main.py`) que la conexión `1200` chars (Pregunta 1) + `3500` chars (Preguntas 2–5 en paralelo) funciona sin fricciones de concurrencia SQLite (`data/uned_tutor.db`), sin bloqueos de consola en Windows y con respuestas JSON válidas del modelo `120b`.
  2. Añadir telemetría ligera de latencia en `src/llm_client.py` y `src/progressive_loader.py` (medir tiempos reales de Pregunta 1 vs lote en segundo plano, tiempo de `SymPy` y tiempo de `Blind Judge`) para comprobar objetivamente la mejora de TTFQ (*Time To First Question*).

---

## 7. Incidencias Conocidas y Lecciones Aprendidas

1. **Interrupción previa por cuota (2026-12-04):** El trabajo se detuvo tras editar `progressive_loader.py` y `main.py` durante la implementación del contexto adaptativo `1200/3500`. Se restauró y completó el 2026-12-13 en el commit `6b45abd` tras hacer rebase sobre las ediciones remotas del `README.md` (`de02f89`).
2. **Endpoint real NVIDIA NIM:** El endpoint funcional en producción es `https://integrate.api.nvidia.com/v1` (definido en `src/config.py`), no `https://nvidia.com`.
3. **Concurrencia SQLite:** `sqlite3.Connection` no puede compartirse entre hilos en Python; `ProgressiveExamGenerator` usa la conexión del hilo principal en `fetch_first()` y deriva `db_path` para que el hilo secundario abra una conexión propia con `PRAGMA busy_timeout = 5000`.
4. **Terminales desde herramientas automatizadas:** El runner de comandos cierra procesos hijos al terminar cada comando (`Job Object`), por lo que las pruebas interactivas de `python main.py` deben lanzarse en una terminal directa del usuario.

---

## 8. Reglas de Seguridad, Datos Sensibles y Rama Activa

- **Rama activa de trabajo:** `main` (línea base movida desde `feat/v2-beta-experimental` mediante el merge `a5af3cd` y el commit `97b7049`, sincronizada con `origin/main`). Para nuevas funcionalidades de `v2.0` (Streamlit/Evals), crear rama `feat/...` desde `main`.
- `.env`, `apuntes/`, `data/` y `historial_fallos.txt` están excluidos en `.gitignore`.
- Prohibido exponer o commitear claves reales (`NVIDIA_API_KEY`) o contenido de PDFs privados.

---

## 9. Comandos de Operación y Validación

```bash
# 1. Validar suite completa (debe quedar 100% en verde antes de cualquier commit)
python -m pytest -v

# 2. Probar arranque y sesión real en terminal interactiva del usuario
python main.py

# 3. Verificar estado e higiene del repositorio
git status
git diff --check
```

---

## 10. Instrucciones Exactas para Retomar la Siguiente Tarea

Al abrir la próxima sesión de desarrollo, seguir este orden estricto:

1. **Confirmar estado inicial:** Leer `AGENTS.md`, `PROGRESS.md` y ejecutar `git status` + `python -m pytest`.
2. **Instrumentar telemetría de latencia (`src/llm_client.py` y `src/progressive_loader.py`):**
   - Medir con `time.perf_counter()` el tiempo de generación de Pregunta 1 (`max_chars=1200`), el tiempo de verificación (`SymPy` vs `llm_judge`), y el tiempo del lote paralelo 2–5 (`max_chars=3500`), exponiendo un resumen opcional o log limpio en consola al final de cada ronda sin ensuciar el `input()` de la Pregunta 1.
   - Añadir tests unitarios de telemetría en `tests/test_progressive.py` y verificar `python -m pytest`.
3. **Validación en vivo de `1200/3500` + `1+4`:**
   - Pedir al usuario ejecutar `python main.py` con un tema real (ej. `Matrices` y luego `Lengua` o `Física`), confirmar latencia de Pregunta 1, funcionamiento del hilo en paralelo, escritura en `data/uned_tutor.db` y ausencia de errores en consola.
   - Hacer commit atómico del cierre de telemetría tras pasar `pytest`.
4. **Arrancar Fase `v2.0` (UI en `Streamlit` + `Evals`):**
   - Crear `app.py` (o `src/ui/`) consumiendo `ProgressiveExamGenerator`, `TutorDatabase` (`get_topic_stats`, `get_pending_mistakes`) y `scoring.py` sin duplicar lógica de negocio.
   - Diseñar suite inicial de `Evals` offline/online para medir tasa de éxito de `SymPy` y tasa de acuerdo del `Blind LLM-as-a-Judge`.

---

## 11. Bitácora de Continuidad entre Sesiones

| Fecha | Rama / Commit | Resumen de Avance |
| --- | --- | --- |
| 2026-12-03 | `main` (`1de87d5`) | Refactorización `v2.0-alpha`: paquete `src/`, Pydantic, particionado de apuntes, `ADR-001` y 43 tests. |
| 2026-12-04 | `feat/v2-beta-experimental` (`54f9f08` → `de02f89`) | Bloque `v2.0-beta` (`SymPy`, `Blind Judge`, `SQLite FTS5/SHA-256`, `1+4`, `ADR-002`, `ADR-003`); sesión interrumpida por cuota al iniciar contexto adaptativo `1200/3500` y actualización manual de `README.md` en remoto. |
| 2026-12-13 | `feat/v2-beta-experimental` (`6b45abd`) | Recuperación desde sesión cortada: limpieza de `pdf_loader.py` y `progressive_loader.py`, hardening de `main.py`, 5 nuevos tests (total **82 passed**), rebase limpio sobre `de02f89` y push a origen. |
| 2026-12-13 | `feat/v2-beta-experimental` (`aa2f0c3`) | Incorporado Protocolo de Continuidad (`AGENTS.md` y `PROGRESS.md`). |
| 2026-12-13 | `main` (`a5af3cd` → `97b7049`) | Merge de `feat/v2-beta-experimental` en `main` (`82 passed`), traslado explícito de la línea base a `main` y sincronización completa con `origin/main`. |
