"""CLI entry point orchestrating progressive (1+4) UNED +25 exam sessions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from src.database import DEFAULT_DB_PATH, TutorDatabase
from src.llm_client import NIMExamClient
from src.progressive_loader import EmptyStudyMaterialError, ProgressiveExamGenerator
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


def _ask_and_grade_question(
    idx: int,
    item: Question,
    tema: str,
    ronda: int,
    letras_validas: str,
) -> tuple[str, bool, str | None]:
    """Render a question with its verification badge, collect input, and return grading info."""
    if item.verification_method == "sympy":
        badge = " [✓ SymPy Verificado]"
    elif item.verification_method == "llm_judge":
        badge = " [✓ Auditor Ciego]"
    else:
        badge = ""

    print(f"Pregunta {idx}{badge}: {item.pregunta}", flush=True)
    for opcion in item.opciones:
        print(f"   {opcion}")

    resp = input(f"Tu respuesta {letras_validas}: ").strip().upper()
    is_correct = resp == item.correcta

    if is_correct:
        print("✅ ¡Correcto!\n", flush=True)
        return resp, True, None

    print(f"❌ Incorrecto. La correcta era {item.correcta}.")
    print(f"💡 Explicación: {item.explicacion}\n", flush=True)
    mistake_line = (
        f"- [{tema} - Ronda {ronda}] {item.pregunta} | "
        f"Tu resp: {resp} | Correcta: {item.correcta} -> {item.explicacion}"
    )
    return resp, False, mistake_line


def run_exam() -> None:
    """Run the interactive UNED +25 CLI training loop with 1+4 progressive loading."""
    print(
        "=== TUTOR DE ACCESO UNED +25 "
        "(v2.0-beta - Carga Progresiva 1+4, SymPy & SQLite) ===\n",
        flush=True,
    )

    client = NIMExamClient()

    tema = input(
        "\n¿Qué tema quieres practicar hoy? (Ej: Matrices, Lengua, Física): "
    ).strip()

    ronda = 1
    total_aciertos = 0
    total_preguntas = 0
    total_fallos_sesion = 0
    preguntas_hechas: list[str] = []
    project_root = Path(__file__).resolve().parent
    ruta_historial = project_root / "historial_fallos.txt"
    db_path = project_root / DEFAULT_DB_PATH

    with TutorDatabase(db_path=db_path) as db:
        while True:
            print(
                f"\n⚡ Generando Pregunta 1 de la ronda #{ronda} de '{tema}' "
                "(contexto rápido 1200 chars; preguntas 2-5 se prepararán en paralelo)...\n",
                flush=True,
            )

            try:
                with ProgressiveExamGenerator(
                    client=client,
                    tema=tema,
                    ronda=ronda,
                    preguntas_previas=preguntas_hechas,
                    db=db,
                    db_path=db_path,
                ) as generator:
                    primera_pregunta, es_mate = generator.fetch_first()
                    generator.start_background_batch(primera_pregunta)

                    letras_validas = "(A, B o C)" if es_mate else "(A, B, C o D)"
                    aciertos_ronda = 0
                    fallos_registrados: list[str] = []
                    respuestas_ronda: list[tuple[Question, str, bool]] = []

                    # Present Question 1 immediately while 2-5 run in background
                    preguntas_hechas.append(primera_pregunta.pregunta)
                    resp1, ok1, mistake1 = _ask_and_grade_question(
                        idx=1,
                        item=primera_pregunta,
                        tema=tema,
                        ronda=ronda,
                        letras_validas=letras_validas,
                    )
                    respuestas_ronda.append((primera_pregunta, resp1, ok1))
                    if ok1:
                        aciertos_ronda += 1
                    elif mistake1:
                        fallos_registrados.append(mistake1)

                    if not generator.is_background_ready():
                        print(
                            "⏳ Finalizando preparación y auditoría de las preguntas 2-5...",
                            flush=True,
                        )
                    restantes = generator.get_remaining()

                    for idx, item in enumerate(restantes, 2):
                        preguntas_hechas.append(item.pregunta)
                        resp, ok, mistake = _ask_and_grade_question(
                            idx=idx,
                            item=item,
                            tema=tema,
                            ronda=ronda,
                            letras_validas=letras_validas,
                        )
                        respuestas_ronda.append((item, resp, ok))
                        if ok:
                            aciertos_ronda += 1
                        elif mistake:
                            fallos_registrados.append(mistake)
            except EmptyStudyMaterialError:
                break
            except Exception as exc:
                print(f"⚠️ Error al generar o leer el examen: {exc}", flush=True)
                break

            total_ronda = len(respuestas_ronda)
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
                tema = input("Escribe el nuevo tema a practicar: ").strip()
                ronda = 1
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
