"""Unit tests for LLM output parsing, Pydantic validation, env loading, and PDF partitioning."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from pypdf import PdfWriter

from src.config import (
    DEFAULT_TEMPERATURE,
    MAX_STUDY_CHARS,
    MAX_TOKENS,
    NVIDIA_MODEL,
    OPENAI_MAX_RETRIES,
    REQUEST_TIMEOUT,
    get_nvidia_api_key,
    resolve_subject_folder,
)
from src.llm_client import NIMExamClient, clean_and_parse_questions
from src.pdf_loader import load_pdfs, select_pdf_files


def _create_sample_pdf(path: Path) -> None:
    """Write a minimal valid PDF file to disk for testing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    with path.open("wb") as handle:
        writer.write(handle)


class TestThinkBlockAndPydanticParser:
    """Tests for <think> tag sanitization and Pydantic Question validation."""

    def test_strips_multiline_think_block_and_validates_questions(self) -> None:
        raw = """<think>
        Voy a pensar paso a paso sobre determinantes 2x2.
        Comprobando distractor [1, 2, 3].
        </think>
        Aquí tienes el examen:
        ```json
        [
          {
            "pregunta": "¿Cuál es el determinante de [[2, 1], [1, 3]]?",
            "opciones": ["A) 5", "B) 6", "C) 7"],
            "correcta": "a",
            "explicacion": "2*3 - 1*1 = 5."
          }
        ]
        ```"""
        questions = clean_and_parse_questions(raw)
        assert len(questions) == 1
        assert questions[0].correcta == "A"
        assert len(questions[0].opciones) == 3

    def test_validates_four_option_science_question(self) -> None:
        raw = """[
          {
            "pregunta": "¿Unidad de fuerza en el SI?",
            "opciones": ["A) Julio", "B) Newton", "C) Vatio", "D) Pascal"],
            "correcta": "B",
            "explicacion": "La fuerza se mide en Newtons."
          }
        ]"""
        questions = clean_and_parse_questions(raw)
        assert questions[0].correcta == "B"
        assert len(questions[0].opciones) == 4

    def test_rejects_out_of_range_answer_for_three_options(self) -> None:
        raw = """[
          {
            "pregunta": "Calcula 2 + 2",
            "opciones": ["A) 3", "B) 4", "C) 5"],
            "correcta": "D",
            "explicacion": "Error intencionado."
          }
        ]"""
        with pytest.raises(ValidationError):
            clean_and_parse_questions(raw)

    def test_rejects_missing_required_fields(self) -> None:
        raw = '[{"pregunta": "Incompleta", "opciones": ["A) 1", "B) 2", "C) 3"]}]'
        with pytest.raises(ValidationError):
            clean_and_parse_questions(raw)

    def test_rejects_empty_array(self) -> None:
        with pytest.raises(ValueError):
            clean_and_parse_questions("<think>nada</think>[]")

    def test_nim_client_uses_expected_params_with_mock(self) -> None:
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="""<think>ok</think>[
                          {
                            "pregunta": "Halla el rango de I2",
                            "opciones": ["A) 1", "B) 2", "C) 0"],
                            "correcta": "B",
                            "explicacion": "La matriz identidad 2x2 tiene rango 2."
                          }
                        ]"""
                    )
                )
            ]
        )
        client = NIMExamClient(client=mock_openai)
        questions, es_mate = client.generate_test(
            "Apuntes",
            tema="Matrices",
            ronda=1,
            enable_blind_audit=False,
        )

        assert es_mate is True
        assert len(questions) == 1
        assert REQUEST_TIMEOUT == 180.0
        assert OPENAI_MAX_RETRIES == 0
        assert MAX_STUDY_CHARS == 8000
        call_kwargs = mock_openai.chat.completions.create.call_args.kwargs
        assert call_kwargs["model"] == NVIDIA_MODEL
        assert call_kwargs["temperature"] == DEFAULT_TEMPERATURE
        assert call_kwargs["max_tokens"] == MAX_TOKENS


class TestEnvironmentConfig:
    """Tests for strict NVIDIA_API_KEY validation."""

    def test_missing_api_key_raises_descriptive_value_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("src.config.load_dotenv", lambda: False)
        monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
        with pytest.raises(ValueError, match="NVIDIA_API_KEY"):
            get_nvidia_api_key()

    def test_valid_api_key_returned(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("src.config.load_dotenv", lambda: False)
        monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-123")
        assert get_nvidia_api_key() == "nvapi-test-123"


class TestSubjectPartitioningAndFallback:
    """Tests for namespace partitioning of PDFs by subject and root fallback."""

    @pytest.mark.parametrize(
        ("topic", "expected"),
        [
            ("Matrices y Determinantes", "matematicas"),
            ("Cinemática y Dinámica", "fisica"),
            ("Sintaxis de la oración", "lengua"),
            ("English Grammar", "ingles"),
            ("Historia Contemporánea", None),
        ],
    )
    def test_resolve_subject_folder(self, topic: str, expected: str | None) -> None:
        assert resolve_subject_folder(topic) == expected

    def test_selects_only_subject_subfolder_pdfs_when_present(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        _create_sample_pdf(apuntes / "root_general.pdf")
        _create_sample_pdf(apuntes / "matematicas" / "matrices.pdf")
        _create_sample_pdf(apuntes / "fisica" / "cinematica.pdf")

        files, active_subject = select_pdf_files(tema="Matrices", base_dir=apuntes)
        assert active_subject == "matematicas"
        assert [f.name for f in files] == ["matrices.pdf"]

    def test_graceful_fallback_to_root_when_subfolder_empty_or_missing(
        self, tmp_path: Path
    ) -> None:
        apuntes = tmp_path / "apuntes"
        _create_sample_pdf(apuntes / "temario_general.pdf")
        (apuntes / "fisica").mkdir(parents=True)

        files, active_subject = select_pdf_files(tema="Física", base_dir=apuntes)
        assert active_subject is None
        assert [f.name for f in files] == ["temario_general.pdf"]

        files_missing, active_missing = select_pdf_files(tema="Inglés", base_dir=apuntes)
        assert active_missing is None
        assert [f.name for f in files_missing] == ["temario_general.pdf"]

    def test_load_pdfs_creates_missing_apuntes_folder_and_returns_empty(
        self, tmp_path: Path
    ) -> None:
        missing_dir = tmp_path / "apuntes"
        text = load_pdfs(tema="Matrices", base_dir=missing_dir)
        assert text == ""
        assert missing_dir.is_dir()
