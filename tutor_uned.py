import os
import json
from datetime import datetime
from pypdf import PdfReader
from google import genai
from google.genai import types

# 1. Pega aquí tu API Key gratuita de Google AI Studio (dentro de las comillas)
API_KEY = "YOUR-API-HERE"
client = genai.Client(api_key=API_KEY)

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
            texto_total += pagina.extract_text() + "\n"
    return texto_total

def generar_test(contenido_estudio, tema="Matrices y Determinantes"):
    prompt = f"""
    Eres un profesor examinador de la Prueba de Acceso +25 de la UNED (España).
    Basándote en los siguientes apuntes, genera exactamente 5 preguntas tipo test
    sobre '{tema}' con 4 opciones (A, B, C, D), donde solo una sea correcta.
    
    Devuelve la respuesta EXCLUSIVAMENTE en formato JSON válido con esta estructura:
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
    
    modelos = ["gemini-4-hydrogen", "gemini-3.8-flash"]
    for modelo in modelos:
        try:
            print(f"Conectando con {modelo}...")
            respuesta = client.models.generate_content(
                model=modelo,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.3
                )
            )
            return json.loads(respuesta.text)
        except Exception as e:
            print(f"⚠️ {modelo} ocupado temporalmente, probando respaldo...")
    raise RuntimeError("Todos los servidores están ocupados ahora mismo. Inténtalo en 1 minuto.")

def ejecutar_examen():
    print("=== TUTOR DE ACCESO UNED +25 (v1.1) ===\n")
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
 
 
