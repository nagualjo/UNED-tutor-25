"""Unit tests for progressive 1 + 4 parallel exam generation."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from openai import OpenAI

import main as cli_main
from src.database import TutorDatabase
from src.llm_client import NIMExamClient, build_isomorphic_prompt
from src.pdf_loader import load_pdfs
from src.progressive_loader import EmptyStudyMaterialError, ProgressiveExamGenerator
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


def _write_multipage_pdf(path: Path, pages: list[str]) -> None:
    """Create a minimal valid multi-page PDF for adaptive top-K retrieval tests."""
    path.parent.mkdir(parents=True, exist_ok=True)
    objs: list[tuple[int, bytes]] = []
    page_ids: list[str] = []
    next_id = 4

    for text in pages:
        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1", "replace")
        objs.append(
            (content_id, b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
        )
        objs.append(
            (
                page_id,
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
                ).encode(),
            )
        )
        page_ids.append(f"{page_id} 0 R")

    all_objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, f"<< /Type /Pages /Kids [{' '.join(page_ids)}] /Count {len(pages)} >>".encode()),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        *objs,
    ]
    all_objs.sort(key=lambda item: item[0])

    chunks: list[bytes] = [b"%PDF-1.4\n"]
    offsets: list[int] = [0]
    pos = len(chunks[0])
    for oid, body in all_objs:
        offsets.append(pos)
        entry = f"{oid} 0 obj\n".encode() + body + b"\nendobj\n"
        chunks.append(entry)
        pos += len(entry)

    xref_pos = pos
    chunks.append(f"xref\n0 {len(all_objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        chunks.append(f"{off:010d} 00000 n \n".encode())
    chunks.append(
        f"trailer\n<< /Size {len(all_objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    path.write_bytes(b"".join(chunks))


class TestAdaptiveContextAndCliFlow:
    """Verify adaptive 1200/3500 context sizing and CLI end-to-end orchestration."""

    def test_adaptive_context_uses_1200_for_first_and_3500_for_batch(self) -> None:
        q1 = _make_question(1)
        q_rest = [_make_question(i) for i in range(2, 6)]

        loader_calls: list[dict[str, object]] = []
        llm_calls: list[dict[str, object]] = []

        def _fake_loader(**kwargs: object) -> str:
            loader_calls.append(dict(kwargs))
            return f"Contexto limitado a {kwargs['max_chars']} caracteres"

        mock_nim = MagicMock(spec=NIMExamClient)

        def _fake_generate(**kwargs: object) -> tuple[list[Question], bool]:
            llm_calls.append(dict(kwargs))
            if kwargs["num_preguntas"] == 1:
                return [q1], True
            return q_rest, True

        mock_nim.generate_test.side_effect = _fake_generate

        with ProgressiveExamGenerator(
            client=mock_nim,
            tema="Matrices",
            ronda=1,
            pdf_loader=_fake_loader,
        ) as generator:
            first_q, es_mate = generator.fetch_first()
            generator.start_background_batch(first_q)
            remaining = generator.get_remaining()

        assert es_mate is True
        assert len([first_q, *remaining]) == 5
        assert len(loader_calls) == 2
        assert loader_calls[0]["max_chars"] == 1200
        assert loader_calls[1]["max_chars"] == 3500
        assert llm_calls[0]["num_preguntas"] == 1
        assert llm_calls[1]["num_preguntas"] == 4
        assert q1.pregunta in llm_calls[1]["preguntas_previas"]

    def test_load_pdfs_enforces_top1_for_1200_and_top3_for_3500(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        pages = [
            f"Matrices cuadradas pagina {i} con determinantes y rango"
            for i in range(1, 6)
        ]
        _write_multipage_pdf(apuntes / "matematicas" / "matrices.pdf", pages)

        with TutorDatabase(":memory:") as db:
            ctx_one = load_pdfs(tema="Matrices", base_dir=apuntes, db=db, max_chars=1200)
            ctx_three = load_pdfs(tema="Matrices", base_dir=apuntes, db=db, max_chars=3500)

        assert ctx_one.count("Pág.") == 1
        assert len(ctx_one) <= 1200
        assert ctx_three.count("Pág.") == 3
        assert len(ctx_three) <= 3500

    def test_empty_study_material_raises(self) -> None:
        mock_nim = MagicMock(spec=NIMExamClient)
        generator = ProgressiveExamGenerator(
            client=mock_nim,
            tema="Matrices",
            pdf_loader=lambda **_: "",
        )
        with pytest.raises(EmptyStudyMaterialError):
            generator.fetch_first()

    def test_cli_handles_missing_api_key_gracefully(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr("src.config.load_dotenv", lambda: False)
        monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

        cli_main.run_exam()
        out = capsys.readouterr().out
        assert "Error de configuración" in out
        assert "NVIDIA_API_KEY" in out

    def test_cli_runs_full_progressive_round_and_persists_results(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        apuntes = tmp_path / "apuntes"
        _write_multipage_pdf(
            apuntes / "matematicas" / "algebra.pdf",
            ["Matrices identidad y determinantes de orden 2"],
        )

        mock_nim = MagicMock(spec=NIMExamClient)

        def _fake_generate(**kwargs: object) -> tuple[list[Question], bool]:
            if kwargs["num_preguntas"] == 1:
                return [_make_question(1, verified=True, method="sympy")], True
            return [
                _make_question(2, verified=True, method="sympy"),
                _make_question(3, verified=True, method="sympy"),
                _make_question(4, verified=True, method="sympy"),
                _make_question(5, verified=True, method="llm_judge"),
            ], True

        mock_nim.generate_test.side_effect = _fake_generate

        fake_main_file = tmp_path / "main.py"
        fake_main_file.write_text("", encoding="utf-8")
        monkeypatch.setattr(cli_main, "__file__", str(fake_main_file))
        monkeypatch.setattr(cli_main, "NIMExamClient", lambda: mock_nim)
        monkeypatch.setattr(
            "src.progressive_loader.DEFAULT_APUNTES_DIR",
            str(apuntes),
        )

        # Wrap ProgressiveExamGenerator to point base_dir to tmp_path/apuntes
        orig_cls = ProgressiveExamGenerator

        def _patched_generator(**kwargs: object) -> ProgressiveExamGenerator:
            kwargs["base_dir"] = apuntes
            return orig_cls(**kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(cli_main, "ProgressiveExamGenerator", _patched_generator)

        answers = iter(["Matrices", "A", "A", "A", "A", "B", "n"])
        monkeypatch.setattr("builtins.input", lambda _="": next(answers))

        cli_main.run_exam()
        out = capsys.readouterr().out

        assert "RESULTADO RONDA #1: 4/5 aciertos" in out
        assert "SESIÓN FINALIZADA | Aciertos globales: 4/5" in out
        assert (tmp_path / "historial_fallos.txt").exists()

        db_file = tmp_path / "data" / "uned_tutor.db"
        assert db_file.exists()
        with TutorDatabase(db_file) as db:
            stats = db.get_topic_stats("Matrices")
            assert len(stats) == 1
            assert stats[0]["total_questions"] == 5
            assert stats[0]["total_correct"] == 4
            mistakes = db.get_pending_mistakes("Matrices")
            assert len(mistakes) == 1
            assert mistakes[0]["user_answer"] == "B"

