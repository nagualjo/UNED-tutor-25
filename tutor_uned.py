import os
import re
import json
from datetime import datetime
from pypdf import PdfReader
from openai import OpenAI

# 1. Cliente conectado a los servidores de NVIDIA NIM
client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key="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"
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
    # Limpia etiquetas <think> o bloques ```json si el modelo los incluye
    texto_limpio = re.sub(r"<think>.*?</think>", "", texto_respuesta, flags=re.DOTALL).strip()
    if "```" in texto_limpio:
        texto_limpio = re.sub(r"```(?:json)?", "", texto_limpio).replace("```", "").strip()
    return json.loads(texto_limpio)

def generar_test(contenido_estudio, tema="Matrices y Determinantes"):
    prompt = f"""
    Eres un profesor examinador de la Prueba de Acceso +25 de la UNED (España).
    Basándote en los siguientes apuntes, genera exactamente 5 preguntas tipo test
    sobre '{tema}' con 4 opciones (A, B, C, D), donde solo una sea correcta.
    
    Devuelve EXCLUSIVAMENTE un array JSON válido (sin texto antes ni después) con esta estructura:
    [
      {{
        "pregunta": "Texto de la pregunta",
        "opciones": ["A) ...", "B) ...", "C) ...", "D) ..."],
        "correcta": "A",
        "explicacion": "Explicación paso a paso clara de por qué es correcta"
      }}
    ]
    
    APUNTES:
    {contenido_estudio[:15000]}
    """
    
    print(f"Conectando con NVIDIA NIM ({MODELO_NVIDIA})...")
    respuesta = client.chat.completions.create(
        model=MODELO_NVIDIA,
        messages=[
            {"role": "system", "content": "Responde únicamente con JSON puro válido."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.3,
        max_tokens=2500
    )
    return limpiar_json(respuesta.choices[0].message.content)

def ejecutar_examen():
    print("=== TUTOR DE ACCESO UNED +25 (v1.2 - NVIDIA Nemotron 3.5) ===\n")
    texto = leer_pdfs()
    if not texto:
        return

    tema = input("\n¿Qué tema quieres practicar hoy? (Ej: Matrices, Lengua, Física): ")
    print("\nGenerando examen estilo UNED... Espera unos segundos...\n")
    
    preguntas = generar_test(texto, tema)
    aciertos = 0
    fallos_registrados = []

    for i, item in enumerate(preguntas, 1):
        print(f"Pregunta {i}: {item['pregunta']}")
        for opcion in item["opciones"]:
            print(f"   {opcion}")
        
        resp = input("Tu respuesta (A, B, C o D): ").strip().upper()
        if resp == item["correcta"]:
            print("✅ ¡Correcto!\n")
            aciertos += 1
        else:
            print(f"❌ Incorrecto. La correcta era {item['correcta']}.")
            print(f"💡 Explicación: {item['explicacion']}\n")
            fallos_registrados.append(f"- [{tema}] {item['pregunta']} -> Explicación: {item['explicacion']}")

    nota_bruta = max(0, (aciertos - (5 - aciertos) / 3) * 2)
    print(f"=== RESULTADO FINAL: {aciertos}/5 aciertos | Nota estimada UNED: {nota_bruta:.2f}/10 ===")

    if fallos_registrados:
        with open("historial_fallos.txt", "a", encoding="utf-8") as f:
            f.write(f"\n--- Sesión {datetime.now().strftime('%d/%m/%Y %H:%M')} ---\n")
            f.write("\n".join(fallos_registrados) + "\n")
        print("📝 Tus fallos se han guardado en 'historial_fallos.txt' para repasar el viernes.")

if __name__ == "__main__":
    ejecutar_examen()
 
