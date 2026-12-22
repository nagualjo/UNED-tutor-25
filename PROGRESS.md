# PROGRESS.md — Registro de Continuidad y Recuperación (`UNED-tutor-25`)

---

## 1. Estado General del Proyecto (Snapshot Real)

- **Repositorio:** `UNED-tutor-25` (`https://github.com/nagualjo/UNED-tutor-25`)
- **Versión / Fase actual:** `v2.0-beta` (backend modular síncrono, verificación híbrida `SymPy` + `Blind Judge` e índice `SQLite FTS5/SHA-256`)
- **Rama actual:** `feat/model-selector` (base local `766018b`)
- **Rama de desarrollo previa:** `feat/v2-beta-experimental` en `aa2f0c3`
- **Commits clave en `main`:** `a5af3cd` (merge `v2.0-beta`) → `97b7049` → `766018b` (`PROGRESS.md`)
- **Estado del working tree:** Selector de modelos y simplificación del flujo síncrono implementados, pendientes de commit.
- **Última verificación `pytest`:** `python -m pytest --basetemp .pytest-run-20261222-8f31 -q --tb=short` → **82 passed in 1.89s**. Se usó una carpeta temporal nueva por un error de permisos en la carpeta temporal predeterminada.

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
| Persistencia `SQLite` (`sessions`, `question_logs`) + índice `SHA-256` / `FTS5 BM25` (`max_chars=3500`) | **VERIFICADO (con `:memory:` y `tmp_path`)** | `src/database.py`, `src/pdf_loader.py`, `tests/test_database.py` y `tests/test_indexer.py` (sin bifurcación `1200`). |
| Flujo síncrono parametrizable (`generar_test(..., num_preguntas=N)`) en `main.py` | **IMPLEMENTADO / PENDIENTE EN VIVO** | Eliminado `1+4` (`src/progressive_loader.py`); `main.py` usa una única llamada síncrona a `generar_test`. |
| Telemetría de latencia y trazabilidad por fase en `src/llm_client.py` | **PENDIENTE DE VERIFICAR / NO INSTRUMENTADO** | Actualmente solo imprime mensajes de progreso (`flush=True`), sin medir tiempos (`perf_counter`) por etapa ni registrar duración/tokens. |
| Prueba interactiva completa en vivo contra NVIDIA NIM (`apuntes/` + `data/uned_tutor.db`) | **PENDIENTE DE VERIFICAR** | Requiere ejecutar una ronda real con `python main.py` y confirmar ausencia de timeouts o bloqueos. |
| Dashboard visual `Streamlit` + Pipeline de `Evals` (`v2.0`) | **PENDIENTE** | Próximo hito tras validar `v2.0-beta` en vivo. |

---

## 4. Inventario Real de Módulos y Pruebas

- **Entrada CLI:** `main.py` (`_format_verification_badge`, `_ask_and_grade_question`, `_prompt_topic`, `_run_round`, `run_exam` en flujo síncrono con `num_preguntas`).
- **Paquete `src/`:**
  - `src/config.py`: modelo `nvidia/nemotron-3.5-super-vl-120b-a12b`, `NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"`, `REQUEST_TIMEOUT = 180.0`, `OPENAI_MAX_RETRIES = 0`, `MAX_STUDY_CHARS = 8000`, `MATH_KEYWORDS`, `SUBJECT_KEYWORDS`, `get_nvidia_api_key()`.
  - `src/schemas.py`: `Question` y `ExamResult`.
  - `src/scoring.py`: `calculate_uned_score()`, `evaluate_exam()`.
  - `src/pdf_loader.py`: `select_pdf_files()`, `discover_all_pdfs()`, `compute_file_sha256()`, `sync_pdf_index()`, `load_pdfs(..., max_chars=3500)` (alias `cargar_apuntes`).
  - `src/database.py`: `TutorDatabase` (`sessions`, `question_logs`, `indexed_files`, `document_chunks` FTS5).
  - `src/math_verifier.py`: `safe_eval_sympy()`, `verify_question()`.
  - `src/auditor.py`: `audit_conceptual_question()`.
  - `src/llm_client.py`: `clean_and_parse_questions()`, `build_isomorphic_prompt()`, `build_correction_prompt()`, `NIMExamClient` (`generate_test` / alias `generar_test`).
