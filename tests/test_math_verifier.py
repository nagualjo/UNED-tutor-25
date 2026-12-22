"""Unit tests for SymPy symbolic verification, sandbox security, and LLM self-correction."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.llm_client import NIMExamClient
from src.math_verifier import safe_eval_sympy, verify_question
from src.schemas import Question


class TestSymbolicVerification:
    """Verify mathematical equivalence checks for determinants, derivatives, and integrals."""

    def test_verifies_correct_determinant(self) -> None:
        q = Question(
            pregunta="Calcula el determinante de [[2, 1], [4, 3]].",
            opciones=["A) 2", "B) 10", "C) -2"],
            correcta="A",
            explicacion="det = 2*3 - 1*4 = 2.",
            sympy_expr="Matrix([[2, 1], [4, 3]]).det()",
        )
        ok, value = verify_question(q)
        assert ok is True
        assert value == "2"
        assert q.verified is True

    def test_verifies_correct_numeric_derivative(self) -> None:
        q = Question(
            pregunta="Calcula f'(2) para f(x) = x^3 + 2x.",
            opciones=["A) 10", "B) 14", "C) 12"],
            correcta="B",
            explicacion="f'(x) = 3x^2 + 2; f'(2) = 14.",
            sympy_expr="diff(x**3 + 2*x, x).subs(x, 2)",
        )
        ok, value = verify_question(q)
        assert ok is True
        assert value == "14"
        assert q.verified is True

    def test_verifies_symbolic_derivative_with_implicit_multiplication(self) -> None:
        q = Question(
            pregunta="Halla la derivada de f(x) = x^3.",
            opciones=["A) 3x^2", "B) x^2", "C) 3x"],
            correcta="A",
            explicacion="La derivada de x^3 es 3x^2.",
            sympy_expr="diff(x**3, x)",
        )
        ok, value = verify_question(q)
        assert ok is True
        assert value == "3*x**2"
        assert q.verified is True

    def test_verifies_definite_integral(self) -> None:
        q = Question(
            pregunta="Calcula la integral definida de 3x^2 entre 0 y 2.",
            opciones=["A) 6", "B) 12", "C) 8"],
            correcta="C",
            explicacion="x^3 evaluado de 0 a 2 es 8.",
            sympy_expr="integrate(3*x**2, (x, 0, 2))",
        )
        ok, value = verify_question(q)
        assert ok is True
        assert value == "8"
        assert q.verified is True

    def test_verifies_equation_solution_and_rational(self) -> None:
        q_eq = Question(
            pregunta="Resuelve 2x - 6 = 0.",
            opciones=["A) x = 3", "B) x = -3", "C) x = 2"],
            correcta="A",
            explicacion="2x = 6 -> x = 3.",
            sympy_expr="solve(2*x - 6, x)",
        )
        ok_eq, _ = verify_question(q_eq)
        assert ok_eq is True
        assert q_eq.verified is True

        q_rat = Question(
            pregunta="Calcula 1/2 + 1/3.",
            opciones=["A) 2/5", "B) 5/6", "C) 1/6"],
            correcta="B",
            explicacion="(3 + 2) / 6 = 5/6.",
            sympy_expr="Rational(1, 2) + Rational(1, 3)",
        )
        ok_rat, _ = verify_question(q_rat)
        assert ok_rat is True
        assert q_rat.verified is True

    def test_rejects_llm_hallucination_and_returns_real_value(self) -> None:
        q = Question(
            pregunta="Calcula el determinante de [[2, 1], [4, 3]].",
            opciones=["A) 10", "B) 5", "C) -4"],
            correcta="A",
            explicacion="Alucinación del LLM.",
            sympy_expr="Matrix([[2, 1], [4, 3]]).det()",
        )
        ok, computed = verify_question(q)
        assert ok is False
        assert computed == "2"
        assert q.verified is False

    def test_conceptual_question_without_sympy_expr(self) -> None:
        q = Question(
            pregunta="¿Cuándo tiene inversa una matriz cuadrada?",
            opciones=["A) Cuando det(A) != 0", "B) Cuando det(A) = 0", "C) Siempre"],
            correcta="A",
            explicacion="Solo si su determinante es distinto de cero.",
            sympy_expr=None,
        )
        ok, computed = verify_question(q)
        assert ok is False
        assert computed is None
        assert q.verified is False


class TestSandboxSecurity:
    """Ensure malicious code injection in sympy_expr is strictly blocked."""

    @pytest.mark.parametrize(
        "malicious_expr",
        [
            "__import__('os').system('echo pwned')",
            "open('/etc/passwd').read()",
            "(1).__class__.__base__.__subclasses__()",
            "eval('1 + 1')",
            "os.getcwd()",
            "[x for x in range(5)]",
            "(lambda x: x + 1)(2)",
        ],
    )
    def test_blocks_malicious_sympy_expr(self, malicious_expr: str) -> None:
        with pytest.raises(ValueError):
            safe_eval_sympy(malicious_expr)

        q = Question(
            pregunta="Test de seguridad",
            opciones=["A) 1", "B) 2", "C) 3"],
            correcta="A",
            explicacion="Bloqueado.",
            sympy_expr=malicious_expr,
        )
        ok, feedback = verify_question(q)
        assert ok is False
        assert q.verified is False
        assert feedback is not None and "Error evaluando sympy_expr" in feedback


class TestSelfCorrectionLoop:
    """Verify bounded LLM self-correction triggered by SymPy mismatches."""

    @staticmethod
    def _mock_response(payload: list[dict[str, object]]) -> SimpleNamespace:
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
        )

    def test_self_corrects_failed_question_within_retries(self) -> None:
        initial_payload = [
            {
                "pregunta": "¿Qué es una matriz identidad?",
                "opciones": ["A) Diagonal de unos", "B) Todo ceros", "C) No cuadrada"],
                "correcta": "A",
                "explicacion": "Tiene 1s en la diagonal principal.",
                "sympy_expr": None,
            },
            {
                "pregunta": "Calcula det([[2, 1], [4, 3]]).",
                "opciones": ["A) 99", "B) 5", "C) -2"],
                "correcta": "A",
                "explicacion": "Cálculo erróneo inicial.",
                "sympy_expr": "Matrix([[2, 1], [4, 3]]).det()",
            },
        ]
        corrected_payload = [
            {
                "pregunta": "Calcula det([[2, 1], [4, 3]]).",
                "opciones": ["A) 2", "B) 5", "C) -2"],
                "correcta": "A",
                "explicacion": "2*3 - 1*4 = 2.",
                "sympy_expr": "Matrix([[2, 1], [4, 3]]).det()",
            }
        ]

        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = [
            self._mock_response(initial_payload),
            self._mock_response(corrected_payload),
        ]

        client = NIMExamClient(client=mock_openai)
        questions, es_mate = client.generate_test(
            "Apuntes matrices",
            tema="Matrices",
            max_retries=1,
            enable_blind_audit=False,
        )

        assert es_mate is True
        assert mock_openai.chat.completions.create.call_count == 2
        correction_call_prompt = mock_openai.chat.completions.create.call_args_list[1].kwargs["messages"][1]["content"]
        assert "2" in correction_call_prompt
        assert questions[0].verified is False
        assert questions[0].verification_method == "unverified"
        assert questions[1].verified is True
        assert questions[1].verification_method == "sympy"
        assert questions[1].opciones[0] == "A) 2"

    def test_stops_after_max_retries_when_hallucination_persists(self) -> None:
        bad_payload = [
            {
                "pregunta": "Calcula det([[2, 1], [4, 3]]).",
                "opciones": ["A) 99", "B) 5", "C) -2"],
                "correcta": "A",
                "explicacion": "Sigue mal.",
                "sympy_expr": "Matrix([[2, 1], [4, 3]]).det()",
            }
        ]
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = [
            self._mock_response(bad_payload),
            self._mock_response(bad_payload),
        ]

        client = NIMExamClient(client=mock_openai)
        questions, _ = client.generate_test(
            "Apuntes",
            tema="Matrices",
            max_retries=1,
            enable_blind_audit=False,
        )

        assert mock_openai.chat.completions.create.call_count == 2
        assert questions[0].verified is False
        assert questions[0].verification_method == "unverified"

    def test_correction_prompt_includes_exact_schema_keys(self) -> None:
        from src.llm_client import build_correction_prompt

        failed_q = Question(
            pregunta="Calcula det([[1, 2], [3, 4]]).",
            opciones=["A) 10", "B) -2", "C) 2"],
            explicacion="Error inicial.",
            correcta="A",
            sympy_expr="Matrix([[1, 2], [3, 4]]).det()",
        )
        prompt = build_correction_prompt(
            tema="Matrices",
            es_mate=True,
            failed_items=[(2, failed_q, "-2")],
        )
        assert "- Enunciado:" not in prompt
        assert '"pregunta":' in prompt
        assert '"opciones":' in prompt
        assert '"explicacion":' in prompt
        assert '"correcta":' in prompt
        assert '"sympy_expr":' in prompt

    def test_preserves_valid_questions_if_correction_schema_fails(self) -> None:
        initial_payload = [
            {
                "pregunta": "Calcula det([[2, 0], [0, 3]]).",
                "opciones": ["A) 6", "B) 5", "C) 1"],
                "explicacion": "2 * 3 = 6.",
                "correcta": "A",
                "sympy_expr": "Matrix([[2, 0], [0, 3]]).det()",
            },
            {
                "pregunta": "Calcula det([[2, 1], [4, 3]]).",
                "opciones": ["A) 99", "B) 5", "C) -2"],
                "explicacion": "Incorrecta inicial.",
                "correcta": "A",
                "sympy_expr": "Matrix([[2, 1], [4, 3]]).det()",
            },
        ]
        malformed_correction = [
            {
                "enunciado": "Para la matriz [[2, 1], [4, 3]]...",
                "opciones": ["A) 2", "B) 5", "C) -2"],
                "explicacion": "Clave equivocada 'enunciado'.",
                "correcta": "A",
                "sympy_expr": "Matrix([[2, 1], [4, 3]]).det()",
            }
        ]
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = [
            self._mock_response(initial_payload),
            self._mock_response(malformed_correction),
        ]

        client = NIMExamClient(client=mock_openai)
        questions, _ = client.generate_test(
            "Apuntes",
            tema="Matrices",
            max_retries=1,
            enable_blind_audit=False,
        )

        assert len(questions) == 2
        assert questions[0].verified is True
        assert questions[0].verification_method == "sympy"
        assert questions[1].verified is False
        assert questions[1].verification_method == "unverified"
