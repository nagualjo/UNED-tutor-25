"""PDF ingestion with subject-namespace partitioning and root fallback."""

from __future__ import annotations

from pathlib import Path
from pypdf import PdfReader

from src.config import DEFAULT_APUNTES_DIR, MAX_PAGES_PER_PDF, resolve_subject_folder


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
    """Select PDFs from apuntes/<asignatura>/ when available, falling back to apuntes/ root.

    Returns a tuple of (pdf_paths, active_subject_folder_or_None).
    """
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


def load_pdfs(
    tema: str | None = None,
    base_dir: str | Path = DEFAULT_APUNTES_DIR,
    max_pages: int = MAX_PAGES_PER_PDF,
) -> str:
    """Extract text from partitioned or root study PDFs up to max_pages per file."""
    root_path = Path(base_dir)
    existed_before = root_path.exists()
    pdf_files, active_subject = select_pdf_files(tema=tema, base_dir=root_path)

    if not existed_before:
        print(f"Crea la carpeta '{base_dir}' y mete tus PDF dentro.")
        return ""

    if not pdf_files:
        print(f"No hay archivos PDF en la carpeta '{base_dir}'.")
        return ""

    if active_subject:
        print(f"📂 Particionado activo: cargando apuntes exclusivos de '{active_subject}'.")
    elif tema:
        expected_subject = resolve_subject_folder(tema)
        if expected_subject:
            print(
                f"📂 Subcarpeta '{base_dir}/{expected_subject}' vacía o inexistente; "
                f"usando fallback en raíz '{base_dir}/'."
            )

    texto_total: list[str] = []
    for pdf_path in pdf_files:
        reader = PdfReader(str(pdf_path))
        print(f"Leyendo: {pdf_path.name} ({len(reader.pages)} páginas)...")
        for page in reader.pages[:max_pages]:
            texto_total.append((page.extract_text() or "") + "\n")

    return "".join(texto_total)
