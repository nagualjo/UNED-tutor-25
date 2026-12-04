"""Unit tests for progressive 1 + 4 parallel exam generation."""

from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from openai import OpenAI

from src.llm_client import NIMExamClient, build_isomorphic_prompt
from src.progressive_loader import ProgressiveExamGenerator
from src.schemas import Question


def _make_question(idx: int, verified: bool = True, method: str = "sympy") -> Question:
    return Question(
        pregunta=f"Pregunta {idx}: calcula det({idx}*I2).",
        opciones=[f"A) {idx ** 2}", f"B) {idx}", f"C) {idx + 1}"],
        explicacion=f"El determinante de {idx}*I2 es {idx ** 2}.",
        correcta="A",
        sympy_expr=f"Matrix([[{idx}, 0], [0, {idx}]]).det()" if method == "sympy" else None,
        verified=verified,
        verification_method=method,  # type: ignore[arg-type]
    )


def _mock_chat_response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class TestPromptParameterization:
    """Verify num_preguntas is reflected in isomorphic prompts."""

    def test_prompt_requests_exact_question_count(self) -> None:
        prompt_one, es_mate = build_isomorphic_prompt("Apuntes", tema="Matrices", num_preguntas=1)
        assert es_mate is True
        assert "exactamente 1 pregunta tipo test" in prompt_one
        assert "exactamente 1 objeto(s)" in prompt_one

        prompt_four, _ = build_isomorphic_prompt("Apuntes", tema="Matrices", num_preguntas=4)
        assert "exactamente 4 preguntas tipo test" in prompt_four
        assert "exactamente 4 objeto(s)" in prompt_four

    def test_invalid_num_preguntas_raises(self) -> None:
        with pytest.raises(ValueError):
            build_isomorphic_prompt("Apuntes", num_preguntas=0)


