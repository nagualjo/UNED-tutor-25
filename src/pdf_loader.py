"""Persistent SHA-256 PDF indexer and FTS5/BM25 context retriever."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from pypdf import PdfReader

from src.config import (
    DEFAULT_APUNTES_DIR,
    MAX_STUDY_CHARS,
    SUBJECT_KEYWORDS,
    resolve_subject_folder,
)
from src.database import DEFAULT_DB_PATH, TutorDatabase

logging.getLogger("pypdf").setLevel(logging.ERROR)


def _list_pdfs_in_dir(directory: Path) -> list[Path]:
    """Return sorted PDF file paths directly inside a directory."""
    if not directory.is_dir():
        return []
    return sorted(
        path for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() == ".pdf"
    )


def select_pdf_files(
    tema: str | None = None,
    base_dir: str | Path = DEFAULT_APUNTES_DIR,
) -> tuple[list[Path], str | None]:
    """Select PDFs from apuntes/<asignatura>/ when available, falling back to apuntes/ root."""
    root_path = Path(base_dir)
    if not root_path.exists():
        root_path.mkdir(parents=True, exist_ok=True)
        return [], None

    subject = resolve_subject_folder(tema or "")
    if subject:
        subject_dir = root_path / subject
        subject_pdfs = _list_pdfs_in_dir(subject_dir)
        if subject_pdfs:
            return subject_pdfs, subject

    return _list_pdfs_in_dir(root_path), None


def discover_all_pdfs(base_dir: Path) -> list[tuple[Path, str]]:
    """Discover all PDFs in root `apuntes/` and subject subfolders, tagged with subject."""
    if not base_dir.is_dir():
        return []

    discovered: list[tuple[Path, str]] = []
    for pdf_path in _list_pdfs_in_dir(base_dir):
        discovered.append((pdf_path, "general"))

    for subdir in sorted(p for p in base_dir.iterdir() if p.is_dir()):
        folder_name = subdir.name.lower()
        subject = folder_name if folder_name in SUBJECT_KEYWORDS else "general"
        for pdf_path in sorted(
            p for p in subdir.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"
        ):
            discovered.append((pdf_path, subject))

    return discovered


def compute_file_sha256(file_path: Path) -> str:
    """Compute the SHA-256 hex digest of a file without loading it entirely into RAM."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def sync_pdf_index(
    base_dir: Path,
    db: TutorDatabase,
    verbose: bool = True,
) -> tuple[int, int]:
    """Synchronize all PDFs under `base_dir` with SQLite using SHA-256 change detection.

    Returns `(total_pdfs_found, reindexed_count)`.
    """
    discovered = discover_all_pdfs(base_dir)
    active_paths = {str(pdf_path.resolve()) for pdf_path, _ in discovered}
    db.sync_removed_files(active_paths)

    if not discovered:
        return 0, 0

    pending: list[tuple[Path, str, str]] = []
    for pdf_path, subject in discovered:
        resolved = pdf_path.resolve()
        file_hash = compute_file_sha256(resolved)
        if not db.is_file_up_to_date(resolved, file_hash):
            pending.append((resolved, subject, file_hash))

    if not pending:
        if verbose:
            print(
                "⚡ Índice SQLite actualizado (0 PDFs nuevos). Recuperando contexto al instante...",
                flush=True,
            )
        return len(discovered), 0

    if verbose:
        print(
            "📚 Leyendo e indexando todos tus libros nuevos/modificados en SQLite; "
            "puede tardar un poco la primera vez...",
            flush=True,
        )
    total_pending = len(pending)
    for idx, (resolved_path, subject, file_hash) in enumerate(pending, 1):
        if verbose:
            print(f"[{idx}/{total_pending}] Indexando {resolved_path.name}...", flush=True)
        reader = PdfReader(str(resolved_path))
        chunks = [
            (page_num, page.extract_text() or "")
            for page_num, page in enumerate(reader.pages, 1)
        ]
        db.upsert_indexed_file(
            file_path=resolved_path,
            subject=subject,
            file_hash=file_hash,
            page_count=len(reader.pages),
            chunks=chunks,
        )

    return len(discovered), total_pending


def _resolve_db_path(root_path: Path, db_path: str | Path | None) -> str | Path:
    """Choose default DB path cleanly without polluting workspace when testing in tmp_path."""
    if db_path is not None:
        return db_path
    if root_path.is_absolute():
        return root_path.parent / "data" / "uned_tutor.db"
    return DEFAULT_DB_PATH


def _default_top_k_for_budget(max_chars: int) -> int:
    """Select adaptive chunk count: top-1 for <=1200 chars, top-3 for <=3500 chars."""
    if max_chars <= 1200:
        return 1
    if max_chars <= 3500:
        return 3
    return 25


def load_pdfs(
    tema: str | None = None,
    base_dir: str | Path = DEFAULT_APUNTES_DIR,
    db: TutorDatabase | None = None,
    db_path: str | Path | None = None,
    max_chars: int = 3500,
    top_k: int | None = None,
    verbose: bool = True,
) -> str:
    """Ensure PDFs are SHA-256 indexed in SQLite and return top-K BM25 chunks for `tema`."""
    root_path = Path(base_dir)
    if not root_path.exists():
        root_path.mkdir(parents=True, exist_ok=True)
        if verbose:
            print(f"Crea la carpeta '{base_dir}' y mete tus PDF dentro.", flush=True)
        return ""

    discovered = discover_all_pdfs(root_path)
    if not discovered:
        if verbose:
            print(f"No hay archivos PDF en la carpeta '{base_dir}'.", flush=True)
        return ""

    effective_top_k = top_k if top_k is not None else _default_top_k_for_budget(max_chars)
    owns_db = db is None
    active_db = db if db is not None else TutorDatabase(db_path=_resolve_db_path(root_path, db_path))
    try:
        sync_pdf_index(root_path, active_db, verbose=verbose)
        subject = resolve_subject_folder(tema or "")
        chunks = active_db.search_chunks(
            topic=tema or "",
            subject=subject,
            max_chars=max_chars,
            top_k=effective_top_k,
        )
    finally:
        if owns_db:
            active_db.close()

    if not chunks:
        return ""

    parts: list[str] = []
    used = 0
    for chunk in chunks:
        header = f"[{Path(chunk['file_path']).name} | Pág. {chunk['page_num']}]\n"
        separator = "\n\n" if parts else ""
        available = max_chars - used - len(separator) - len(header)
        if available <= 0:
            break
        body = chunk["content"][:available]
        block = f"{separator}{header}{body}"
        parts.append(block)
        used += len(block)

    return "".join(parts)


cargar_apuntes = load_pdfs
