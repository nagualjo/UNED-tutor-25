"""Unit tests for SQLite persistence using an in-memory database."""

from __future__ import annotations

from src.database import TutorDatabase
from src.schemas import ExamResult, Question


def _sample_question(verified: bool = True) -> Question:
    return Question(
        pregunta="Calcula el determinante de [[2, 1], [4, 3]].",
        opciones=["A) 2", "B) 10", "C) -2"],
        correcta="A",
        explicacion="2*3 - 1*4 = 2.",
        sympy_expr="Matrix([[2, 1], [4, 3]]).det()",
        verified=verified,
    )


class TestTutorDatabaseInMemory:
    """Verify sessions, question_logs, topic stats, and pending mistake queries."""

    def test_save_session_and_topic_stats(self) -> None:
        with TutorDatabase(":memory:") as db:
            r1 = ExamResult(
                tema="Matrices",
                ronda=1,
                es_mate=True,
                aciertos=4,
                fallos=1,
                total_preguntas=5,
                nota_sobre_10=7.52,
            )
            r2 = ExamResult(
                tema="Matrices",
                ronda=2,
                es_mate=True,
                aciertos=5,
                fallos=0,
                total_preguntas=5,
                nota_sobre_10=10.0,
            )
            r3 = ExamResult(
                tema="Física",
                ronda=1,
                es_mate=False,
                aciertos=3,
                fallos=2,
                total_preguntas=5,
                nota_sobre_10=4.67,
            )

            s1 = db.save_session(r1, timestamp="2026-12-03T10:00:00+00:00")
            s2 = db.save_session(r2, timestamp="2026-12-03T10:15:00+00:00")
            s3 = db.save_session(r3, timestamp="2026-12-03T11:00:00+00:00")

            assert s1 == 1 and s2 == 2 and s3 == 3

            all_stats = db.get_topic_stats()
            assert len(all_stats) == 2
            mat_stats = db.get_topic_stats(topic="matrices")
            assert len(mat_stats) == 1
            assert mat_stats[0]["session_count"] == 2
            assert mat_stats[0]["total_questions"] == 10
            assert mat_stats[0]["total_correct"] == 9
            assert mat_stats[0]["accuracy_pct"] == 90.0
            assert mat_stats[0]["avg_score"] == 8.76

    def test_log_questions_and_query_pending_mistakes(self) -> None:
        with TutorDatabase(":memory:") as db:
            session_mat = db.save_session(
                ExamResult(
                    tema="Matrices",
                    ronda=1,
                    es_mate=True,
                    aciertos=1,
                    fallos=1,
                    total_preguntas=2,
                    nota_sobre_10=3.8,
                ),
                timestamp="2026-12-03T12:00:00+00:00",
            )
            session_fis = db.save_session(
                ExamResult(
                    tema="Física",
                    ronda=1,
                    es_mate=False,
                    aciertos=0,
                    fallos=1,
                    total_preguntas=1,
                    nota_sobre_10=0.0,
                ),
                timestamp="2026-12-03T12:05:00+00:00",
            )

            q_ok = _sample_question(verified=True)
            q_wrong_mat = Question(
                pregunta="Calcula la derivada de x^2.",
                opciones=["A) 2x", "B) x", "C) 2"],
                correcta="A",
                explicacion="La derivada de x^2 es 2x.",
                sympy_expr="diff(x**2, x)",
                verified=True,
            )
            q_wrong_fis = Question(
                pregunta="Unidad de energía en el SI.",
                opciones=["A) Julio", "B) Newton", "C) Vatio", "D) Ohmio"],
                correcta="A",
                explicacion="La energía se mide en Julios.",
                sympy_expr=None,
                verified=False,
            )

            db.log_question(session_mat, "Matrices", q_ok, user_answer="A", is_correct=True)
            db.log_question(session_mat, "Matrices", q_wrong_mat, user_answer="B", is_correct=False)
            db.log_question(session_fis, "Física", q_wrong_fis, user_answer="B", is_correct=False)

            all_mistakes = db.get_pending_mistakes()
            assert len(all_mistakes) == 2
            assert all_mistakes[0]["topic"] == "Física"
            assert all_mistakes[0]["is_verified"] is False
            assert all_mistakes[1]["topic"] == "Matrices"
            assert all_mistakes[1]["is_verified"] is True
            assert all_mistakes[1]["user_answer"] == "B"
            assert all_mistakes[1]["correct_answer"] == "A"

            mat_mistakes = db.get_pending_mistakes(topic="matrices")
            assert len(mat_mistakes) == 1
            assert mat_mistakes[0]["question_text"] == "Calcula la derivada de x^2."
