"""Progressive 1 + 4 parallel exam generator with adaptive SQLite context."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any
from openai import OpenAI

from src.config import DEFAULT_APUNTES_DIR
from src.database import TutorDatabase
from src.llm_client import NIMExamClient
from src.pdf_loader import cargar_apuntes, load_pdfs
from src.schemas import Question

FIRST_QUESTION_MAX_CHARS: int = 1200
BATCH_MAX_CHARS: int = 3500


class EmptyStudyMaterialError(ValueError):
    """Raised when no study PDFs or extractable text are available for the topic."""


class ProgressiveExamGenerator:
    """Orchestrate fast Question-1 (1200 chars) while generating 2..N (3500 chars) in parallel."""

    def __init__(
        self,
        client: NIMExamClient,
        contenido_estudio: str | None = None,
        tema: str = "Matrices y Determinantes",
        ronda: int = 1,
        preguntas_previas: list[str] | None = None,
        total_questions: int = 5,
        max_retries: int = 1,
        enable_blind_audit: bool = True,
        base_dir: str | Path = DEFAULT_APUNTES_DIR,
        db: TutorDatabase | None = None,
        db_path: str | Path | None = None,
        pdf_loader: Callable[..., str] | None = None,
        first_max_chars: int = FIRST_QUESTION_MAX_CHARS,
        batch_max_chars: int = BATCH_MAX_CHARS,
        background_client_factory: Callable[[], NIMExamClient] | None = None,
    ) -> None:
        if total_questions < 1:
            raise ValueError("total_questions must be at least 1.")

        self._client = client
        self.contenido_estudio = contenido_estudio
        self.tema = tema
        self.ronda = ronda
        self.preguntas_previas = list(preguntas_previas or [])
        self.total_questions = total_questions
        self.remaining_count = total_questions - 1
        self.max_retries = max_retries
        self.enable_blind_audit = enable_blind_audit
        self.base_dir = base_dir
        self._fg_db = db
        if db_path is not None:
            self.db_path: str | Path | None = db_path
        elif db is not None and db.db_path != ":memory:":
            self.db_path = db.db_path
        else:
            self.db_path = None
        self._pdf_loader = pdf_loader
        self.first_max_chars = first_max_chars
        self.batch_max_chars = batch_max_chars
        self._background_client_factory = background_client_factory

        self._executor: ThreadPoolExecutor | None = None
        self._future: Future[tuple[list[Question], bool]] | None = None
        self._first_question: Question | None = None
        self._es_mate: bool = False

    def __enter__(self) -> ProgressiveExamGenerator:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Shut down the background worker pool cleanly."""
        if self._executor is not None:
            self._executor.shutdown(wait=True)
            self._executor = None

    def _create_background_client(self) -> NIMExamClient:
        """Return a thread-safe NIMExamClient for the background worker thread."""
        if self._background_client_factory is not None:
            return self._background_client_factory()

        raw_sdk_client = getattr(self._client, "client", None)
        if type(raw_sdk_client) is OpenAI:
            return NIMExamClient(
                api_key=raw_sdk_client.api_key,
                base_url=str(raw_sdk_client.base_url),
                model=self._client.model,
                timeout=raw_sdk_client.timeout,
                openai_max_retries=raw_sdk_client.max_retries,
            )
        return self._client

    def _load_context(self, max_chars: int, is_background: bool) -> str:
        """Load adaptive context via cargar_apuntes (thread-safe across foreground/worker)."""
        if self.contenido_estudio is not None:
            return self.contenido_estudio[:max_chars]

        loader_fn = self._pdf_loader if self._pdf_loader is not None else cargar_apuntes
        kwargs: dict[str, Any] = {
            "tema": self.tema,
            "base_dir": self.base_dir,
            "max_chars": max_chars,
        }
        if not is_background and self._fg_db is not None:
            kwargs["db"] = self._fg_db
        elif self.db_path is not None:
            kwargs["db_path"] = self.db_path

        if loader_fn is load_pdfs:
            kwargs["verbose"] = not is_background

        return loader_fn(**kwargs)

    def fetch_first(self) -> tuple[Question, bool]:
        """Load top-1 context (1200 chars) and generate Question 1 synchronously."""
        context_q1 = self._load_context(max_chars=self.first_max_chars, is_background=False)
        if not context_q1.strip():
            raise EmptyStudyMaterialError("No se encontró contenido de estudio en los PDFs.")

        questions, es_mate = self._client.generate_test(
            contenido_estudio=context_q1,
            tema=self.tema,
            ronda=self.ronda,
            preguntas_previas=list(self.preguntas_previas),
            max_retries=self.max_retries,
            enable_blind_audit=self.enable_blind_audit,
            num_preguntas=1,
        )
        if not questions:
            raise ValueError("LLM returned no questions for the initial progressive fetch.")

        self._first_question = questions[0]
        self._es_mate = es_mate
        return self._first_question, self._es_mate

    def start_background_batch(
        self,
        first_question: Question | None = None,
    ) -> Future[tuple[list[Question], bool]] | None:
        """Load top-3 context (3500 chars) and generate questions 2..N in parallel."""
        if self.remaining_count <= 0:
            return None

        anchor = first_question or self._first_question
        combined_previas = list(self.preguntas_previas)
        if anchor is not None and anchor.pregunta not in combined_previas:
            combined_previas.append(anchor.pregunta)

        self.close()
        self._executor = ThreadPoolExecutor(max_workers=1)

        def _worker() -> tuple[list[Question], bool]:
            bg_client = self._create_background_client()
            context_batch = self._load_context(
                max_chars=self.batch_max_chars,
                is_background=True,
            )
            return bg_client.generate_test(
                contenido_estudio=context_batch,
                tema=self.tema,
                ronda=self.ronda,
                preguntas_previas=combined_previas,
                max_retries=self.max_retries,
                enable_blind_audit=self.enable_blind_audit,
                num_preguntas=self.remaining_count,
                verbose=False,
            )

        self._future = self._executor.submit(_worker)
        return self._future

    def is_background_ready(self) -> bool:
        """Return True if the background batch has already finished."""
        return self._future is not None and self._future.done()

    def get_remaining(self) -> list[Question]:
        """Wait (if needed) for the background batch and return deduplicated questions 2..N."""
        if self.remaining_count <= 0:
            return []
        if self._future is None:
            raise RuntimeError(
                "Background batch has not been started. Call start_background_batch() first."
            )

        try:
            remaining_questions, _ = self._future.result()
        finally:
            self.close()

        first_text = (
            self._first_question.pregunta.strip().lower()
            if self._first_question is not None
            else None
        )
        deduplicated: list[Question] = []
        seen_texts: set[str] = {first_text} if first_text else set()
        for q in remaining_questions:
            norm = q.pregunta.strip().lower()
            if norm in seen_texts:
                continue
            seen_texts.add(norm)
            deduplicated.append(q)

        return deduplicated[: self.remaining_count]
