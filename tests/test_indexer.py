"""Unit tests for SHA-256 persistent PDF indexing and FTS5/BM25 retrieval."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.database import TutorDatabase
from src.pdf_loader import load_pdfs, sync_pdf_index


def _create_text_pdf(path: Path, pages: list[str]) -> None:
    """Generate a valid multi-page PDF with extractable text using pure PDF 1.4."""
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


class TestPersistentSha256Indexer:
    """Verify hash-based caching, automatic re-indexing, and stale cleanup."""

    def test_caches_pdf_by_sha256_and_skips_reprocessing_on_second_call(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        apuntes = tmp_path / "apuntes"
        _create_text_pdf(
            apuntes / "matematicas" / "algebra.pdf",
            ["Matrices cuadradas y determinantes", "Regla de Cramer para sistemas"],
        )

        with TutorDatabase(":memory:") as db:
            total, reindexed = sync_pdf_index(apuntes, db)
            assert total == 1
            assert reindexed == 1
            out_first = capsys.readouterr().out
            assert "Leyendo e indexando todos tus libros nuevos/modificados" in out_first

            def _fail_if_opened(*args: object, **kwargs: object) -> object:
                raise AssertionError("PdfReader should not be called when SHA-256 matches!")

            monkeypatch.setattr("src.pdf_loader.PdfReader", _fail_if_opened)
            total_2, reindexed_2 = sync_pdf_index(apuntes, db)
            assert total_2 == 1
            assert reindexed_2 == 0
            out_second = capsys.readouterr().out
            assert "0 PDFs nuevos" in out_second

    def test_reindexes_automatically_when_pdf_is_modified(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        pdf_path = apuntes / "matematicas" / "calculo.pdf"
        _create_text_pdf(pdf_path, ["Tema antiguo de sucesiones numericas"])

        with TutorDatabase(":memory:") as db:
            _, reindexed_1 = sync_pdf_index(apuntes, db)
            assert reindexed_1 == 1
            assert "sucesiones" in load_pdfs("sucesiones", base_dir=apuntes, db=db)

            _create_text_pdf(pdf_path, ["Nuevo capitulo de derivadas parciales"])
            _, reindexed_2 = sync_pdf_index(apuntes, db)
            assert reindexed_2 == 1

            old_hits = db.search_chunks("sucesiones", subject="matematicas")
            assert all("sucesiones" not in item["content"].lower() for item in old_hits)
            new_hits = db.search_chunks("derivadas", subject="matematicas")
            assert any("derivadas parciales" in item["content"].lower() for item in new_hits)

    def test_removes_deleted_pdf_from_index(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        pdf_a = apuntes / "fisica" / "optica.pdf"
        pdf_b = apuntes / "fisica" / "mecanica.pdf"
        _create_text_pdf(pdf_a, ["Lentes convergentes y refraccion"])
        _create_text_pdf(pdf_b, ["Leyes de Newton y dinamica"])

        with TutorDatabase(":memory:") as db:
            sync_pdf_index(apuntes, db)
            assert len(db.get_indexed_files()) == 2

            pdf_a.unlink()
            sync_pdf_index(apuntes, db)
            assert len(db.get_indexed_files()) == 1
            hits = db.search_chunks("refraccion", subject="fisica")
            assert all("optica.pdf" not in item["file_path"] for item in hits)


class TestFts5Bm25Retrieval:
    """Verify full-book retrieval beyond page 15, multi-book diversity, and subject fallback."""

    def test_retrieves_exact_chunk_from_last_page_of_last_pdf(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        mate_dir = apuntes / "matematicas"

        _create_text_pdf(
            mate_dir / "libro1_matrices.pdf",
            [f"Pagina {i} sobre matrices y determinantes" for i in range(1, 18)],
        )
        pages_libro2 = [f"Pagina {i} de geometria analitica y vectores" for i in range(1, 20)]
        pages_libro2.append("Teorema fundamental del calculo e integrales definidas por partes")
        _create_text_pdf(mate_dir / "libro2_calculo.pdf", pages_libro2)

        with TutorDatabase(":memory:") as db:
            context = load_pdfs(tema="Integrales", base_dir=apuntes, db=db, max_chars=8000)

        assert "Teorema fundamental del calculo e integrales definidas" in context
        assert "libro2_calculo.pdf | Pág. 20" in context
        assert len(context) <= 8000

    def test_ensures_coverage_across_multiple_relevant_books(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        mate_dir = apuntes / "matematicas"

        _create_text_pdf(
            mate_dir / "manual_a.pdf",
            [
                "Integrales inmediatas tabla basica de integrales",
                "Integrales racionales e integrales trigonometricas",
            ],
        )
        _create_text_pdf(
            mate_dir / "manual_b.pdf",
            ["Aplicacion de integrales definidas al calculo de areas"],
        )

        with TutorDatabase(":memory:") as db:
            context = load_pdfs(tema="Integrales", base_dir=apuntes, db=db, max_chars=8000)

        assert "manual_a.pdf" in context
        assert "manual_b.pdf" in context

    def test_subject_partitioning_with_global_fallback(self, tmp_path: Path) -> None:
        apuntes = tmp_path / "apuntes"
        _create_text_pdf(apuntes / "matematicas" / "mate.pdf", ["Calculo matricial y rango"])
        _create_text_pdf(apuntes / "general_fisica.pdf", ["Cinematica rectilinea uniforme"])

        with TutorDatabase(":memory:") as db:
            mate_context = load_pdfs(tema="Matrices", base_dir=apuntes, db=db)
            assert "mate.pdf" in mate_context
            assert "general_fisica.pdf" not in mate_context

            fisica_context = load_pdfs(tema="Cinemática", base_dir=apuntes, db=db)
            assert "general_fisica.pdf" in fisica_context
