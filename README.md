
# 🎓 UNED +25 AI Study Tutor (`uned-tutor-25`)

An AI-powered exam simulator and personalized study assistant built in Python to prepare for the **UNED University Access Exam (+25)** in Spain (Engineering & Sciences track: Mathematics, Physics, Spanish Language, and English).

This project ingests official study guides and problem sets in PDF format, dynamically generates multiple-choice exams following official UNED grading rules, provides step-by-step explanations, and logs mistakes for spaced-repetition review.

---

##  Key Features (v1.5)

- **Automated PDF Ingestion (`pypdf`):** Extracts study material directly from local course PDFs placed in the `/apuntes` directory.
- **Structured Exam Generation (`JSON Mode`):** Uses LLM reasoning to generate 5-question multiple-choice tests tailored to any requested topic (e.g., *Matrices, Determinants, Kinematics, Syntax*).
- **Official UNED Scoring Formula:** Automatically calculates net scores applying the real exam penalty system (`Correct - Incorrect / 3`).
- **Automated Error Tracking:** Logs every missed question along with its step-by-step solution into `historial_fallos.txt` for weekly review sessions.
- **Reasoning-Model Output Sanitizer:** Includes regex post-processing to strip `<think>` blocks and clean unescaped math symbols so JSON parsing never breaks.

---

##  Engineering Challenges & Iterative Evolution

Building this tool involved solving real-world API and data-parsing challenges across multiple iterations:

- **v1.0 – Initial Prototype (Google Gemini API):** Built the core PDF parser and structured JSON exam generator. Encountered severe free-tier rate limits (`429 Resource Exhausted`) and model deprecation (`404` on legacy endpoints).
- **v1.2 – Multi-Provider Migration (NVIDIA NIM):** Migrated the inference engine to **NVIDIA NIM** using the OpenAI-compatible SDK (`nvidia/nemotron-3.5-super-vl-120b-a12b`) for higher stability and reasoning quality on math problems.
- **v1.3 – Token Truncation & Math Escaping Fix:** Reasoning models initially consumed the default `max_tokens` budget inside `<think>` tags, truncating the JSON output. Solved by increasing `max_tokens` to `8192` and sanitizing LaTeX backslashes.
- **v1.5 – Latency Resilience:** Added an extended `90s` request timeout and direct endpoint routing to ensure reliable execution even on unstable or high-latency internet connections.

---

##  Installation & Usage

1. **Clone the repository:**
   ```bash
   git clone https://github.com
   cd uned-tutor-25
   ```

2. **Install dependencies:**
   ```bash
   pip install openai pypdf
   ```

3. **Add your study materials:**
   Create a folder named `apuntes` in the root directory and place your `.pdf` study guides inside.

4. **Configure your API Key:**
   Open `tutor_uned.py` and insert your free [NVIDIA NIM API Key](https://nvidia.com) in the `api_key` field.

5. **Run the tutor:**
   ```bash
   python tutor_uned.py
   ```

---

##  Roadmap

- [x] **v1.0 – v1.5:** CLI exam simulator, PDF parser, UNED penalty calculator, and automated mistake logger.
- [ ] **v2.0 (Next):** Interactive Web UI (Streamlit / HTML-CSS) with topic selector, larger typography, and visual progress charts.
- [ ] **v2.5:** Local vector database (`ChromaDB` / `FAISS`) for full-book semantic search (RAG) across entire textbooks.
- [ ] **v3.0:** Containerization with `Docker` for portable deployment.

---

##  License

This project is licensed under the **MIT License** - see the [LICENSE](LICENSE) file for details.