- **Suite `tests/` (73 tests):** `test_auditor.py`, `test_database.py`, `test_indexer.py`, `test_math_verifier.py`, `test_parser.py`, `test_scoring.py`.

---

## 5. Decisiones Arquitectónicas (Referencia a ADRs)

Todas las decisiones estructurales están documentadas en `docs/` (sin duplicar su contenido aquí):

- [`docs/ADR-001-modular-architecture.md`](docs/ADR-001-modular-architecture.md) — Desacoplamiento modular (`src/`), esquemas Pydantic, secretos vía `.env` y particionado por carpeta de asignatura.
- [`docs/ADR-002-symbolic-verification-and-sqlite.md`](docs/ADR-002-symbolic-verification-and-sqlite.md) — Enrutador híbrido (`SymPy` en sandbox AST + *Blind LLM-as-a-Judge*), orden *Reasoning-First* y persistencia relacional en `SQLite`.
- [`docs/ADR-003-persistent-sqlite-search-index.md`](docs/ADR-003-persistent-sqlite-search-index.md) — Índice persistente `SHA-256` + `FTS5/BM25`, carga progresiva `1+4` con contexto adaptativo (`1200`/`3500`) y resiliencia de red/consola.

---

## 6. Verificación Honesta: Qué Funciona vs. Qué Falta

- **Qué está verificado y sólido:**
  - La lógica pura (cálculo UNED, parser `<think>`/JSON, validación Pydantic, AST sandbox de SymPy, aislamiento del juez ciego y persistencia/búsqueda `SQLite SHA-256/FTS5`) pasa **73/73 tests en 2.08s**.
  - `src/pdf_loader.py` y `main.py` quedaron simplificados al flujo síncrono único (`generar_test(..., num_preguntas=N)` con `max_chars=3500`), eliminando `src/progressive_loader.py` y la complejidad de hilos en consola.
  - En disco existen `.env`, `apuntes/` (con 15 PDFs) y `data/uned_tutor.db`, pendientes de validar en una corrida completa con el nuevo flujo síncrono.
- **Qué falta / está pendiente de verificar:**
  1. Confirmar en ejecución real (`python main.py`) que la llamada síncrona única con `max_chars=3500` y `data/uned_tutor.db` funciona sin bloqueos ni timeouts contra el modelo `120b`.
  2. Añadir telemetría ligera de latencia en `src/llm_client.py` (medir duración de `generar_test`, `SymPy` y `Blind Judge`) para observar tiempos reales.

---

## 7. Incidencias Conocidas y Lecciones Aprendidas

1. **Interrupción previa por cuota (2026-12-04):** El trabajo se detuvo tras editar `progressive_loader.py` y `main.py` durante la implementación del contexto adaptativo `1200/3500`. Se restauró y completó el 2026-12-13 en el commit `6b45abd` tras hacer rebase sobre las ediciones remotas del `README.md` (`de02f89`).
2. **Endpoint real NVIDIA NIM:** El endpoint funcional en producción es `https://integrate.api.nvidia.com/v1` (definido en `src/config.py`), no `https://nvidia.com`.
3. **Simplificación arquitectónica (2026-12-22):** Se retiró la arquitectura paralela `1 + 4` (`src/progressive_loader.py` y la bifurcación `1200`) para evitar complejidad innecesaria en consola y volver a una única llamada síncrona limpia `generar_test(..., num_preguntas=N)` con `max_chars=3500`. *(Nota: `AGENTS.md`, `README.md` y `ADR-003` aún mencionan la carga `1+4` previa hasta que se autorice actualizarlos).*
4. **Timeout en generación síncrona de 5 preguntas (2026-12-22):** En prueba real de `matrices` con `nvidia/nemotron-3.5-super-vl-120b-a12b`, `REQUEST_TIMEOUT = 75.0` produjo `Request timed out.`; ampliado a `180.0`s en `src/config.py`.
5. **Bug de esquema en `build_correction_prompt()` (2026-12-22):** Al fallar la pregunta #3 en `SymPy`, el prompt de corrección usaba la etiqueta `Enunciado:` y omitía la plantilla JSON, provocando que el LLM devolviera `"enunciado"` en vez de `"pregunta"` y abortara toda la ronda en Pydantic. Corregido en `src/llm_client.py` (plantilla JSON exacta, etiquetas alineadas, *graceful fallback* si falla el reintento y sin re-verificar preguntas ya aprobadas); añadidos 2 tests de regresión en `tests/test_math_verifier.py`.
6. **Observación pendiente en `src/auditor.py`:** `audit_conceptual_question()` usa `max_tokens=1024`; si el modelo de razonamiento consume >1024 tokens dentro de `<think>`, podría devolver vacío tras limpiar la etiqueta (no modificado por límite de alcance).
7. **Terminales desde herramientas automatizadas:** El runner de comandos cierra procesos hijos al terminar cada comando (`Job Object`), por lo que las pruebas interactivas de `python main.py` deben lanzarse en una terminal directa del usuario.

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
2. **Instrumentar telemetría de latencia (`src/llm_client.py`):**
   - Medir con `time.perf_counter()` el tiempo de generación de `generar_test`, el tiempo de verificación (`SymPy` vs `llm_judge`) y mostrar un resumen limpio al final de cada ronda.
   - Añadir tests unitarios específicos para el flujo síncrono de `main.py` y telemetría, y verificar `python -m pytest`.
