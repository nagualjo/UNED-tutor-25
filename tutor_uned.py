import os
import re
import json
from datetime import datetime
from pypdf import PdfReader
from openai import OpenAI

# 1. Cliente conectado a NVIDIA NIM (con timeout amplio para conexiones lentas)
client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key="YOUR API HERE",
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

def generar_test(contenido_estudio, tema="Matrices y Determinantes"):
    prompt = f"""
    Eres un profesor examinador de la Prueba de Acceso +25 de la UNED (España).
    Basándote en los siguientes apuntes, genera exactamente 5 preguntas tipo test
    sobre '{tema}' con 4 opciones (A, B, C, D), donde solo una sea correcta.
    Usa texto plano legible (evita barras invertidas de LaTeX para no romper el JSON) y sé conciso en las explicaciones (máximo 2 frases).
    
    Devuelve EXCLUSIVAMENTE un array JSON válido con esta estructura:
    [
      {{
        "pregunta": "Texto de la pregunta",
        "opciones": ["A) ...", "B) ...", "C) ...", "D) ..."],
        "correcta": "A",
        "explicacion": "Explicación breve y clara."
      }}
    ]
    
    APUNTES:
    {contenido_estudio[:12000]}
    """
    
    print(f"Conectando directamente con {MODELO_NVIDIA}...")
    respuesta = client.chat.completions.create(
        model=MODELO_NVIDIA,
        messages=[
            {"role": "system", "content": "Responde únicamente con JSON válido sin bloques de código ni LaTeX."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.2,
        max_tokens=8192
    )
    contenido = respuesta.choices[0].message.content
    return limpiar_json(contenido)

def ejecutar_examen():
    print("=== TUTOR DE ACCESO UNED +25 (v1.5 - NVIDIA Nemotron 3.5) ===\n")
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
