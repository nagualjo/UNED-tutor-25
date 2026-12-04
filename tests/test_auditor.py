"""Unit tests for the Blind LLM-as-a-Judge auditor and Hybrid Verification Router."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.auditor import audit_conceptual_question
from src.llm_client import NIMExamClient
from src.schemas import Question


def _mock_chat_response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class TestBlindAuditor:
    """Verify blind prompt isolation and judge verdict handling."""

    def test_hides_correcta_and_explicacion_and_verifies_match(self) -> None:
        question = Question(
            pregunta="¿Cuál es el sujeto de 'Llueve mucho en Madrid'?",
            opciones=[
                "A) Madrid",
                "B) Oración impersonal (sin sujeto)",
                "C) Llueve",
                "D) Ello implícito",
            ],
            explicacion="SECRET_EXPLANATION_DO_NOT_LEAK",
            correcta="B",
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _mock_chat_response(
            "<think>Los verbos meteorológicos son impersonales.</think>\nB"
        )

        is_verified = audit_conceptual_question(question, mock_client)

        assert is_verified is True
        assert question.verified is True
        assert question.verification_method == "llm_judge"

        sent_messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
        combined_prompt = "\n".join(msg["content"] for msg in sent_messages)
        assert question.pregunta in combined_prompt
        assert "B) Oración impersonal (sin sujeto)" in combined_prompt
        assert "SECRET_EXPLANATION_DO_NOT_LEAK" not in combined_prompt
        assert "correcta" not in combined_prompt.lower() or "opción correcta" in combined_prompt.lower()

    def test_marks_unverified_on_judge_mismatch(self) -> None:
        question = Question(
            pregunta="Choose the correct conditional: If I ___ rich, I would travel.",
            opciones=["A) am", "B) were", "C) will be", "D) was being"],
            explicacion="Second conditional uses 'were'.",
            correcta="B",
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _mock_chat_response("A")

        is_verified = audit_conceptual_question(question, mock_client)

        assert is_verified is False
        assert question.verified is False
        assert question.verification_method == "unverified"

    def test_marks_unverified_when_api_call_fails(self) -> None:
        question = Question(
            pregunta="¿Qué categoría gramatical es 'rápidamente'?",
            opciones=["A) Adjetivo", "B) Adverbio", "C) Sustantivo", "D) Verbo"],
            explicacion="Termina en -mente y modifica al verbo.",
            correcta="B",
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = RuntimeError("Timeout")

        is_verified = audit_conceptual_question(question, mock_client)

        assert is_verified is False
        assert question.verified is False
        assert question.verification_method == "unverified"


class TestHybridVerificationRouter:
    """Verify routing between SymPy (math) and Blind LLM Judge (conceptual)."""

    def test_routes_sympy_and_conceptual_questions_appropriately(self) -> None:
        exam_payload = [
            {
                "pregunta": "Calcula det([[2, 1], [4, 3]]).",
                "opciones": ["A) 2", "B) 10", "C) -2"],
                "explicacion": "2*3 - 1*4 = 2.",
                "correcta": "A",
                "sympy_expr": "Matrix([[2, 1], [4, 3]]).det()",
            },
            {
                "pregunta": "¿Cuándo es invertible una matriz cuadrada A?",
                "opciones": [
                    "A) Cuando det(A) != 0",
                    "B) Cuando det(A) = 0",
                    "C) Solo si es diagonal",
                ],
                "explicacion": "Una matriz es invertible si y solo si su determinante es distinto de 0.",
                "correcta": "A",
                "sympy_expr": None,
            },
        ]

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [
            _mock_chat_response(json.dumps(exam_payload)),
            _mock_chat_response("A"),
        ]

        client = NIMExamClient(client=mock_client)
        questions, es_mate = client.generate_test("Apuntes matrices", tema="Matrices")

        assert es_mate is True
        assert mock_client.chat.completions.create.call_count == 2
        assert questions[0].verified is True
        assert questions[0].verification_method == "sympy"
        assert questions[1].verified is True
        assert questions[1].verification_method == "llm_judge"