3. **Validación en vivo del flujo síncrono (`max_chars=3500`):**
   - Pedir al usuario ejecutar `python main.py` con un tema real (ej. `Matrices` y luego `Lengua` o `Física`), confirmar latencia, escritura en `data/uned_tutor.db` y ausencia de errores en consola.
   - Hacer commit atómico tras pasar `pytest`.
4. **Arrancar Fase `v2.0` (UI en `Streamlit` + `Evals`):**
   - Crear `app.py` (o `src/ui/`) consumiendo `NIMExamClient.generar_test`, `load_pdfs`, `TutorDatabase` (`get_topic_stats`, `get_pending_mistakes`) y `scoring.py` sin duplicar lógica de negocio.
   - Diseñar suite inicial de `Evals` offline/online para medir tasa de éxito de `SymPy` y tasa de acuerdo del `Blind LLM-as-a-Judge`.

---

## 11. Bitácora de Continuidad entre Sesiones

| Fecha | Rama / Commit | Resumen de Avance |
| --- | --- | --- |
| 2026-12-03 | `main` (`1de87d5`) | Refactorización `v2.0-alpha`: paquete `src/`, Pydantic, particionado de apuntes, `ADR-001` y 43 tests. |
| 2026-12-04 | `feat/v2-beta-experimental` (`54f9f08` → `de02f89`) | Bloque `v2.0-beta` (`SymPy`, `Blind Judge`, `SQLite FTS5/SHA-256`, `1+4`, `ADR-002`, `ADR-003`); sesión interrumpida por cuota al iniciar contexto adaptativo `1200/3500` y actualización manual de `README.md` en remoto. |
| 2026-12-13 | `feat/v2-beta-experimental` (`6b45abd`) | Recuperación desde sesión cortada: limpieza de `pdf_loader.py` y `progressive_loader.py`, hardening de `main.py`, 5 nuevos tests (total **82 passed**), rebase limpio sobre `de02f89` y push a origen. |
| 2026-12-13 | `feat/v2-beta-experimental` (`aa2f0c3`) | Incorporado Protocolo de Continuidad (`AGENTS.md` y `PROGRESS.md`). |
| 2026-12-13 | `main` (`a5af3cd` → `766018b`) | Merge de `feat/v2-beta-experimental` en `main` (`82 passed`), traslado explícito de la línea base a `main` y sincronización completa con `origin/main`. |
| 2026-12-22 | `main` (sin commit aún) | Eliminada carga progresiva `1+4` (`src/progressive_loader.py`, `tests/test_progressive.py` y rama `1200` en `src/pdf_loader.py`); restaurado flujo síncrono `generar_test(..., num_preguntas=N)`; ampliado `REQUEST_TIMEOUT` a `180.0`; corregido `build_correction_prompt()` y fallback del bucle de reintentos `SymPy` (**73 passed** en `pytest`). |
| 2026-12-22 | `feat/model-selector` | Implementado selector CLI de tres modelos NVIDIA NIM. Verificados **82 tests offline** con carpeta temporal local. La disponibilidad de los modelos en NIM sigue pendiente de prueba en vivo. |
