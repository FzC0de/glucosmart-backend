"""
GlucoSmart API v0.5
===================

Cambios respecto a v0.4:
- Endpoints protegidos con JWT vía dependency `get_current_user`.
- Se elimina `user_id` del body de POST /api/readings (se infiere del JWT).
- GET /api/notifications ya no recibe userId; usa el del JWT.
- Se monta el `auth_router` con todos los endpoints de autenticación.
- Se montan las páginas HTML de verificación y reset.
"""
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from auth_dependency import get_current_user
from auth_router import html_router, router as auth_router
from database import get_db, init_db
from gemini_service import generate_suggestion
from ml_service import get_model_info, predict_risk
from models import Prediction, Reading, Suggestion, User
from schemas import (
    NotificationResponse,
    ReadingCreate,
    ReadingResponse,
    UserResponse,
    UserUpdate,
)

app = FastAPI(
    title="GlucoSmart API",
    description="Backend con auth JWT + Random Forest + Gemini AI.",
    version="0.5.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


# ----- Routers -----
app.include_router(auth_router)
app.include_router(html_router)


# ---------------------- ROOT / HEALTH ----------------------

@app.get("/")
def root():
    return {"service": "GlucoSmart API", "version": "0.5.0", "status": "ok"}


@app.get("/api/model-info")
def model_info():
    try:
        return get_model_info()
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))


# ---------------------- USER (protected) ----------------------

@app.get("/api/users/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@app.patch("/api/users/me", response_model=UserResponse)
def update_me(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user


# ---------------------- READINGS (protected) ----------------------

@app.post("/api/readings", response_model=ReadingResponse)
def registrar_medicion(
    payload: ReadingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reading = Reading(
        user_id=current_user.id,
        **payload.model_dump(exclude_unset=True),
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)
    return reading


@app.get("/api/readings", response_model=list[ReadingResponse])
def historial_mediciones(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(Reading)
        .filter(Reading.user_id == current_user.id)
        .order_by(Reading.fecha.desc())
        .all()
    )


# ---------------------- NOTIFICATIONS (protected) ----------------------

@app.get("/api/notifications", response_model=NotificationResponse)
def obtener_notificaciones(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = current_user
    user_id = user.id

    readings = (
        db.query(Reading)
        .filter(Reading.user_id == user_id)
        .order_by(Reading.fecha.desc())
        .limit(10)
        .all()
    )

    if not readings:
        return NotificationResponse(
            risk_class=0,
            risk_label="Sin datos",
            risk_probability=0.0,
            alertas=["Aún no has registrado mediciones."],
            recomendaciones=[
                "Empieza registrando tu glucosa y presión para recibir un análisis."
            ],
            features_usadas={},
        )

    glucosas = [r.glucosa for r in readings if r.glucosa is not None]
    sis = [r.presion_sis for r in readings if r.presion_sis is not None]
    dia = [r.presion_dia for r in readings if r.presion_dia is not None]
    condiciones = user.condiciones_medicas or []

    features = {
        "edad": user.calcular_edad() or 30,
        "glucosa": (sum(glucosas) / len(glucosas)) if glucosas else 100.0,
        "sistolica": (sum(sis) / len(sis)) if sis else 120,
        "diastolica": (sum(dia) / len(dia)) if dia else 80,
        "imc": user.calcular_imc() or 22.0,
        "antecedentes_familiares": int("Familiares con diabetes" in condiciones),
        "sedentarismo": int("Sedentarismo" in condiciones),
    }

    risk_class, risk_prob = predict_risk(features)
    risk_labels = {0: "Bajo", 1: "Moderado", 2: "Alto"}

    alertas = _construir_alertas(features, risk_class)

    sugerencia, fuente = generate_suggestion(features, risk_class, alertas)
    recomendaciones = [sugerencia]

    pred = Prediction(
        user_id=user_id,
        risk_class=risk_class,
        risk_probability=risk_prob,
        features_used=features,
    )
    db.add(pred)
    db.commit()
    db.refresh(pred)

    sug = Suggestion(
        user_id=user_id,
        prediction_id=pred.id,
        suggestion_text=sugerencia,
        source=fuente,
    )
    db.add(sug)
    db.commit()

    return NotificationResponse(
        risk_class=risk_class,
        risk_label=risk_labels[risk_class],
        risk_probability=risk_prob,
        alertas=alertas,
        recomendaciones=recomendaciones,
        features_usadas=features,
    )


def _construir_alertas(features: dict, risk_class: int) -> list[str]:
    alertas: list[str] = []

    if features["glucosa"] >= 126:
        alertas.append(f"Glucosa promedio elevada ({features['glucosa']:.0f} mg/dL).")
    elif features["glucosa"] >= 100:
        alertas.append(
            f"Glucosa promedio en rango prediabético ({features['glucosa']:.0f} mg/dL)."
        )

    if features["imc"] >= 30:
        alertas.append(f"IMC en rango de obesidad ({features['imc']:.1f}).")
    elif features["imc"] >= 25:
        alertas.append(f"IMC en rango de sobrepeso ({features['imc']:.1f}).")

    if features["sistolica"] >= 140:
        alertas.append(f"Presión sistólica elevada ({features['sistolica']:.0f} mmHg).")

    if features["antecedentes_familiares"]:
        alertas.append("Tienes antecedentes familiares de diabetes.")

    if features["sedentarismo"]:
        alertas.append("Has indicado sedentarismo en tu perfil.")

    if not alertas and risk_class == 0:
        alertas.append("No se detectan factores de riesgo significativos.")

    return alertas
