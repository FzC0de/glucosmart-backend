"""
Servicio de inferencia del modelo Random Forest.

Carga el modelo `model.joblib` (entrenado con `train_model.py`) una sola vez
al primer uso, y expone una función simple para obtener predicciones.
"""
from pathlib import Path

import joblib
import numpy as np

MODEL_PATH = Path(__file__).parent / "model.joblib"

_bundle_cache = None


def _load_bundle() -> dict:
    """Carga el modelo en memoria. Caché simple para evitar recargas."""
    global _bundle_cache
    if _bundle_cache is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                f"No se encontró el modelo en {MODEL_PATH}. "
                "Ejecuta primero: python train_model.py"
            )
        _bundle_cache = joblib.load(MODEL_PATH)
    return _bundle_cache


def predict_risk(features: dict) -> tuple[int, float]:
    """
    Predice el nivel de riesgo a partir de las features del usuario.

    Args:
        features: dict con las claves
            edad, glucosa, sistolica, diastolica, imc,
            antecedentes_familiares, sedentarismo

    Returns:
        (risk_class, risk_probability):
            risk_class:       0 (Bajo), 1 (Moderado) o 2 (Alto)
            risk_probability: probabilidad asignada a la clase predicha (0.0-1.0)
    """
    bundle = _load_bundle()
    model = bundle["model"]
    feature_names = bundle["features"]

    X = np.array([[float(features[f]) for f in feature_names]])
    risk_class = int(model.predict(X)[0])
    probabilities = model.predict_proba(X)[0]
    risk_probability = float(probabilities[risk_class])

    return risk_class, risk_probability


def get_model_info() -> dict:
    """Devuelve metadatos del modelo cargado (para health-checks)."""
    bundle = _load_bundle()
    return {
        "features": bundle["features"],
        "classes": bundle["classes"],
        **bundle.get("metadata", {}),
    }
