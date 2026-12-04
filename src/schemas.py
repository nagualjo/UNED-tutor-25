"""Pydantic data contracts for generated questions and exam evaluations."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

VALID_LETTERS: tuple[str, ...] = ("A", "B", "C", "D")


class Question(BaseModel):
    """Structured multiple-choice UNED question validated from LLM output."""

    pregunta: str = Field(min_length=1)
    opciones: list[str] = Field(min_length=3, max_length=4)
    explicacion: str = Field(min_length=1)
    correcta: Literal["A", "B", "C", "D"]
    sympy_expr: str | None = None
    verified: bool = False
    verification_method: Literal["sympy", "llm_judge", "unverified"] = "unverified"

    @field_validator("pregunta", "explicacion", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("sympy_expr", mode="before")
    @classmethod
    def _normalize_sympy_expr(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("correcta", mode="before")
    @classmethod
    def _normalize_correcta(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("opciones", mode="before")
    @classmethod
    def _clean_opciones(cls, value: object) -> object:
        if isinstance(value, list):
            return [str(opt).strip() for opt in value if str(opt).strip()]
        return value

    @model_validator(mode="after")
    def _check_correcta_within_options(self) -> Question:
        allowed_for_count = VALID_LETTERS[: len(self.opciones)]
        if self.correcta not in allowed_for_count:
            raise ValueError(
                f"Answer '{self.correcta}' is out of range for {len(self.opciones)} options "
                f"(expected one of {allowed_for_count})."
            )
        return self


class ExamResult(BaseModel):
    """Scored summary for a completed UNED exam round."""

    tema: str = ""
    ronda: int = Field(default=1, ge=1)
    es_mate: bool
    aciertos: int = Field(ge=0)
    fallos: int = Field(ge=0)
    total_preguntas: int = Field(ge=0)
    nota_sobre_10: float = Field(ge=0.0, le=10.0)
    fallos_detalle: list[str] = Field(default_factory=list)
