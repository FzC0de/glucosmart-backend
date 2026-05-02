"""
GlucoSmart API
==============
Backend FastAPI que expone:

- POST   /api/users               crear / actualizar usuario
- GET    /api/users/{user_id}     obtener usuario
- POST   /api/readings            registrar medición
- GET    /api/readings/{user_id}  historial de mediciones
- GET    /api/notifications/{user_id}
        ejecuta Random Forest + Gemini y devuelve nivel de riesgo,
        alertas y recomendación personalizada.
- GET    /api/model-info          metadatos del modelo cargado

Para correr en local:
    uvicorn main:app --reload
"""
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from database import get_db, init_db
from gemini_service import generate_suggestion
from ml_service import get_model_info, predict_risk
from models import Prediction, Reading, Suggestion, User
from schemas import (
    NotificationResponse,
    ReadingCreate,
    ReadingResponse,
    UserCreate,
    UserResponse,
)

app = FastAPI(
    title="GlucoSmart API",
    description=(
        "Backend para análisis de riesgo cardiometabólico con "
        "Random Forest + Gemini AI."
    ),
    version="0.4.0",
)

# CORS abierto para desarrollo. En producción, restringir a la app móvil.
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


# ---------------------- ROOT / HEALTH ----------------------

@app.get("/")
def root():
    return {"service": "GlucoSmart API", "version": "0.4.0", "status": "ok"}


@app.get("/api/model-info")
def model_info():
    try:
        return get_model_info()
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))


# ---------------------- USERS ----------------------

@app.post("/api/users", response_model=UserResponse)
def crear_o_actualizar_usuario(payload: UserCreate, db: Session = Depends(get_db)):
    """Crea un nuevo usuario, o actualiza uno existente si el email ya está registrado."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user:
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(user, field, value)
    else:
        user = User(**payload.model_dump())
        db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.get("/api/users/{user_id}", response_model=UserResponse)
def obtener_usuario(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return user


# ---------------------- READINGS ----------------------

@app.post("/api/readings", response_model=ReadingResponse)
def registrar_medicion(payload: ReadingCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    reading_data = payload.model_dump(exclude_unset=True)
    reading = Reading(**reading_data)
    db.add(reading)
    db.commit()
    db.refresh(reading)
    return reading


@app.get("/api/readings/{user_id}", response_model=list[ReadingResponse])
def historial_mediciones(user_id: int, db: Session = Depends(get_db)):
    return (
        db.query(Reading)
        .filter(Reading.user_id == user_id)
        .order_by(Reading.fecha.desc())
        .all()
    )


# ---------------------- NOTIFICATIONS (ML + GEMINI) ----------------------

@app.get("/api/notifications/{user_id}", response_model=NotificationResponse)
def obtener_notificaciones(user_id: int, db: Session = Depends(get_db)):
    """
    Endpoint principal de la app:
      1. Obtiene perfil + últimas mediciones del usuario.
      2. Construye el vector de features.
      3. Predice el nivel de riesgo con Random Forest.
      4. Construye lista de alertas a partir de las features.
      5. Pide a Gemini una recomendación personalizada.
      6. Guarda predicción y sugerencia en la BD.
      7. Devuelve todo a la app.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    readings = (
        db.query(Reading)
        .filter(Reading.user_id == user_id)
        .order_by(Reading.fecha.desc())
        .limit(10)
        .all()
    )

    # ----- Caso sin mediciones -----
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

    # ----- Construir vector de features -----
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

    # ----- Predicción ML -----
    risk_class, risk_prob = predict_risk(features)
    risk_labels = {0: "Bajo", 1: "Moderado", 2: "Alto"}

    # ----- Alertas -----
    alertas = _construir_alertas(features, risk_class)

    # ----- Recomendación con Gemini -----
    sugerencia, fuente = generate_suggestion(features, risk_class, alertas)
    recomendaciones = [sugerencia]

    # ----- Persistir -----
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
        alertas.append(
            f"Glucosa promedio elevada ({features['glucosa']:.0f} mg/dL)."
        )
    elif features["glucosa"] >= 100:
        alertas.append(
            f"Glucosa promedio en rango prediabético ({features['glucosa']:.0f} mg/dL)."
        )

    if features["imc"] >= 30:
        alertas.append(f"IMC en rango de obesidad ({features['imc']:.1f}).")
    elif features["imc"] >= 25:
        alertas.append(f"IMC en rango de sobrepeso ({features['imc']:.1f}).")

    if features["sistolica"] >= 140:
        alertas.append(
            f"Presión sistólica elevada ({features['sistolica']:.0f} mmHg)."
        )

    if features["antecedentes_familiares"]:
        alertas.append("Tienes antecedentes familiares de diabetes.")

    if features["sedentarismo"]:
        alertas.append("Has indicado sedentarismo en tu perfil.")

    if not alertas and risk_class == 0:
        alertas.append("No se detectan factores de riesgo significativos.")

    return alertas
