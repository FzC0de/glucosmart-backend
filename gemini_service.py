"""
Integración con Gemini (Google AI).

Genera recomendaciones personalizadas en español a partir de las features
del usuario y la predicción de riesgo. Si la API key no está configurada
o Gemini falla, devuelve una recomendación fallback hardcodeada.
"""
import os

from google import genai

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = "gemini-2.5-flash-lite"

_client: "genai.Client | None" = None
if API_KEY:
    _client = genai.Client(api_key=API_KEY)


def generate_suggestion(
    features: dict, risk_class: int, alertas: list[str]
) -> tuple[str, str]:
    """
    Genera una recomendación personalizada.

    Returns:
        (texto, fuente): donde fuente es 'gemini' o 'fallback'
    """
    if not API_KEY or _client is None:
        return _fallback(risk_class), "fallback"

    risk_label = {0: "bajo", 1: "moderado", 2: "alto"}.get(risk_class, "desconocido")

    prompt = f"""
Eres un asistente de salud para una app de monitoreo de glucosa y presión arterial.
Genera UNA recomendación BREVE (máximo 2 oraciones) en español, amable y orientativa.
NUNCA des diagnósticos médicos. Si el riesgo es moderado o alto, recomienda
consultar a un profesional de salud.

Datos del usuario:
- Nivel de riesgo predicho por el modelo: {risk_label}
- Glucosa promedio: {features.get('glucosa', 0):.0f} mg/dL
- Presión arterial promedio: {features.get('sistolica', 0):.0f}/{features.get('diastolica', 0):.0f} mmHg
- IMC: {features.get('imc', 0):.1f}
- Edad: {features.get('edad', 0)} años
- Antecedentes familiares de diabetes: {'sí' if features.get('antecedentes_familiares') else 'no'}
- Sedentarismo: {'sí' if features.get('sedentarismo') else 'no'}

Alertas detectadas: {', '.join(alertas) if alertas else 'ninguna'}

Recomendación:
""".strip()

    try:
        response = _client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
        )
        text = (response.text or "").strip()
        if not text:
            return _fallback(risk_class), "fallback"
        return text, "gemini"
    except Exception as e:
        print(f"[gemini_service] Error invocando Gemini: {e}")
        return _fallback(risk_class), "fallback"


def _fallback(risk_class: int) -> str:
    if risk_class == 2:
        return (
            "Te recomendamos consultar a un endocrinólogo esta semana y "
            "aumentar la frecuencia de tus mediciones."
        )
    if risk_class == 1:
        return (
            "Considera reducir azúcares procesados y aumentar tu actividad "
            "física semanal a 150 minutos."
        )
    return (
        "Mantén tu estilo de vida y dieta balanceada. "
        "Sigue registrando tus valores periódicamente."
    )
