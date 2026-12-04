"""Unit tests for official UNED scoring formulas and math topic detection."""

import pytest

from src.config import MATH_KEYWORDS, is_math_topic
from src.schemas import ExamResult
from src.scoring import calculate_uned_score, evaluate_exam


class TestUnedMathScoring:
    """Tests for UNED Advanced Mathematics (+1.25 / -0.30) formula."""

    def test_perfect_score(self) -> None:
        assert calculate_uned_score(aciertos=5, fallos=0, es_mate=True) == 10.0

    def test_all_wrong_floors_at_zero(self) -> None:
        assert calculate_uned_score(aciertos=0, fallos=5, es_mate=True) == 0.0

    def test_one_correct_four_wrong_positive_remainder(self) -> None:
        # (1 * 1.25) - (4 * 0.30) = 0.05 -> (0.05 / 6.25) * 10 = 0.08
        assert calculate_uned_score(aciertos=1, fallos=4, es_mate=True) == pytest.approx(0.08)

    def test_mixed_score(self) -> None:
        # (4 * 1.25) - (1 * 0.30) = 4.70 -> (4.70 / 6.25) * 10 = 7.52
        assert calculate_uned_score(aciertos=4, fallos=1, es_mate=True) == pytest.approx(7.52)


class TestUnedGeneralScoring:
    """Tests for UNED 4-option Sciences & General Track (aciertos - fallos / 3) formula."""

    def test_perfect_score(self) -> None:
        assert calculate_uned_score(aciertos=5, fallos=0, es_mate=False) == 10.0

    def test_all_wrong_floors_at_zero(self) -> None:
        assert calculate_uned_score(aciertos=0, fallos=5, es_mate=False) == 0.0

    def test_penalty_cancellation_to_zero(self) -> None:
        # 1 - (3 / 3) = 0
        assert calculate_uned_score(aciertos=1, fallos=3, es_mate=False, total_preguntas=4) == 0.0

    def test_negative_net_score_floors_at_zero(self) -> None:
        # 1 - (4 / 3) = -0.333... -> 0.0
        assert calculate_uned_score(aciertos=1, fallos=4, es_mate=False) == 0.0

    def test_mixed_score(self) -> None:
        # (3 - 2/3) * 2 = 4.666667
        assert calculate_uned_score(aciertos=3, fallos=2, es_mate=False) == pytest.approx(4.666667, rel=1e-5)


class TestScoringEdgeCases:
    """Tests for boundary conditions and ExamResult creation."""

    def test_zero_questions_returns_zero(self) -> None:
        assert calculate_uned_score(aciertos=0, fallos=0, es_mate=True, total_preguntas=0) == 0.0

    def test_negative_counts_raise_value_error(self) -> None:
        with pytest.raises(ValueError):
            calculate_uned_score(aciertos=-1, fallos=2, es_mate=True)
        with pytest.raises(ValueError):
            calculate_uned_score(aciertos=2, fallos=-1, es_mate=False)

    def test_answers_exceeding_total_raise_value_error(self) -> None:
        with pytest.raises(ValueError):
            calculate_uned_score(aciertos=4, fallos=2, es_mate=True, total_preguntas=5)

    def test_evaluate_exam_returns_schema(self) -> None:
        result = evaluate_exam(
            tema="Matrices",
            ronda=2,
            aciertos=4,
            fallos=1,
            es_mate=True,
            fallos_detalle=["Pregunta 3 fallada"],
        )
        assert isinstance(result, ExamResult)
        assert result.total_preguntas == 5
        assert result.nota_sobre_10 == pytest.approx(7.52)
        assert result.fallos_detalle == ["Pregunta 3 fallada"]


class TestMathTopicDetection:
    """Verify all math keywords trigger 3-option math mode."""

    @pytest.mark.parametrize("keyword", MATH_KEYWORDS)
    def test_all_math_keywords_detected(self, keyword: str) -> None:
        assert is_math_topic(f"Ejercicios de {keyword.upper()}") is True

    @pytest.mark.parametrize("topic", ["Física", "Sintaxis", "Inglés", "Cinemática"])
    def test_non_math_topics(self, topic: str) -> None:
        assert is_math_topic(topic) is False
