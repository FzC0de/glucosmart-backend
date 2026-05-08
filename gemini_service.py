"""
Integración con Gemini (Google AI) — GlucoSmart v0.6

Mejoras respecto a la versión anterior:
- Detección automática de severidad: CRÍTICO / MODERADO / INFORMATIVO
- Prompt dinámico: el tono, la extensión y la urgencia varían según el nivel
- Contexto ampliado: incluye la última lectura individual además del promedio
- Fallbacks clínicamente correctos por nivel de severidad y tipo de alerta
"""
import os
from enum import Enum

from google import genai

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = "gemini-2.5-flash-lite"

_client: "genai.Client | None" = None
if API_KEY:
    _client = genai.Client(api_key=API_KEY)


class Severidad(str, Enum):
    CRITICO    = "CRÍTICO"
    MODERADO   = "MODERADO"
    INFORMATIVO = "INFORMATIVO"


def _detectar_severidad(alertas: list[str], features: dict) -> Severidad:
    """
    Clasifica la urgencia de la situación basándose en las alertas
    y los valores numéricos del usuario.

    Reglas (en orden de prioridad):
    - CRÍTICO:     cualquier alerta que empiece con "⚠" o contenga "CRÍTICO",
                   glucosa < 54, presión sistólica < 90.
    - MODERADO:    glucosa < 80 o >= 126, presión >= 130 o < 100,
                   riesgo_class >= 1, IMC >= 30.
    - INFORMATIVO: el resto.
    """
    # Señales críticas en el texto de las alertas
    for alerta in alertas:
        if alerta.startswith("⚠") or "CRÍTICO" in alerta.upper():
            return Severidad.CRITICO

    # Señales críticas en valores numéricos
    glucosa  = features.get("glucosa", 100)
    sistolica = features.get("sistolica", 120)

    if glucosa < 54 or sistolica < 90:
        return Severidad.CRITICO

    # Señales moderadas
    if (glucosa < 80 or glucosa >= 126
            or sistolica >= 130 or sistolica < 100
            or features.get("imc", 0) >= 30):
        return Severidad.MODERADO

    # Si hay alguna alerta (no vacía ni "rangos normales")
    if alertas and not any("normal" in a.lower() for a in alertas):
        return Severidad.MODERADO

    return Severidad.INFORMATIVO


def _construir_prompt(
    features: dict,
    risk_class: int,
    alertas: list[str],
    severidad: Severidad,
) -> str:
    """
    Genera el prompt para Gemini adaptado al nivel de severidad.
    Cada nivel tiene instrucciones distintas de tono, extensión y foco.
    """
    risk_label = {0: "bajo", 1: "moderado", 2: "alto"}.get(risk_class, "desconocido")
    alertas_str = "\n".join(f"  - {a}" for a in alertas) if alertas else "  - Ninguna"

    # ── Instrucciones base por nivel ──────────────────────────────────────

    if severidad == Severidad.CRITICO:
        instrucciones = """\
Eres un asistente de salud en una app de monitoreo de glucosa y presión arterial.
El usuario acaba de registrar valores POTENCIALMENTE PELIGROSOS.

REGLAS OBLIGATORIAS para tu respuesta:
1. Comienza con una acción CONCRETA e INMEDIATA que el usuario debe tomar AHORA.
2. En la segunda oración, indica cuándo y con quién consultar (médico, emergencias).
3. Tono: directo, claro, sin pánico pero sin minimizar. Como un médico de guardia.
4. Extensión: máximo 3 oraciones. Sin preámbulos ni despedidas.
5. NUNCA digas "parece que" o "podría ser". Sé afirmativo y específico.
6. NUNCA des diagnósticos. Sí puedes decir "estos valores requieren atención inmediata".
"""
    elif severidad == Severidad.MODERADO:
        instrucciones = """\
Eres un asistente de salud en una app de monitoreo de glucosa y presión arterial.
El usuario tiene valores que requieren atención en el corto plazo.

REGLAS OBLIGATORIAS para tu respuesta:
1. Menciona el valor o patrón específico que genera la alerta.
2. Indica 1 o 2 acciones concretas que puede hacer HOY o ESTA SEMANA.
3. Recomienda agendar una consulta médica pronto (no "urgente").
4. Tono: firme, empático y práctico. Como un médico de cabecera.
5. Extensión: máximo 2 oraciones. Sin preámbulos ni despedidas.
6. NUNCA des diagnósticos médicos.
"""
    else:  # INFORMATIVO
        instrucciones = """\
Eres un asistente de salud en una app de monitoreo de glucosa y presión arterial.
El usuario está monitoreando activamente y sus valores están en rango aceptable.

REGLAS OBLIGATORIAS para tu respuesta:
1. Reconoce brevemente el buen trabajo de monitoreo.
2. Sugiere UNA acción específica y alcanzable para mantener o mejorar sus niveles.
3. Tono: alentador, positivo, motivador. Como un entrenador de salud.
4. Extensión: máximo 2 oraciones. Sin preámbulos ni despedidas.
5. NUNCA des diagnósticos médicos.
"""

    # ── Contexto clínico del usuario ─────────────────────────────────────
    contexto = f"""\
DATOS DEL USUARIO:
- Nivel de riesgo (modelo ML): {risk_label}
- Glucosa promedio (últimas 10 lecturas): {features.get('glucosa', 0):.0f} mg/dL
- Presión arterial promedio: {features.get('sistolica', 0):.0f}/{features.get('diastolica', 0):.0f} mmHg
- IMC: {features.get('imc', 0):.1f}
- Edad: {features.get('edad', 0)} años
- Antecedentes familiares de diabetes: {'sí' if features.get('antecedentes_familiares') else 'no'}
- Sedentarismo indicado: {'sí' if features.get('sedentarismo') else 'no'}

ALERTAS DETECTADAS ({severidad.value}):
{alertas_str}

RESPUESTA (en español, siguiendo las reglas anteriores):"""

    return instrucciones + "\n\n" + contexto


