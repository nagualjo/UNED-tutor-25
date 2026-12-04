"""Blind LLM-as-a-Judge auditor for conceptual and non-mathematical questions."""

from __future__ import annotations

import re
from openai import OpenAI

from src.config import NVIDIA_MODEL
from src.schemas import VALID_LETTERS, Question

AUDITOR_SYSTEM_PROMPT: str = (
    "Eres un auditor ciego independiente de exámenes oficiales de la UNED. "
    "Lee únicamente el enunciado y las opciones, resuelve la pregunta por tu cuenta "
    "y responde EXCLUSIVAMENTE con una única letra (A, B, C o D), sin explicaciones."
)


def _extract_auditor_letter(raw_response: str, max_options: int) -> str | None:
    """Strip <think> blocks and extract the single answer letter chosen by the judge."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_response, flags=re.DOTALL).strip().upper()
    allowed = VALID_LETTERS[:max_options]

    if cleaned in allowed:
        return cleaned

    match = re.search(r"\b([A-D])\b", cleaned)
    if match and match.group(1) in allowed:
        return match.group(1)
    return None


def audit_conceptual_question(
    question: Question,
    client: OpenAI,
    model: str = NVIDIA_MODEL,
) -> bool:
    """Blindly verify a conceptual question by hiding `correcta` and `explicacion`.

    Sends only `question.pregunta` and `question.opciones` to the judge LLM.
    If the judge's answer matches `question.correcta`, marks `verified=True` and
    `verification_method="llm_judge"`.
    """
    opciones_texto = "\n".join(question.opciones)
    user_prompt = (
        f"Pregunta:\n{question.pregunta}\n\n"
        f"Opciones:\n{opciones_texto}\n\n"
        "Responde únicamente con la letra de la opción correcta (A, B, C o D)."
    )

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
            max_tokens=1024,
        )
        raw_content = response.choices[0].message.content or ""
    except Exception:
        question.verified = False
        question.verification_method = "unverified"
        return False

    judge_letter = _extract_auditor_letter(raw_content, max_options=len(question.opciones))
    if judge_letter == question.correcta:
        question.verified = True
        question.verification_method = "llm_judge"
        return True

    question.verified = False
    question.verification_method = "unverified"
    return False
