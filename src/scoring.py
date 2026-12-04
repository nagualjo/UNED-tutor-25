"""Official UNED +25 exam scoring formulas."""

from __future__ import annotations

from src.schemas import ExamResult

MATH_POINTS_CORRECT: float = 1.25
MATH_PENALTY_WRONG: float = 0.30


def calculate_uned_score(
    aciertos: int,
    fallos: int,
    es_mate: bool,
    total_preguntas: int | None = None,
) -> float:
    """Compute the normalized UNED score on a 0-10 scale.

    - Advanced Mathematics (3 options): +1.25 per correct, -0.30 per wrong,
      normalized against max raw points (total_preguntas * 1.25; 6.25 for 5 questions).
    - General Track & Sciences (4 options): net score (aciertos - fallos / 3),
      normalized to 10 (multiplied by 2 for 5 questions).
    """
    if aciertos < 0 or fallos < 0:
        raise ValueError("aciertos and fallos must be non-negative integers.")

    total = total_preguntas if total_preguntas is not None else (aciertos + fallos)
    if total < 0:
        raise ValueError("total_preguntas must be non-negative.")
    if total == 0:
        return 0.0
    if aciertos + fallos > total:
        raise ValueError("aciertos + fallos cannot exceed total_preguntas.")

    if es_mate:
        max_raw = total * MATH_POINTS_CORRECT
        raw_points = max(0.0, (aciertos * MATH_POINTS_CORRECT) - (fallos * MATH_PENALTY_WRONG))
        score = (raw_points / max_raw) * 10.0
    else:
        net_correct = max(0.0, aciertos - (fallos / 3.0))
        score = (net_correct / total) * 10.0

    return min(10.0, round(score, 6))


def evaluate_exam(
    tema: str,
    ronda: int,
    aciertos: int,
    fallos: int,
    es_mate: bool,
    fallos_detalle: list[str] | None = None,
    total_preguntas: int | None = None,
) -> ExamResult:
    """Calculate the UNED grade and return a validated ExamResult schema."""
    total = total_preguntas if total_preguntas is not None else (aciertos + fallos)
    nota = calculate_uned_score(
        aciertos=aciertos,
        fallos=fallos,
        es_mate=es_mate,
        total_preguntas=total,
    )
    return ExamResult(
        tema=tema,
        ronda=ronda,
        es_mate=es_mate,
        aciertos=aciertos,
        fallos=fallos,
        total_preguntas=total,
        nota_sobre_10=nota,
        fallos_detalle=fallos_detalle or [],
    )
