import os
import re
import json
from datetime import datetime
from pypdf import PdfReader
from openai import OpenAI

# Carga segura de API Key (prioriza variable de entorno para GitHub)
API_KEY = os.getenv(
    "NVIDIA_API_KEY",
    "PUT YOUR API HERE"
)

client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=API_KEY,
    timeout=90.0
)

MODELO_NVIDIA = "nvidia/nemotron-3.5-super-vl-120b-a12b"


def leer_pdfs(carpeta="apuntes"):
    texto_total = ""
    if not os.path.exists(carpeta):
        os.makedirs(carpeta)
        print(f"Crea la carpeta '{carpeta}' y mete tus PDF dentro.")
        return ""
    
    archivos = [f for f in os.listdir(carpeta) if f.endswith(".pdf")]
    if not archivos:
        print(f"No hay archivos PDF en la carpeta '{carpeta}'.")
        return ""

    for archivo in archivos:
        ruta = os.path.join(carpeta, archivo)
        lector = PdfReader(ruta)
        print(f"Leyendo: {archivo} ({len(lector.pages)} páginas)...")
        for pagina in lector.pages[:15]:
            texto_total += (pagina.extract_text() or "") + "\n"
    return texto_total


def limpiar_json(texto_respuesta):
    texto_limpio = re.sub(r"<think>.*?</think>", "", texto_respuesta, flags=re.DOTALL).strip()
    inicio = texto_limpio.find("[")
    fin = texto_limpio.rfind("]")
    if inicio != -1 and fin != -1:
        texto_limpio = texto_limpio[inicio:fin+1]
    return json.loads(texto_limpio)


