
# 🎓 UNED +25 AI Study Tutor (`uned-tutor-25`)

An AI-powered exam simulator and study assistant built in Python for the **UNED University Access Exam (+25)** in Spain (Engineering & Sciences track: Advanced Mathematics, Physics, Spanish, and English) 

This project processes official study guides, textbooks, and past exam problem sets in PDF format, dynamically generates multiple-choice tests following real UNED grading rules, provides step-by-step explanations, and logs mistakes for spaced-repetition review.


## Key Features (v1.8)

* **Automated PDF Ingestion (`pypdf`):** Extracts material directly from local course PDFs in the `/apuntes` directory.
* **Isomorphic Exam Generation & Anti-Repetition Memory:** Generates 5-question tests with numerical/structural variations while tracking previous questions to prevent repetition.
* **Official Subject-Specific UNED Scoring:**
  * **Advanced Mathematics:** 3-option format (A, B, C) solvable without a calculator, applying the exact UNED grading formula (`+1.25` correct / `-0.30` incorrect).
  * **General Track & Sciences:** 4-option format (A, B, C, D) with net penalty scoring (`Correct - Incorrect / 3`).
* **Continuous Training Loop & Friday Review Logger:** Allows unlimited rounds or topic switching, logging missed questions into `historial_fallos.txt` with an end-of-session summary.
* **Output Sanitizer & Env Security:** Strips `<think>` blocks via regex, fixes unescaped math symbols, and supports `NVIDIA_API_KEY` environment variables.

## Engineering Evolution

* **v1.0 – v1.3:** Initial Google Gemini prototype, migration to NVIDIA NIM (`nvidia/nemotron-3.5-super-vl-120b-a12b`) for stability, and token limit/LaTeX fixes.
* **v1.5 – v1.8:** Added latency resilience (`timeout=90.0`), official UNED math scoring (`+1.25 / -0.30`), continuous multi-round practice, isomorphic variations, and session memory.
---

##  Engineering Challenges & Iterative Evolution

Building this tool involved solving real-world API and data-parsing challenges across multiple iterations:

- **v1.0 – Initial Prototype (Google Gemini API):** Built the core PDF parser and structured JSON exam generator. Encountered severe free-tier rate limits (`429 Resource Exhausted`) and model deprecation (`404` on legacy endpoints).
- **v1.2 – Multi-Provider Migration (NVIDIA NIM):** Migrated the inference engine to **NVIDIA NIM** using the OpenAI-compatible SDK (`nvidia/nemotron-3.5-super-vl-120b-a12b`) for higher stability and reasoning quality on math problems.
- **v1.3 – Token Truncation & Math Escaping Fix:** Reasoning models initially consumed the default `max_tokens` budget inside `<think>` tags, truncating the JSON output. Solved by increasing `max_tokens` to `8192` and sanitizing LaTeX backslashes.
- **v1.5 – Latency Resilience:** Added an extended `90s` request timeout and direct endpoint routing to ensure reliable execution even on unstable or high-latency internet connections.

---

## Installation & Step-by-Step Guide

If you want to run this virtual tutor on your own computer, follow these simple steps to set up the folders, libraries, and your study materials:

1. **Download or clone the project:**
   ```bash
   git clone https://github.com
   cd uned-tutor-25
   ```

2. **Install the required Python libraries:**
   Open your terminal (or VS Code terminal) inside the project folder and run:
   ```bash
   pip install openai pypdf
   ```
   *(You can also install them using `pip install -r requirements.txt`).*

3. **Create the `/apuntes` folder and add your PDF books:**
   Inside the main project directory, create a folder named **`apuntes`** and place all the `.pdf` study guides, textbooks, or past exams you want to study inside it. Your folder structure should look like this:
   ```text
   uned-tutor-25/
   ├── apuntes/
   │   ├── matematicas_curso_cero.pdf
   │   └── fisica_temario.pdf
   ├── tutor_uned.py
   └── README.md
   ```

