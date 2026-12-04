"""NVIDIA NIM OpenAI-compatible client, prompt builder, and response sanitizer."""

from __future__ import annotations

import json
import re
from openai import OpenAI

from src.config import (
    DEFAULT_TEMPERATURE,
    MAX_PREVIOUS_QUESTIONS,
    MAX_STUDY_CHARS,
    MAX_TOKENS,
    NVIDIA_BASE_URL,
    NVIDIA_MODEL,
    REQUEST_TIMEOUT,
    get_nvidia_api_key,
    is_math_topic,
)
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
) -> tuple[str, bool]:
    """Build the UNED isomorphic exam prompt and return (prompt_text, es_mate)."""
    es_mate = is_math_topic(tema)
    num_opciones = "3 opciones (A, B, C)" if es_mate else "4 opciones (A, B, C, D)"
    ejemplo_opciones = (
        '["A) ...", "B) ...", "C) ..."]'
        if es_mate
        else '["A) ...", "B) ...", "C) ...", "D) ..."]'
    )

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
    genera exactamente 5 preguntas tipo test sobre '{tema}' con {num_opciones}, donde solo una sea correcta.

    REGLAS DE VARIACIÓN Y CALIDAD UNED:
    1. NO copies literalmente los números ni las matrices de los ejemplos de los apuntes ni de rondas anteriores.
    2. Crea VARIACIONES EQUIVALENTES (isomórficas): cambia valores numéricos, signos, dimensiones de matrices (2x2 y 3x3), posiciones de incógnitas (ej. hallar 'k' o 'x') y mezcla preguntas conceptuales con ejercicios prácticos cortos.
    3. Si es Matemáticas, todos los cálculos deben poder resolverse a mano en 2-3 minutos SIN calculadora (números enteros sencillos o fracciones simples).
    4. Incluye distractores (opciones falsas) basados en errores típicos de alumnos (fallos de signo, confundir fila con columna, sumar en vez de multiplicar).
    5. Usa texto plano legible (evita barras invertidas de LaTeX para no romper el JSON) y explicaciones concisas (máximo 2 frases).
    {bloque_evitar}

    Devuelve EXCLUSIVAMENTE un array JSON válido con esta estructura:
    [
      {{
        "pregunta": "Texto de la pregunta",
        "opciones": {ejemplo_opciones},
        "correcta": "A",
        "explicacion": "Explicación breve y clara."
      }}
    ]
    
    APUNTES DE REFERENCIA:
    {contenido_estudio[:MAX_STUDY_CHARS]}
    """
    return prompt, es_mate


class NIMExamClient:
    """Wrapper over the NVIDIA NIM OpenAI-compatible chat completions API."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = NVIDIA_BASE_URL,
        model: str = NVIDIA_MODEL,
        timeout: float = REQUEST_TIMEOUT,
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
            )

    def generate_test(
        self,
        contenido_estudio: str,
        tema: str = "Matrices y Determinantes",
        ronda: int = 1,
        preguntas_previas: list[str] | None = None,
    ) -> tuple[list[Question], bool]:
        """Generate and validate a 5-question multiple-choice test for the given topic."""
        prompt, es_mate = build_isomorphic_prompt(
            contenido_estudio=contenido_estudio,
            tema=tema,
            ronda=ronda,
            preguntas_previas=preguntas_previas,
        )
        print(f"\nConectando con {self.model} (Ronda #{ronda} de '{tema}')...")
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
        return clean_and_parse_questions(contenido), es_mate
