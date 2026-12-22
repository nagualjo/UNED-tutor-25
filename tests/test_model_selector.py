"""Unit tests for startup NVIDIA NIM model selection."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import main as cli_main
from src.config import AVAILABLE_MODELS, NVIDIA_MODEL, resolve_model_choice
from src.llm_client import NIMExamClient


class TestModelSelector:
    """Verify catalog entries, validation, CLI prompting, and client wiring."""

    def test_catalog_contains_expected_nvidia_models(self) -> None:
        model_ids = {model_id for _, model_id in AVAILABLE_MODELS.values()}
        assert model_ids == {
            NVIDIA_MODEL,
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "nvidia/nemotron-3.5-bolt-e4b",
        }

    @pytest.mark.parametrize(
        ("raw_choice", "expected_id"),
        [
            ("", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            ("   ", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            ("1", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            ("2", "nvidia/nemotron-3.5-lightning-30b-a3b"),
            (" 3 ", "nvidia/nemotron-3.5-bolt-e4b"),
        ],
    )
    def test_resolve_model_choice_valid(self, raw_choice: str, expected_id: str) -> None:
        _, model_id = resolve_model_choice(raw_choice)
        assert model_id == expected_id

    def test_resolve_model_choice_invalid_raises(self) -> None:
        with pytest.raises(ValueError, match="Opción de modelo inválida"):
            resolve_model_choice("9")

    def test_prompt_model_reprompts_until_valid(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        responses = iter(["99", "2"])
        monkeypatch.setattr("builtins.input", lambda _="": next(responses))

        label, model_id = cli_main._prompt_model()
        out = capsys.readouterr().out

        assert "Lightning" in label
        assert model_id == "nvidia/nemotron-3.5-lightning-30b-a3b"
        assert "Opción de modelo inválida" in out

    def test_nim_client_forwards_selected_model_to_sdk(self) -> None:
        payload = [
            {
                "pregunta": "Calcula det([[1, 0], [0, 1]]).",
                "opciones": ["A) 1", "B) 0", "C) 2"],
                "explicacion": "La matriz identidad tiene determinante 1.",
                "correcta": "A",
                "sympy_expr": "Matrix([[1, 0], [0, 1]]).det()",
            }
        ]
        mock_sdk = MagicMock()
        mock_sdk.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
        )

        client = NIMExamClient(
            model="nvidia/nemotron-3.5-bolt-e4b",
            client=mock_sdk,
        )
        questions, es_mate = client.generar_test("Apuntes", tema="Matrices", num_preguntas=1)

        assert es_mate is True
        assert len(questions) == 1
        assert questions[0].verified is True
        assert mock_sdk.chat.completions.create.call_args.kwargs["model"] == (
            "nvidia/nemotron-3.5-bolt-e4b"
        )