def generar_test(contenido_estudio, tema="Matrices y Determinantes", ronda=1, preguntas_previas=None):
    if preguntas_previas is None:
        preguntas_previas = []

    es_mate = any(palabra in tema.lower() for palabra in [
        "mat", "matriz", "matrices", "determinante", "rango",
        "álgebra", "algebra", "derivada", "integral", "sistema"
    ])
    num_opciones = "3 opciones (A, B, C)" if es_mate else "4 opciones (A, B, C, D)"
    ejemplo_opciones = '["A) ...", "B) ...", "C) ..."]' if es_mate else '["A) ...", "B) ...", "C) ...", "D) ..."]'

    bloque_evitar = ""
    if preguntas_previas:
        ultimas = "\n".join(f"- {p}" for p in preguntas_previas[-15:])
        bloque_evitar = f"""
    PROHIBIDO REPETIR ESTAS PREGUNTAS YA REALIZADAS EN RONDAS ANTERIORES (cambia números, matrices, signos y planteamiento):
    {ultimas}
    """

    prompt = f"""
    Eres un profesor titular examinador de la Prueba de Acceso +25 de la UNED (España).
    Esta es la ronda de práctica #{ronda}.
    Basándote estrictamente en el nivel, temario y estilo oficial de los exámenes de la UNED reflejados en los apuntes,
    genera exactamente 5 preguntas tipo test sobre '{tema}' con {num_opciones}, donde solo una sea correcta.

    REGLAS DE VARIACIÓN Y CALIDAD UNED:
    1. NO copies literalmente los números ni las matrices de los ejemplos de los apuntes ni de rondas anteriores.
    2. Crea VARIACIONES EQUIVALENTES (isomórficas): cambia valores numéricos, signos, dimensiones de matrices (2x2 y 3x3), posiciones de incógnitas (ej. hallar 'k' o 'x') y mezcla preguntas conceptuales con ejercicios prácticos cortos.
    3. Si es Matemáticas, todos los cálculos deben poder resolverse a mano en 2-3 minutos SIN calculadora (números enteros sencillos o fracciones simples).
    4. Incluye distractores (opciones falsas) basados en errores típicos de alumnos (fallos de signo, confundir fila con columna, sumar en vez de multiplicar).
    5. Usa texto plano legible (evita barras invertidas de LaTeX para no romper el JSON) y explicaciones concisas (máximo 2 frases).
    {bloque_evitar}

    Devuelve EXCLUSIVAMENTE un array JSON válido con esta estructura:
    [
      {{
        "pregunta": "Texto de la pregunta",
        "opciones": {ejemplo_opciones},
        "correcta": "A",
        "explicacion": "Explicación breve y clara."
      }}
    ]
    
    APUNTES DE REFERENCIA:
    {contenido_estudio[:14000]}
    """
    
    print(f"\nConectando con {MODELO_NVIDIA} (Ronda #{ronda} de '{tema}')...")
    respuesta = client.chat.completions.create(
        model=MODELO_NVIDIA,
        messages=[
            {"role": "system", "content": "Eres un examinador oficial de la UNED. Responde únicamente con JSON válido sin bloques de código ni LaTeX."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.55,
        max_tokens=8192
    )
    contenido = respuesta.choices[0].message.content
    return limpiar_json(contenido), es_mate


def ejecutar_examen():
    print("=== TUTOR DE ACCESO UNED +25 (v1.8 - Variaciones Isomórficas & Anti-Repetición) ===\n")
    texto = leer_pdfs()
    if not texto:
        return

    tema = input("\n¿Qué tema quieres practicar hoy? (Ej: Matrices, Lengua, Física): ").strip()
    ronda = 1
    total_aciertos = 0
    total_preguntas = 0
    total_fallos_sesion = 0
    preguntas_hechas = []
    ruta_historial = os.path.join(os.path.dirname(os.path.abspath(__file__)), "historial_fallos.txt")

    while True:
        print(f"\nGenerando examen #{ronda} de '{tema}'... Espera unos segundos...\n")
        
        try:
            preguntas, es_mate = generar_test(texto, tema, ronda, preguntas_hechas)
        except Exception as e:
            print(f"⚠️ Error al generar o leer el examen: {e}")
            break

        aciertos_ronda = 0
        fallos_registrados = []
        letras_validas = "(A, B o C)" if es_mate else "(A, B, C o D)"

        for i, item in enumerate(preguntas, 1):
            preguntas_hechas.append(item["pregunta"])
            print(f"Pregunta {i}: {item['pregunta']}")
            for opcion in item["opciones"]:
                print(f"   {opcion}")
            
            resp = input(f"Tu respuesta {letras_validas}: ").strip().upper()
            if resp == item["correcta"]:
                print("✅ ¡Correcto!\n")
                aciertos_ronda += 1
            else:
                print(f"❌ Incorrecto. La correcta era {item['correcta']}.")
                print(f"💡 Explicación: {item['explicacion']}\n")
                fallos_registrados.append(
                    f"- [{tema} - Ronda {ronda}] {item['pregunta']} | Tu resp: {resp} | Correcta: {item['correcta']} -> {item['explicacion']}"
                )

        fallos_ronda = len(preguntas) - aciertos_ronda
        if es_mate:
            puntos_brutos = max(0, (aciertos_ronda * 1.25) - (fallos_ronda * 0.30))
            nota_sobre_10 = (puntos_brutos / 6.25) * 10
        else:
            nota_sobre_10 = max(0, (aciertos_ronda - (fallos_ronda / 3)) * 2)

        total_aciertos += aciertos_ronda
        total_preguntas += len(preguntas)
        total_fallos_sesion += fallos_ronda

        print(f"=== RESULTADO RONDA #{ronda}: {aciertos_ronda}/{len(preguntas)} aciertos | Nota estimada UNED: {nota_sobre_10:.2f}/10 ===")

        if fallos_registrados:
            with open(ruta_historial, "a", encoding="utf-8") as f:
                f.write(f"\n--- Sesión {datetime.now().strftime('%d/%m/%Y %H:%M')} | Tema: {tema} ---\n")
                f.write("\n".join(fallos_registrados) + "\n")

        continuar = input(f"\n🔥 ¿Te animas con otro examen de '{tema}'? (s = sí / c = cambiar tema / n = salir): ").strip().lower()
        if continuar in ["s", "si", "sí", ""]:
            ronda += 1
        elif continuar == "c":
            tema = input("Escribe el nuevo tema a practicar: ").strip()
            ronda = 1
        else:
            print("\n" + "=" * 60)
            print(f"🏁 SESIÓN FINALIZADA | Aciertos globales: {total_aciertos}/{total_preguntas}")
            if total_fallos_sesion > 0:
                print(f"💾 Se han guardado {total_fallos_sesion} fallo(s) con su solución en 'historial_fallos.txt'")
                print("📅 ¡Listos para repasarlos el viernes en tu bloque de Cuaderno de Errores!")
            else:
                print("🏆 ¡Pleno absoluto! 0 fallos en toda la sesión. Nada pendiente para el viernes.")
            print("=" * 60)
            break


if __name__ == "__main__":
    ejecutar_examen()