class TestProgressiveExamGenerator:
    """Verify 1 + 4 parallel orchestration, deduplication, and thread-safety."""

    def test_fetches_one_then_four_in_parallel_with_prev_question(self) -> None:
        q1 = _make_question(1, verified=True, method="sympy")
        q2 = _make_question(2, verified=True, method="sympy")
        q3 = _make_question(3, verified=True, method="sympy")
        q4 = _make_question(4, verified=True, method="sympy")
        q5 = _make_question(5, verified=True, method="llm_judge")

        calls: list[dict[str, object]] = []
        bg_thread_ids: list[int] = []
        main_thread_id = threading.get_ident()
        bg_started = threading.Event()

        mock_nim_client = MagicMock(spec=NIMExamClient)

        def _fake_generate_test(**kwargs: object) -> tuple[list[Question], bool]:
            calls.append(dict(kwargs))
            if kwargs["num_preguntas"] == 1:
                return [q1], True
            bg_thread_ids.append(threading.get_ident())
            bg_started.set()
            time.sleep(0.05)
            return [q2, q3, q4, q5], True

        mock_nim_client.generate_test.side_effect = _fake_generate_test

        with ProgressiveExamGenerator(
            client=mock_nim_client,
            contenido_estudio="Apuntes de álgebra",
            tema="Matrices",
            ronda=1,
            preguntas_previas=["Pregunta previa 0"],
        ) as generator:
            first_q, es_mate = generator.fetch_first()
            assert first_q == q1
            assert es_mate is True
            assert len(calls) == 1
            assert calls[0]["num_preguntas"] == 1
            assert calls[0]["preguntas_previas"] == ["Pregunta previa 0"]

            future = generator.start_background_batch(first_q)
            assert future is not None
            assert bg_started.wait(timeout=2.0)

            remaining = generator.get_remaining()

        all_questions = [first_q, *remaining]
        assert len(all_questions) == 5
        assert [q.pregunta for q in all_questions] == [
            q1.pregunta,
            q2.pregunta,
            q3.pregunta,
            q4.pregunta,
            q5.pregunta,
        ]
        assert all(q.verified for q in all_questions)
        assert len(calls) == 2
        assert calls[1]["num_preguntas"] == 4
        assert q1.pregunta in calls[1]["preguntas_previas"]
        assert "Pregunta previa 0" in calls[1]["preguntas_previas"]
        assert bg_thread_ids[0] != main_thread_id

    def test_end_to_end_with_mocked_openai_sdk_verifies_all_five(self) -> None:
        payload_one = [
            {
                "pregunta": "Calcula det([[1, 0], [0, 1]]).",
                "opciones": ["A) 1", "B) 0", "C) 2"],
                "explicacion": "La matriz identidad tiene determinante 1.",
                "correcta": "A",
                "sympy_expr": "Matrix([[1, 0], [0, 1]]).det()",
            }
        ]
        payload_four = [
            {
                "pregunta": "Calcula det([[1, 0], [0, 1]]).",  # Duplicate echoed by LLM -> filtered
                "opciones": ["A) 1", "B) 0", "C) 2"],
                "explicacion": "Duplicado.",
                "correcta": "A",
                "sympy_expr": "Matrix([[1, 0], [0, 1]]).det()",
            },
            {
                "pregunta": "Calcula det([[2, 0], [0, 3]]).",
                "opciones": ["A) 6", "B) 5", "C) 1"],
                "explicacion": "2 * 3 = 6.",
                "correcta": "A",
                "sympy_expr": "Matrix([[2, 0], [0, 3]]).det()",
            },
            {
                "pregunta": "Calcula det([[3, 1], [0, 2]]).",
                "opciones": ["A) 6", "B) 5", "C) 3"],
                "explicacion": "3 * 2 - 1 * 0 = 6.",
                "correcta": "A",
                "sympy_expr": "Matrix([[3, 1], [0, 2]]).det()",
            },
            {
                "pregunta": "¿Qué propiedad cumple det(A^T)?",
                "opciones": ["A) det(A^T) = det(A)", "B) det(A^T) = -det(A)", "C) Siempre 0"],
                "explicacion": "La traspuesta conserva el determinante.",
                "correcta": "A",
                "sympy_expr": None,
            },
            {
                "pregunta": "Calcula det([[4, 0], [0, 2]]).",
                "opciones": ["A) 8", "B) 6", "C) 2"],
                "explicacion": "4 * 2 = 8.",
                "correcta": "A",
                "sympy_expr": "Matrix([[4, 0], [0, 2]]).det()",
            },
        ]

        mock_sdk = MagicMock()
        mock_sdk.chat.completions.create.side_effect = [
            _mock_chat_response(json.dumps(payload_one)),
            _mock_chat_response(json.dumps(payload_four)),
            _mock_chat_response("A"),  # Blind judge for conceptual question #4
        ]
        nim_client = NIMExamClient(client=mock_sdk)

        with ProgressiveExamGenerator(
            client=nim_client,
            contenido_estudio="Apuntes",
            tema="Matrices",
            ronda=1,
        ) as generator:
            first_q, es_mate = generator.fetch_first()
            generator.start_background_batch(first_q)
            remaining = generator.get_remaining()

        all_questions = [first_q, *remaining]
        assert es_mate is True
        assert len(all_questions) == 5
        assert len({q.pregunta for q in all_questions}) == 5
        assert all_questions[0].verification_method == "sympy"
        assert all_questions[3].verification_method == "llm_judge"
        assert all(q.verified for q in all_questions)

    def test_background_worker_creates_isolated_openai_client(self) -> None:
        fg_sdk = OpenAI(
            api_key="test-key",
            base_url="https://integrate.api.nvidia.com/v1",
            timeout=75.0,
            max_retries=0,
        )
        fg_client = NIMExamClient(client=fg_sdk)
        generator = ProgressiveExamGenerator(
            client=fg_client,
            contenido_estudio="Apuntes",
            tema="Matrices",
        )
        bg_client = generator._create_background_client()
        assert bg_client is not fg_client
        assert bg_client.client is not fg_sdk
        assert isinstance(bg_client.client, OpenAI)
        assert bg_client.client.api_key == "test-key"

    def test_get_remaining_without_starting_raises(self) -> None:
        mock_nim_client = MagicMock(spec=NIMExamClient)
        generator = ProgressiveExamGenerator(
            client=mock_nim_client,
            contenido_estudio="Apuntes",
        )
        with pytest.raises(RuntimeError):
            generator.get_remaining()
