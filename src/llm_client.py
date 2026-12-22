"""NVIDIA NIM OpenAI-compatible client, prompt builder, and Hybrid Verification Router."""

from __future__ import annotations

import json
import re
from openai import OpenAI

from src.auditor import audit_conceptual_question
from src.config import (
    DEFAULT_TEMPERATURE,
    MAX_PREVIOUS_QUESTIONS,
    MAX_STUDY_CHARS,
    MAX_TOKENS,
    NVIDIA_BASE_URL,
    NVIDIA_MODEL,
    OPENAI_MAX_RETRIES,
    REQUEST_TIMEOUT,
    get_nvidia_api_key,
    is_math_topic,
)
from src.math_verifier import verify_question
from src.schemas import Question

SYSTEM_PROMPT: str = (
    "Eres un examinador oficial de la UNED. "
    "Responde únicamente con JSON válido sin bloques de código ni LaTeX."
)


def clean_and_parse_questions(raw_response: str) -> list[Question]:
    """Strip reasoning <think> blocks, extract the JSON array, and validate via Pydantic."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_response, flags=re.DOTALL).strip()
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1 and end >= start:
        cleaned = cleaned[start : end + 1]

    parsed = json.loads(cleaned)
    if not isinstance(parsed, list) or not parsed:
        raise ValueError("LLM response must contain a non-empty JSON array of questions.")

    return [Question.model_validate(item) for item in parsed]


def build_isomorphic_prompt(
    contenido_estudio: str,
    tema: str = "Matrices y Determinantes",
    ronda: int = 1,
    preguntas_previas: list[str] | None = None,
    num_preguntas: int = 5,
) -> tuple[str, bool]:
    """Build the UNED isomorphic exam prompt (Reasoning-First JSON) and return (prompt, es_mate)."""
    if num_preguntas < 1:
        raise ValueError("num_preguntas must be at least 1.")

    es_mate = is_math_topic(tema)
    num_opciones = "3 opciones (A, B, C)" if es_mate else "4 opciones (A, B, C, D)"
    etiqueta_preguntas = "pregunta" if num_preguntas == 1 else "preguntas"
    ejemplo_opciones = (
        '["A) ...", "B) ...", "C) ..."]'
        if es_mate
        else '["A) ...", "B) ...", "C) ...", "D) ..."]'
    )
    sympy_rule = (
        '6. OBLIGATORIO EN CÁLCULOS: Si la pregunta implica cálculo matemático, rellena "sympy_expr" '
        'con una expresión pura Python/SymPy evaluable (usando Matrix, det, diff, integrate, solve, '
        'simplify, Rational, sqrt, pi, E; ej. "Matrix([[2, 1], [4, 3]]).det()" o '
        '"diff(x**3 + 2*x, x).subs(x, 2)"). Si es puramente conceptual, usa null.\n'
        if es_mate
        else '6. Usa "sympy_expr": null si la pregunta no requiere verificación algebraica con SymPy.\n'
    )
    ejemplo_sympy = '"Matrix([[2, 1], [4, 3]]).det()"' if es_mate else "null"

    bloque_evitar = ""
    if preguntas_previas:
        ultimas = "\n".join(f"- {p}" for p in preguntas_previas[-MAX_PREVIOUS_QUESTIONS:])
        bloque_evitar = f"""
    PROHIBIDO REPETIR ESTAS PREGUNTAS YA REALIZADAS EN RONDAS ANTERIORES (cambia números, matrices, signos y planteamiento):
    {ultimas}
    """

    prompt = f"""
    Eres un profesor titular examinador de la Prueba de Acceso +25 de la UNED (España).
    Esta es la ronda de práctica #{ronda}.
    Basándote estrictamente en el nivel, temario y estilo oficial de los exámenes de la UNED reflejados en los apuntes,
    genera exactamente {num_preguntas} {etiqueta_preguntas} tipo test sobre '{tema}' con {num_opciones}, donde solo una sea correcta.

    REGLAS DE VARIACIÓN Y CALIDAD UNED:
    1. NO copies literalmente los números ni las matrices de los ejemplos de los apuntes ni de rondas anteriores.
    2. Crea VARIACIONES EQUIVALENTES (isomórficas): cambia valores numéricos, signos, dimensiones de matrices (2x2 y 3x3), posiciones de incógnitas (ej. hallar 'k' o 'x') y mezcla preguntas conceptuales con ejercicios prácticos cortos.
    3. Si es Matemáticas, todos los cálculos deben poder resolverse a mano en 2-3 minutos SIN calculadora (números enteros sencillos o fracciones simples).
    4. Incluye distractores (opciones falsas) basados en errores típicos de alumnos (fallos de signo, confundir fila con columna, sumar en vez de multiplicar).
    5. Usa texto plano legible (evita barras invertidas de LaTeX para no romper el JSON) y razona paso a paso en "explicacion" (máximo 2 frases) ANTES de escribir "correcta".
    {sympy_rule}{bloque_evitar}

    Devuelve EXCLUSIVAMENTE un array JSON válido con exactamente {num_preguntas} objeto(s) con esta estructura (manteniendo "explicacion" antes de "correcta"):
    [
      {{
        "pregunta": "Texto de la pregunta",
        "opciones": {ejemplo_opciones},
        "explicacion": "Razonamiento breve y claro paso a paso.",
        "correcta": "A",
        "sympy_expr": {ejemplo_sympy}
      }}
    ]
    
    APUNTES DE REFERENCIA:
    {contenido_estudio[:MAX_STUDY_CHARS]}
    """
    return prompt, es_mate


def build_correction_prompt(
    tema: str,
    es_mate: bool,
    failed_items: list[tuple[int, Question, str]],
) -> str:
    """Build a targeted prompt asking the LLM to fix only questions rejected by SymPy."""
    num_opciones = "3 opciones (A, B, C)" if es_mate else "4 opciones (A, B, C, D)"
    ejemplo_opciones = (
        '["A) ...", "B) ...", "C) ..."]'
        if es_mate
        else '["A) ...", "B) ...", "C) ...", "D) ..."]'
    )
    ejemplo_sympy = '"Matrix([[2, 1], [4, 3]]).det()"' if es_mate else "null"
    detalles = "\n\n".join(
        f"Pregunta fallida #{idx + 1}:\n"
        f"- pregunta: {q.pregunta}\n"
        f"- opciones: {q.opciones}\n"
        f"- correcta: {q.correcta}\n"
        f"- sympy_expr: {q.sympy_expr}\n"
        f"- Resultado exacto calculado por SymPy / Error: {feedback}"
        for idx, q, feedback in failed_items
    )

    return f"""
    El verificador matemático simbólico SymPy detectó discrepancias en {len(failed_items)} pregunta(s) sobre '{tema}'.
    Regenera ÚNICAMENTE esas {len(failed_items)} pregunta(s) en el mismo orden, manteniendo {num_opciones} y asegurándote de que:
    1. Redactes primero "explicacion" reflejando el cálculo correcto antes de indicar "correcta".
    2. La opción marcada en "correcta" coincida EXACTAMENTE con el cálculo matemático real.
    3. El campo "sympy_expr" sea una expresión pura Python/SymPy válida y consistente con la pregunta y la respuesta correcta.
    4. Uses EXACTAMENTE las claves JSON: "pregunta", "opciones", "explicacion", "correcta" y "sympy_expr" (no uses "enunciado" ni otros nombres).

    {detalles}

    Devuelve EXCLUSIVAMENTE un array JSON válido con exactamente {len(failed_items)} objeto(s) con esta estructura:
    [
      {{
        "pregunta": "Texto de la pregunta",
        "opciones": {ejemplo_opciones},
        "explicacion": "Razonamiento breve y claro paso a paso.",
        "correcta": "A",
        "sympy_expr": {ejemplo_sympy}
      }}
    ]
    """


class NIMExamClient:
    """Wrapper over NVIDIA NIM API with Hybrid Verification (SymPy + Blind LLM Judge)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = NVIDIA_BASE_URL,
        model: str = NVIDIA_MODEL,
        timeout: float = REQUEST_TIMEOUT,
        openai_max_retries: int = OPENAI_MAX_RETRIES,
        client: OpenAI | None = None,
    ) -> None:
        self.model = model
        if client is not None:
            self.client = client
        else:
            resolved_key = api_key if api_key is not None else get_nvidia_api_key()
            self.client = OpenAI(
                base_url=base_url,
                api_key=resolved_key,
                timeout=timeout,
                max_retries=openai_max_retries,
            )

    def _request_questions(self, prompt: str) -> list[Question]:
        """Execute a chat completion request and parse validated Question models."""
        respuesta = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=DEFAULT_TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
        contenido = respuesta.choices[0].message.content or ""
        return clean_and_parse_questions(contenido)

    @staticmethod
    def _collect_unverified_sympy(questions: list[Question]) -> list[tuple[int, Question, str]]:
        """Run SymPy verification on computational questions and return failed items."""
        failed: list[tuple[int, Question, str]] = []
        for idx, question in enumerate(questions):
            if question.sympy_expr is None:
                continue
            is_valid, feedback = verify_question(question)
            if not is_valid:
                failed.append((idx, question, feedback or "No se pudo verificar la expresión."))
        return failed

    def _audit_non_sympy_questions(
        self,
        questions: list[Question],
        verbose: bool = True,
    ) -> None:
        """Route conceptual/non-math questions (sympy_expr is None) to the blind LLM judge."""
        conceptual_indices = [i for i, q in enumerate(questions) if q.sympy_expr is None]
        if not conceptual_indices:
            return
        if verbose:
            print(
                f"🧑‍⚖️ Auditando {len(conceptual_indices)} pregunta(s) conceptual(es) con juez ciego...",
                flush=True,
            )
        for idx in conceptual_indices:
            audit_conceptual_question(questions[idx], self.client, model=self.model)

    def generate_test(
        self,
        contenido_estudio: str,
        tema: str = "Matrices y Determinantes",
        ronda: int = 1,
        preguntas_previas: list[str] | None = None,
        max_retries: int = 1,
        enable_blind_audit: bool = True,
        num_preguntas: int = 5,
        verbose: bool = True,
    ) -> tuple[list[Question], bool]:
        """Generate `num_preguntas` questions routed through SymPy or Blind LLM-as-a-Judge."""
        prompt, es_mate = build_isomorphic_prompt(
            contenido_estudio=contenido_estudio,
            tema=tema,
            ronda=ronda,
            preguntas_previas=preguntas_previas,
            num_preguntas=num_preguntas,
        )
        if verbose:
            print(
                f"\nConectando con {self.model} (Ronda #{ronda} de '{tema}', {num_preguntas} pregunta(s))...",
                flush=True,
            )
        questions = self._request_questions(prompt)

        failed = self._collect_unverified_sympy(questions)
        attempt = 0
        while failed and attempt < max_retries:
            attempt += 1
            if verbose:
                failed_nums = ", ".join(f"#{idx + 1}" for idx, _, _ in failed)
                print(
                    f"🔍 Pregunta(s) {failed_nums} fallaron verificación SymPy; "
                    f"regenerando (intento {attempt}/{max_retries})...",
                    flush=True,
                )
            correction_prompt = build_correction_prompt(tema=tema, es_mate=es_mate, failed_items=failed)
            try:
                regenerated = self._request_questions(correction_prompt)
            except Exception as exc:
                if verbose:
                    print(
                        f"⚠️ No se pudo regenerar la(s) pregunta(s) {failed_nums}: {exc}. "
                        "Se conservan marcadas como no verificadas.",
                        flush=True,
                    )
                break

            still_failed: list[tuple[int, Question, str]] = []
            for (orig_idx, orig_q, orig_feedback), fixed_q in zip(failed, regenerated):
                questions[orig_idx] = fixed_q
                if fixed_q.sympy_expr is not None:
                    is_valid, feedback = verify_question(fixed_q)
                    if not is_valid:
                        still_failed.append(
                            (orig_idx, fixed_q, feedback or "No se pudo verificar la expresión.")
                        )
            for leftover_idx, leftover_q, leftover_feedback in failed[len(regenerated) :]:
                still_failed.append((leftover_idx, leftover_q, leftover_feedback))
            failed = still_failed

        if enable_blind_audit:
            self._audit_non_sympy_questions(questions, verbose=verbose)

        return questions, es_mate

    generar_test = generate_test
