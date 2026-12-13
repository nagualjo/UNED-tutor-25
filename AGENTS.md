# AGENTS.md — Protocolo Permanente para Agentes de IA (`UNED-tutor-25`)

Este documento define las reglas operativas obligatorias para cualquier agente de IA o colaborador que trabaje en `UNED-tutor-25`. Léelo junto con [`PROGRESS.md`](PROGRESS.md) antes de modificar cualquier archivo.

---

## 1. Stack Tecnológico Real

- **Lenguaje:** Python (`3.14` en entorno local; dependencias declaradas en [`requirements.txt`](requirements.txt)).
- **Motor LLM:** API compatible con OpenAI sobre NVIDIA NIM (`https://integrate.api.nvidia.com/v1`), modelo `nvidia/nemotron-3.5-super-vl-120b-a12b` (`timeout=75.0`, `max_retries=0` en cliente OpenAI).
- **Validación y Contratos:** `Pydantic v2` (`pydantic>=2.0`) con esquema *Reasoning-First* (`explicacion` antes que `correcta`).
- **Verificación Matemática Simbólica:** `SymPy` dentro de una *sandbox* AST restringida (`src/math_verifier.py`) con autocorrección acotada (`max_retries=1`).
- **Auditoría Conceptual:** Juez Ciego *Blind LLM-as-a-Judge* (`src/auditor.py`) para preguntas sin `sympy_expr`.
- **Ingesta y Búsqueda Persistente:** `pypdf` (warnings silenciados en `logging.ERROR`) + `SQLite FTS5 / BM25` con detección de cambios por `SHA-256` (`src/database.py`, `src/pdf_loader.py`).
- **Carga Progresiva:** `concurrent.futures.ThreadPoolExecutor(max_workers=1)` con contexto adaptativo (`1200` chars / top-1 para Pregunta 1; `3500` chars / top-3 en paralelo para Preguntas 2–5) en `src/progressive_loader.py`.
- **Configuración y Tests:** `python-dotenv` y `pytest`.

---

## 2. Comandos Reales de Ejecución y Prueba

Ejecutar siempre desde la raíz del repositorio (`UNED-tutor-25/`):

```bash
# Ejecutar toda la suite de tests unitarios e integración (offline / sin consumo de API)
python -m pytest
python -m pytest -v

# Ejecutar la aplicación CLI interactiva
python main.py

# Verificar higiene de formato antes de commitear
git status
git diff --check
```

---

## 3. Reglas Estrictas de Seguridad y Datos Locales

1. **Nunca leer, imprimir, versionar, modificar ni borrar:**
   - `.env` (contiene `NVIDIA_API_KEY` real). Solo puede versionarse `.env.example`.
   - `data/*.db` (por ejemplo, `data/uned_tutor.db`, base SQLite local del usuario).
   - `apuntes/*.pdf` y subcarpetas de libros del usuario (`apuntes/matematicas/`, etc.).
   - `historial_fallos.txt` con registros reales de sesiones del usuario.
2. **Prohibido hardcodear API keys o fallbacks secretos** en el código fuente. Toda credencial se lee mediante `get_nvidia_api_key()` (`load_dotenv()` + `os.getenv("NVIDIA_API_KEY")`), fallando rápido con `ValueError`.
3. **Tests aislados:** Los tests en `tests/` deben usar exclusivamente `tmp_path`, `unittest.mock` y SQLite `:memory:`, sin crear archivos en `data/` ni realizar llamadas reales a la API de NVIDIA NIM.
4. **Sandbox `SymPy`:** Mantener intacto el filtrado AST y `{"__builtins__": {}}` en `src/math_verifier.py`. No introducir `eval()` sin validación AST previa.
5. **Thread-Safety en SQLite y OpenAI:** No compartir instancias de `sqlite3.Connection` ni clientes `OpenAI` mutables entre hilos; el hilo secundario debe crear sus propias instancias aisladas.

---

## 4. Política de Git y Control de Cambios

- **Ramas:** Trabajar en ramas de funcionalidad (`feat/...`, actualmente `feat/v2-beta-experimental`). No trabajar directamente sobre `main` salvo merges aprobados.
- **Commits pequeños y atómicos:** Realizar commits concretos solo tras verificar que `python -m pytest` pasa íntegramente en verde y `git diff --check` no reporta errores.
- **Cero acciones destructivas o remotas sin permiso:** **NUNCA** ejecutar `git push`, `git reset --hard`, `git clean -fd`, `git rebase` destructivo ni `rm` sobre archivos del proyecto sin autorización explícita del usuario.

---

## 5. Protocolo de Continuidad y Documentación (`PROGRESS.md`)

1. **Al iniciar cualquier sesión:** Leer `AGENTS.md`, `PROGRESS.md` y comprobar `git status` y `git log -n 3` antes de editar código.
2. **Antes de cerrar sesión, al completar un hito o ante una interrupción:** Actualizar [`PROGRESS.md`](PROGRESS.md) reflejando con exactitud factual qué está **VERIFICADO**, qué está solo **IMPLEMENTADO** y qué sigue **PENDIENTE DE VERIFICAR** (sin marcar como verificado nada que no se haya ejecutado realmente).
3. **Sin duplicaciones documentales:** Las decisiones técnicas de arquitectura se documentan en [`docs/ADR-001-modular-architecture.md`](docs/ADR-001-modular-architecture.md), [`docs/ADR-002-symbolic-verification-and-sqlite.md`](docs/ADR-002-symbolic-verification-and-sqlite.md) y [`docs/ADR-003-persistent-sqlite-search-index.md`](docs/ADR-003-persistent-sqlite-search-index.md). No crear archivos redundantes como `docs/DECISIONS.md`.