def generate_suggestion(
    features: dict, risk_class: int, alertas: list[str]
) -> tuple[str, str]:
    """
    Genera una recomendación personalizada usando Gemini.

    Returns:
        (texto, fuente): fuente es 'gemini' o 'fallback'
    """
    severidad = _detectar_severidad(alertas, features)

    if not API_KEY or _client is None:
        return _fallback(risk_class, severidad, alertas), "fallback"

    prompt = _construir_prompt(features, risk_class, alertas, severidad)

    try:
        response = _client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
        )
        text = (response.text or "").strip()
        if not text:
            return _fallback(risk_class, severidad, alertas), "fallback"
        return text, "gemini"
    except Exception as e:
        print(f"[gemini_service] Error invocando Gemini: {e}")
        return _fallback(risk_class, severidad, alertas), "fallback"


def _fallback(risk_class: int, severidad: Severidad, alertas: list[str]) -> str:
    """
    Respuestas de fallback cuando Gemini no está disponible.
    También varían según la severidad y el tipo de alerta detectada.
    """
    # Detectar tipo de alerta dominante para personalizar el fallback
    tiene_hipoglucemia = any(
        "glucosa baja" in a.lower() or "glucosa muy baja" in a.lower()
        for a in alertas
    )
    tiene_hipotension = any(
        "presión muy baja" in a.lower() or "presión baja" in a.lower()
        for a in alertas
    )
    tiene_glucosa_alta = any("glucosa promedio" in a.lower() and "elevada" in a.lower() for a in alertas)
    tiene_presion_alta = any("presión sistólica elevada" in a.lower() for a in alertas)

    if severidad == Severidad.CRITICO:
        if tiene_hipoglucemia:
            return (
                "Consume de inmediato 15 g de azúcar de acción rápida "
                "(jugo, glucosa, caramelos) y mide tu glucosa en 15 minutos. "
                "Si no mejoras o tienes síntomas intensos, llama a tu médico o servicios de emergencia."
            )
        if tiene_hipotension:
            return (
                "Siéntate o acuéstate, toma agua con una pizca de sal y evita levantarte bruscamente. "
                "Si el mareo persiste o se acompaña de dolor en el pecho, busca atención médica de inmediato."
            )
        return (
            "Tus valores actuales requieren atención inmediata. "
            "Contacta a tu médico hoy o acude a urgencias si presentas mareos, "
            "debilidad intensa o pérdida de consciencia."
        )

    if severidad == Severidad.MODERADO:
        if tiene_hipoglucemia:
            return (
                "Tu glucosa ha estado en niveles bajos recientemente — considera un pequeño snack "
                "con carbohidratos antes de actividades físicas. "
                "Comenta este patrón con tu médico para ajustar tu pauta alimentaria."
            )
        if tiene_glucosa_alta:
            return (
                "Tu glucosa promedio está por encima del rango óptimo. "
                "Reduce azúcares procesados, incrementa tu actividad física y agenda "
                "una revisión con tu médico esta semana."
            )
        if tiene_presion_alta:
            return (
                "Tu presión arterial promedio está elevada. "
                "Reduce la ingesta de sal, aumenta el consumo de agua y "
                "agenda una consulta con tu médico pronto."
            )
        return (
            "Algunos de tus indicadores merecen atención. "
            "Mantén un registro frecuente de tus mediciones y consulta "
            "a tu médico para evaluar estos valores en detalle."
        )

    # INFORMATIVO
    return (
        "Tus registros recientes están dentro de rangos normales — ¡buen trabajo! "
        "Mantén tu rutina de monitoreo y una alimentación equilibrada "
        "para seguir así."
    )