4. **Add your free NVIDIA NIM API Key:**
   - Get a free API key at [://nvidia.com](https://://nvidia.com/).
   - Open `tutor_uned.py` and paste your key inside the `api_key="..."` field.

5. **Run the tutor and start practicing:**
   ```bash
   python tutor_uned.py
   ```
   - The script will automatically read your PDFs, ask you which topic you want to practice (e.g., *Matrices*), generate 5 multiple-choice questions, grade your answers with the official UNED penalty formula, and save your mistakes in `historial_fallos.txt` for later review.


---

##  Roadmap

- [x] **v1.0 – v1.5:** CLI exam simulator, PDF parser, UNED penalty calculator, and automated mistake logger.
- [ ] **v2.0:** Interactive visual UI (Streamlit / Desktop GUI) with topic selector, larger typography, and visual progress charts.
- [ ] **v2.2:** Standalone Windows executable (`.exe` via `PyInstaller`) with a built-in API key setup wizard (`config.json`) so anyone can run it without installing Python.
- [ ] **v2.5:** Local vector database (`ChromaDB` / `FAISS`) for full-book semantic search (RAG) across entire textbooks.
- [ ] **v3.0:** Containerization with `Docker` for portable cloud/server deployment.


---

##  License

This project is licensed under the **MIT License** - see the [LICENSE](LICENSE) file for details.


---
---
---


# 🎓 Tutor de Estudio con IA para Acceso UNED +25 (`uned-tutor-25`)

Un simulador de exámenes y asistente de estudio con IA en Python para la **Prueba de Acceso a la Universidad para Mayores de 25 años de la UNED** (Ingeniería y Ciencias: Matemáticas Avanzadas, Física, Lengua Castellana e Inglés).
Este proyecto procesa guías de estudio , libros y examenes de problemas oficiales en formato PDF, genera exámenes tipo test de forma dinámica siguiendo las normas reales de calificación de la UNED, ofrece explicaciones paso a paso y registra los fallos para su repaso espaciado.

## Características Principales (v1.8)

* **Ingesta Automatizada de PDF (`pypdf`):** Extrae contenido de archivos PDF locales en `/apuntes`.
* **Exámenes Isomórficos y Memoria Anti-Repetición:** Genera tests de 5 preguntas con variaciones evitando duplicados.
* **Calificación Oficial UNED:** 
  * *Matemáticas Avanzadas:* 3 opciones (A, B, C) sin calculadora (`+1,25` acierto / `-0,30` fallo).
  * *Ciencias:* 4 opciones (A, B, C, D) (`Aciertos - Errores / 3`).
* **Entrenamiento Continuo y Registro de Fallos:** Permite rondas ilimitadas y guarda errores en `historial_fallos.txt`.
* **Saneador y Seguridad:** Filtra etiquetas `<think>` y soporta `NVIDIA_API_KEY`.

## Evolución de Ingeniería

* **v1.0 – v1.3:** Prototipo en Google Gemini y migración a NVIDIA NIM (`nvidia/nemotron-3.5-super-vl-120b-a12b`).
* **v1.5 – v1.8:** Añadido `timeout=90.0`, puntuación oficial, práctica multi-ronda y memoria de sesión.



---

##  Características Principales (v1.5)

- **Ingesta Automatizada de PDF (`pypdf`):** Extrae el material de estudio directamente desde los archivos PDF locales guardados en la carpeta `/apuntes`.
- **Generación Estructurada de Exámenes (`JSON Mode`):** Utiliza el razonamiento de modelos de lenguaje (LLM) para crear pruebas tipo test de 5 preguntas adaptadas a cualquier tema solicitado (ej. *Matrices, Determinantes, Cinemática, Sintaxis*).
- **Fórmula Oficial de Calificación UNED:** Calcula automáticamente la nota neta aplicando el sistema real de penalización del examen (`Aciertos - Errores / 3`).
- **Registro Automático de Errores:** Guarda cada pregunta fallada junto con su resolución paso a paso en el archivo `historial_fallos.txt` para las sesiones semanales de repaso.
- **Saneador de Salida para Modelos de Razonamiento:** Incluye post-procesamiento con expresiones regulares (`regex`) para limpiar etiquetas `<think>` y símbolos matemáticos sin escapar, evitando fallos en la lectura del JSON.

---

##  Retos de Ingeniería y Evolución Iterativa

El desarrollo de esta herramienta implicó resolver problemas reales de conexión con APIs y procesamiento de datos a lo largo de varias versiones:

- **v1.0 – Prototipo Inicial (API de Google Gemini):** Construcción del lector base de PDF y del generador de exámenes en JSON estructurado. Se detectaron límites estrictos de velocidad en la capa gratuita (`429 Resource Exhausted`) y retirada de modelos heredados (`404`).
- **v1.2 – Migración Multi-Proveedor (NVIDIA NIM):** Migración del motor de inferencia a **NVIDIA NIM** utilizando el SDK compatible con OpenAI (`nvidia/nemotron-3.5-super-vl-120b-a12b`) para lograr mayor estabilidad y capacidad de razonamiento en problemas matemáticos.
- **v1.3 – Corrección de Truncado de Tokens y Símbolos Matemáticos:** Los modelos de razonamiento agotaban inicialmente el límite por defecto de `max_tokens` dentro de las etiquetas `<think>`, cortando el JSON final. Se resolvió ampliando `max_tokens` a `8192` y saneando las barras invertidas de LaTeX.
- **v1.5 – Resiliencia ante Latencia:** Se incorporó un tiempo de espera ampliado de `90s` (`timeout`) y enrutamiento directo al modelo para garantizar una ejecución estable incluso en conexiones a Internet lentas o de alta latencia.

---

##  Instalación y Guía Paso a Paso

Si quieres poner en marcha este tutor virtual en tu propio ordenador, sigue estos sencillos pasos para preparar las carpetas, instalar las librerías y cargar tus libros:

1. **Descarga o clona el proyecto:**
   ```bash
   git clone https://github.com
   cd uned-tutor-25
   ```

2. **Instala las librerías necesarias de Python:**
   Abre la terminal (o la terminal integrada de VS Code) dentro de la carpeta del proyecto y ejecuta:
   ```bash
   pip install openai pypdf
   ```
   *(También puedes instalarlas directamente con `pip install -r requirements.txt`).*

3. **Crea la carpeta `/apuntes` y añade los PDF de tus libros:**
   Dentro de la carpeta principal del proyecto, crea una subcarpeta llamada exactamente **`apuntes`** y mete ahí todos los archivos `.pdf` de tus libros, Cursos Cero o exámenes anteriores que quieras estudiar. La estructura debe quedar así:
   ```text
   uned-tutor-25/
   ├── apuntes/
   │   ├── matematicas_curso_cero.pdf
   │   └── fisica_temario.pdf
   ├── tutor_uned.py
   └── README.md
   ```

4. **Configura tu clave API gratuita de NVIDIA NIM:**
   - Consigue tu clave gratuita en [://nvidia.com](https://://nvidia.com/).
   - Abre el archivo `tutor_uned.py` y pega tu clave dentro de las comillas en el campo `api_key="..."`.

5. **Ejecuta el tutor y empieza a practicar:**
   ```bash
   python tutor_uned.py
   ```
   - El programa leerá automáticamente tus PDF, te preguntará qué tema quieres practicar hoy (por ejemplo, *Matrices*), generará un examen de 5 preguntas tipo test, calculará tu nota aplicando la penalización oficial de la UNED y guardará tus fallos explicados en `historial_fallos.txt` para que los repases el viernes.


---

##  Hoja de Ruta (Roadmap)

- [x] **v1.0 – v1.5:** Simulador de exámenes por consola (CLI), lector de PDF, calculadora de penalización UNED y registro automático de fallos.
- [ ] **v2.0:** Interfaz visual e interactiva (Streamlit / GUI de escritorio) con selector de temas, tipografía ampliada y gráficos de evolución de notas.
- [ ] **v2.2:** Ejecutable independiente para Windows (`.exe` mediante `PyInstaller`) con asistente inicial para guardar la clave API (`config.json`), permitiendo usarlo sin instalar Python.
- [ ] **v2.5:** Base de datos vectorial local (`ChromaDB` / `FAISS`) para búsqueda semántica (RAG) sobre libros de texto completos.
- [ ] **v3.0:** Contenerización con `Docker` para despliegue portable en servidores o nube.


---

##  Licencia

Este proyecto está bajo la **Licencia MIT** - consulta el archivo [LICENSE](LICENSE) para más detalles.

