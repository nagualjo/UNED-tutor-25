"""CLI entry point orchestrating UNED +25 exam sessions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from src.llm_client import NIMExamClient
from src.pdf_loader import load_pdfs
from src.scoring import evaluate_exam


def save_mistakes(
    ruta_historial: Path,
    tema: str,
    fallos_registrados: list[str],
) -> None:
    """Append round mistakes and explanations to historial_fallos.txt."""
    if not fallos_registrados:
        return
    with ruta_historial.open("a", encoding="utf-8") as file_handle:
        file_handle.write(
            f"\n--- Sesión {datetime.now().strftime('%d/%m/%Y %H:%M')} | Tema: {tema} ---\n"
        )
        file_handle.write("\n".join(fallos_registrados) + "\n")


def run_exam() -> None:
    """Run the interactive UNED +25 CLI training loop."""
    print(
        "=== TUTOR DE ACCESO UNED +25 "
        "(v2.0-alpha - Arquitectura Modular & Particionado Inteligente) ===\n"
    )

    client = NIMExamClient()

    tema = input(
        "\n¿Qué tema quieres practicar hoy? (Ej: Matrices, Lengua, Física): "
    ).strip()
    texto = load_pdfs(tema=tema)
    if not texto:
        return

    ronda = 1
    total_aciertos = 0
    total_preguntas = 0
    total_fallos_sesion = 0
    preguntas_hechas: list[str] = []
    ruta_historial = Path(__file__).resolve().parent / "historial_fallos.txt"

    while True:
        print(f"\nGenerando examen #{ronda} de '{tema}'... Espera unos segundos...\n")

        try:
            preguntas, es_mate = client.generate_test(
                contenido_estudio=texto,
                tema=tema,
                ronda=ronda,
                preguntas_previas=preguntas_hechas,
            )
        except Exception as exc:
            print(f"⚠️ Error al generar o leer el examen: {exc}")
            break

        aciertos_ronda = 0
        fallos_registrados: list[str] = []
        letras_validas = "(A, B o C)" if es_mate else "(A, B, C o D)"

        for idx, item in enumerate(preguntas, 1):
            preguntas_hechas.append(item.pregunta)
            print(f"Pregunta {idx}: {item.pregunta}")
            for opcion in item.opciones:
                print(f"   {opcion}")

            resp = input(f"Tu respuesta {letras_validas}: ").strip().upper()
            if resp == item.correcta:
                print("✅ ¡Correcto!\n")
                aciertos_ronda += 1
            else:
                print(f"❌ Incorrecto. La correcta era {item.correcta}.")
                print(f"💡 Explicación: {item.explicacion}\n")
                fallos_registrados.append(
                    f"- [{tema} - Ronda {ronda}] {item.pregunta} | "
                    f"Tu resp: {resp} | Correcta: {item.correcta} -> {item.explicacion}"
                )

        fallos_ronda = len(preguntas) - aciertos_ronda
        resultado = evaluate_exam(
            tema=tema,
            ronda=ronda,
            aciertos=aciertos_ronda,
            fallos=fallos_ronda,
            es_mate=es_mate,
            fallos_detalle=fallos_registrados,
            total_preguntas=len(preguntas),
        )

        total_aciertos += resultado.aciertos
        total_preguntas += resultado.total_preguntas
        total_fallos_sesion += resultado.fallos

        print(
            f"=== RESULTADO RONDA #{ronda}: "
            f"{resultado.aciertos}/{resultado.total_preguntas} aciertos | "
            f"Nota estimada UNED: {resultado.nota_sobre_10:.2f}/10 ==="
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
            texto = load_pdfs(tema=tema)
            if not texto:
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
                    "con su solución en 'historial_fallos.txt'"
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
