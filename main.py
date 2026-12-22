"""CLI entry point orchestrating synchronous UNED +25 exam sessions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from src.config import AVAILABLE_MODELS, resolve_model_choice
from src.database import DEFAULT_DB_PATH, TutorDatabase
from src.llm_client import NIMExamClient
from src.pdf_loader import load_pdfs
from src.schemas import Question
from src.scoring import evaluate_exam


def save_mistakes(
    ruta_historial: Path,
    tema: str,
    fallos_registrados: list[str],
) -> None:
    """Append round mistakes and explanations to historial_fallos.txt for compatibility."""
    if not fallos_registrados:
        return
    with ruta_historial.open("a", encoding="utf-8") as file_handle:
        file_handle.write(
            f"\n--- Sesión {datetime.now().strftime('%d/%m/%Y %H:%M')} | Tema: {tema} ---\n"
        )
        file_handle.write("\n".join(fallos_registrados) + "\n")


def _format_verification_badge(item: Question) -> str:
    """Return a concise CLI badge showing how a question was verified."""
    if item.verification_method == "sympy":
        return " [✓ SymPy Verificado]"
    if item.verification_method == "llm_judge":
        return " [✓ Auditor Ciego]"
    return ""


def _ask_and_grade_question(
    idx: int,
    item: Question,
    tema: str,
    ronda: int,
    letras_validas: str,
) -> tuple[str, bool, str | None]:
    """Render a question with its verification badge, collect input, and return grading info."""
    badge = _format_verification_badge(item)
    print(f"Pregunta {idx}{badge}: {item.pregunta}", flush=True)
    for opcion in item.opciones:
        print(f"   {opcion}")

    resp = input(f"Tu respuesta {letras_validas}: ").strip().upper()
    if resp == item.correcta:
        print("✅ ¡Correcto!\n", flush=True)
        return resp, True, None

    print(f"❌ Incorrecto. La correcta era {item.correcta}.")
    print(f"💡 Explicación: {item.explicacion}\n", flush=True)
    mistake_line = (
        f"- [{tema} - Ronda {ronda}] {item.pregunta} | "
        f"Tu resp: {resp} | Correcta: {item.correcta} -> {item.explicacion}"
    )
    return resp, False, mistake_line


def _prompt_model() -> tuple[str, str]:
    """Display the available NVIDIA NIM models and return (label, model_id)."""
    print("Modelos disponibles:", flush=True)
    for key, (label, model_id) in AVAILABLE_MODELS.items():
        default_tag = " [por defecto]" if key == "1" else ""
        print(f"  {key}) {label}{default_tag} -> {model_id}", flush=True)

    while True:
        raw_choice = input("Selecciona modelo [1-3, Enter = 1]: ")
        try:
            return resolve_model_choice(raw_choice)
        except ValueError as exc:
            print(f"⚠️ {exc}", flush=True)


def _prompt_topic(prompt_text: str) -> str:
    """Prompt the user for a non-empty study topic, defaulting cleanly if blank."""
    topic = input(prompt_text).strip()
    return topic if topic else "Matrices"


def _run_round(
    client: NIMExamClient,
    texto: str,
    tema: str,
    ronda: int,
    preguntas_hechas: list[str],
    num_preguntas: int = 5,
) -> tuple[list[tuple[Question, str, bool]], list[str], bool] | None:
    """Execute one synchronous exam round via generar_test and grade user answers."""
    print(
        f"\nGenerando examen #{ronda} de '{tema}' ({num_preguntas} pregunta(s))... "
        "Espera unos segundos...\n",
        flush=True,
    )

    try:
        preguntas, es_mate = client.generar_test(
            contenido_estudio=texto,
            tema=tema,
            ronda=ronda,
            preguntas_previas=preguntas_hechas,
            num_preguntas=num_preguntas,
        )
    except Exception as exc:
        print(f"⚠️ Error al generar o leer el examen: {exc}", flush=True)
        return None

    letras_validas = "(A, B o C)" if es_mate else "(A, B, C o D)"
    respuestas_ronda: list[tuple[Question, str, bool]] = []
    fallos_registrados: list[str] = []

    for idx, item in enumerate(preguntas, 1):
        preguntas_hechas.append(item.pregunta)
        resp, ok, mistake = _ask_and_grade_question(
            idx=idx,
            item=item,
            tema=tema,
            ronda=ronda,
            letras_validas=letras_validas,
        )
        respuestas_ronda.append((item, resp, ok))
        if mistake:
            fallos_registrados.append(mistake)

    return respuestas_ronda, fallos_registrados, es_mate


def run_exam(num_preguntas: int = 5) -> None:
    """Run the interactive UNED +25 CLI training loop synchronously."""
    print(
        "=== TUTOR DE ACCESO UNED +25 "
        "(v2.0-beta - Multi-Modelo, SymPy, Auditor Ciego & SQLite FTS5) ===\n",
        flush=True,
    )

    model_label, model_id = _prompt_model()
    print(f"\n🤖 Modelo activo: {model_label} ({model_id})\n", flush=True)

    try:
        client = NIMExamClient(model=model_id)
    except ValueError as exc:
        print(f"❌ Error de configuración: {exc}", flush=True)
        return

    tema = _prompt_topic(
        "\n¿Qué tema quieres practicar hoy? (Ej: Matrices, Lengua, Física): "
    )

    ronda = 1
    total_aciertos = 0
    total_preguntas = 0
    total_fallos_sesion = 0
    preguntas_hechas: list[str] = []
    project_root = Path(__file__).resolve().parent
    ruta_historial = project_root / "historial_fallos.txt"
    db_path = project_root / DEFAULT_DB_PATH

    with TutorDatabase(db_path=db_path) as db:
        texto = load_pdfs(tema=tema, db=db)
        if not texto.strip():
            return

        while True:
            round_output = _run_round(
                client=client,
                texto=texto,
                tema=tema,
                ronda=ronda,
                preguntas_hechas=preguntas_hechas,
                num_preguntas=num_preguntas,
            )
            if round_output is None:
                break

            respuestas_ronda, fallos_registrados, es_mate = round_output
            total_ronda = len(respuestas_ronda)
            aciertos_ronda = sum(1 for _, _, ok in respuestas_ronda if ok)
            fallos_ronda = total_ronda - aciertos_ronda

            resultado = evaluate_exam(
                tema=tema,
                ronda=ronda,
                aciertos=aciertos_ronda,
                fallos=fallos_ronda,
                es_mate=es_mate,
                fallos_detalle=fallos_registrados,
                total_preguntas=total_ronda,
            )

            session_id = db.save_session(resultado)
            for item, resp, is_correct in respuestas_ronda:
                db.log_question(
                    session_id=session_id,
                    topic=tema,
                    question=item,
                    user_answer=resp,
                    is_correct=is_correct,
                )

            total_aciertos += resultado.aciertos
            total_preguntas += resultado.total_preguntas
            total_fallos_sesion += resultado.fallos

            print(
                f"=== RESULTADO RONDA #{ronda}: "
                f"{resultado.aciertos}/{resultado.total_preguntas} aciertos | "
                f"Nota estimada UNED: {resultado.nota_sobre_10:.2f}/10 ===",
                flush=True,
            )

            save_mistakes(ruta_historial, tema, fallos_registrados)

            continuar = input(
                f"\n🔥 ¿Te animas con otro examen de '{tema}'? "
                "(s = sí / c = cambiar tema / n = salir): "
            ).strip().lower()
            if continuar in {"s", "si", "sí", ""}:
                ronda += 1
            elif continuar == "c":
                tema = _prompt_topic("Escribe el nuevo tema a practicar: ")
                ronda = 1
                texto = load_pdfs(tema=tema, db=db)
                if not texto.strip():
                    break
            else:
                print("\n" + "=" * 60)
                print(
                    f"🏁 SESIÓN FINALIZADA | Aciertos globales: "
                    f"{total_aciertos}/{total_preguntas}"
                )
                if total_fallos_sesion > 0:
                    print(
                        f"💾 Se han guardado {total_fallos_sesion} fallo(s) "
                        "en SQLite ('data/uned_tutor.db') y 'historial_fallos.txt'"
                    )
                    print(
                        "📅 ¡Listos para repasarlos el viernes en tu bloque "
                        "de Cuaderno de Errores!"
                    )
                else:
                    print(
                        "🏆 ¡Pleno absoluto! 0 fallos en toda la sesión. "
                        "Nada pendiente para el viernes."
                    )
                print("=" * 60)
                break


if __name__ == "__main__":
    run_exam()
