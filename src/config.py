"""Application configuration, environment loading, and subject-namespace mapping."""

from __future__ import annotations

import os
from dotenv import load_dotenv

NVIDIA_MODEL: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
AVAILABLE_MODELS: dict[str, tuple[str, str]] = {
    "1": ("Nemotron 3.5 Super VL 120B-A12B (actual / máxima capacidad)", NVIDIA_MODEL),
    "2": (
        "Nemotron 3.5 Lightning 30B-A3B (equilibrado / más rápido)",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
    ),
    "3": (
        "Nemotron 3.5 Bolt E4B (ultraligero / respuesta rápida)",
        "nvidia/nemotron-3.5-bolt-e4b",
    ),
}
NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
REQUEST_TIMEOUT: float = 180.0
OPENAI_MAX_RETRIES: int = 0
DEFAULT_TEMPERATURE: float = 0.55
MAX_TOKENS: int = 8192

DEFAULT_APUNTES_DIR: str = "apuntes"
MAX_PAGES_PER_PDF: int = 15
MAX_STUDY_CHARS: int = 8000
MAX_PREVIOUS_QUESTIONS: int = 15

MATH_KEYWORDS: tuple[str, ...] = (
    "mat",
    "matriz",
    "matrices",
    "determinante",
    "rango",
    "álgebra",
    "algebra",
    "derivada",
    "integral",
    "sistema",
)

SUBJECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "matematicas": (
        *MATH_KEYWORDS,
        "matemática",
        "matematica",
        "matemáticas",
        "matematicas",
        "cálculo",
        "calculo",
        "geometría",
        "geometria",
        "probabilidad",
        "estadística",
        "estadistica",
        "límite",
        "limite",
        "ecuación",
        "ecuacion",
        "vector",
        "vectores",
        "función",
        "funciones",
    ),
    "fisica": (
        "fisica",
        "física",
        "cinemática",
        "cinematica",
        "dinámica",
        "dinamica",
        "mecánica",
        "mecanica",
        "óptica",
        "optica",
        "termodinámica",
        "termodinamica",
        "electromagnetismo",
        "campo",
        "energía",
        "energia",
        "onda",
        "ondas",
        "gravitación",
        "gravitacion",
        "newton",
        "fuerza",
        "trabajo",
        "movimiento",
    ),
    "lengua": (
        "lengua",
        "sintaxis",
        "morfología",
        "morfologia",
        "semántica",
        "semantica",
        "ortografía",
        "ortografia",
        "gramática",
        "gramatica",
        "comentario",
        "texto",
        "castellano",
        "español",
        "espanol",
        "literatura",
        "oración",
        "oracion",
        "verbo",
        "léxico",
        "lexico",
    ),
    "ingles": (
        "ingles",
        "inglés",
        "english",
        "grammar",
        "reading",
        "vocabulary",
        "phrasal",
        "tense",
        "tenses",
        "passive",
        "conditionals",
        "writing",
    ),
}


def get_nvidia_api_key() -> str:
    """Load and validate the NVIDIA_API_KEY from environment or .env file."""
    load_dotenv()
    api_key = os.getenv("NVIDIA_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "Missing NVIDIA_API_KEY environment variable. "
            "Define it in your .env file or shell environment (see .env.example)."
        )
    return api_key


def is_math_topic(tema: str) -> bool:
    """Return True if the requested topic belongs to UNED Advanced Mathematics."""
    tema_lower = tema.lower()
    return any(keyword in tema_lower for keyword in MATH_KEYWORDS)


def resolve_model_choice(choice: str) -> tuple[str, str]:
    """Resolve a menu key ('1'-'3', or empty for default '1') to (label, model_id)."""
    key = choice.strip() or "1"
    if key not in AVAILABLE_MODELS:
        valid = ", ".join(AVAILABLE_MODELS.keys())
        raise ValueError(f"Opción de modelo inválida '{choice}'. Opciones válidas: {valid}.")
    return AVAILABLE_MODELS[key]


def resolve_subject_folder(tema: str) -> str | None:
    """Map a free-text topic to a subject folder name ('matematicas', 'fisica', 'lengua', 'ingles')."""
    if not tema or not tema.strip():
        return None
    tema_lower = tema.lower()
    for subject, keywords in SUBJECT_KEYWORDS.items():
        if any(keyword in tema_lower for keyword in keywords):
            return subject
    return None
