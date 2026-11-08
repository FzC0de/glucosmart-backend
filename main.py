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
#modificado 1 Inicio
import os
import shutil
import uuid

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
#modificado 1 Fin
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
    ReadingUpdate,
    ReadingResponse,
    MessageResponse,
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

#modificado 2 Inicio
UPLOAD_DIR = "uploads/fotos"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@app.on_event("startup")
def on_startup() -> None:
    init_db()

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
#modificado 2 fin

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
    
# ---------------------- FOTO (protected) ----------------------MODIFICADO 3 INICIO
@app.post("/api/users/me/foto", response_model=UserResponse)
async def subir_foto_perfil(
    foto: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Validar por extensión (content_type puede ser None o inconsistente en móviles)
    extension = (foto.filename or "").rsplit(".", 1)[-1].lower() if foto.filename and "." in foto.filename else ""
    if extension not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(status_code=400, detail="Solo se permiten imágenes JPG, PNG o WEBP.")

    if current_user.foto_path and not current_user.foto_path.startswith("http"):
        ruta_anterior = current_user.foto_path.lstrip("/")
        if os.path.exists(ruta_anterior):
            os.remove(ruta_anterior)

    if not extension:
        extension = "jpg"
    nombre_archivo = f"{uuid.uuid4().hex}.{extension}"
    ruta_archivo = os.path.join(UPLOAD_DIR, nombre_archivo)

    with open(ruta_archivo, "wb") as f:
        shutil.copyfileobj(foto.file, f)

    base_url = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    current_user.foto_path = f"{base_url}/uploads/fotos/{nombre_archivo}"
    db.commit()
    db.refresh(current_user)
    return current_user
#MODIFICADO 3 FIN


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


@app.patch("/api/readings/{reading_id}", response_model=ReadingResponse)
def actualizar_medicion(
    reading_id: int,
    payload: ReadingUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reading = (
        db.query(Reading)
        .filter(
            Reading.id == reading_id,
            Reading.user_id == current_user.id,
        )
        .first()
    )

    if reading is None:
        raise HTTPException(
            status_code=404,
            detail="Medición no encontrada.",
        )

    cambios = payload.model_dump(exclude_unset=True)

    # La fecha es obligatoria en el modelo de respuesta/base de datos.
    if "fecha" in cambios and cambios["fecha"] is None:
        raise HTTPException(
            status_code=422,
            detail="La fecha de la medición no puede ser nula.",
        )

    # Las notas se almacenan como texto; null equivale a una nota vacía.
    if cambios.get("notas") is None and "notas" in cambios:
        cambios["notas"] = ""

    for campo, valor in cambios.items():
        setattr(reading, campo, valor)

    db.commit()
    db.refresh(reading)
    return reading


@app.delete("/api/readings/{reading_id}", response_model=MessageResponse)
def eliminar_medicion(
    reading_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reading = (
        db.query(Reading)
        .filter(
            Reading.id == reading_id,
            Reading.user_id == current_user.id,
        )
        .first()
    )

    if reading is None:
        raise HTTPException(
            status_code=404,
            detail="Medición no encontrada.",
        )

    db.delete(reading)
    db.commit()

    return MessageResponse(message="Medición eliminada correctamente.")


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

    alertas = _construir_alertas(features, risk_class, readings)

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


def _construir_alertas(features: dict, risk_class: int, readings: list | None = None) -> list[str]:
    """
    Genera alertas clínicas relevantes para el usuario.

    Evalúa TANTO valores bajos (hipoglucemia, hipotensión) como altos,
    ya que ambos extremos representan riesgo real de desmayo o emergencia.
    No asume que el usuario es sano — trata cada lectura como potencialmente
    significativa para una persona que ya monitorea su salud activamente.
    """
    alertas: list[str] = []

    glucosa_prom = features["glucosa"]
    sis_prom = features["sistolica"]
    dia_prom = features["diastolica"]

    # ── LECTURAS INDIVIDUALES RECIENTES ─────────────────────────────────
    # Las alertas más urgentes se basan en la lectura MÁS RECIENTE,
    # no en el promedio (un promedio puede ocultar un valor peligroso).
    if readings:
        ultima_glucosa = next((r.glucosa for r in readings if r.glucosa is not None), None)
        ultima_sis = next((r.presion_sis for r in readings if r.presion_sis is not None), None)
        ultima_dia = next((r.presion_dia for r in readings if r.presion_dia is not None), None)

        # — Hipoglucemia (VALORES BAJOS) —
        if ultima_glucosa is not None:
            if ultima_glucosa < 54:
                alertas.append(
                    f"⚠ CRÍTICO: Glucosa muy baja en última lectura ({ultima_glucosa:.0f} mg/dL). "
                    f"Riesgo inmediato de desmayo. Consume azúcar de acción rápida."
                )
            elif ultima_glucosa < 70:
                alertas.append(
                    f"Glucosa baja en última lectura ({ultima_glucosa:.0f} mg/dL). "
                    f"Puede causar mareos y debilidad. Considera ingerir algo."
                )
            elif ultima_glucosa < 80:
                alertas.append(
                    f"Glucosa en límite bajo ({ultima_glucosa:.0f} mg/dL). Mantente atento."
                )

        # — Hipotensión (PRESIÓN BAJA) —
        if ultima_sis is not None:
            if ultima_sis < 90:
                alertas.append(
                    f"⚠ CRÍTICO: Presión muy baja en última lectura ({ultima_sis}/{ultima_dia} mmHg). "
                    f"Riesgo de desmayo. Siéntate, hidrátate y evita movimientos bruscos."
                )
            elif ultima_sis < 100:
                alertas.append(
                    f"Presión baja en última lectura ({ultima_sis}/{ultima_dia} mmHg). "
                    f"Puede causar mareos al levantarte."
                )

    # ── TENDENCIAS (PROMEDIOS) ───────────────────────────────────────────
    # Alertas basadas en el comportamiento sostenido de las últimas lecturas.

    # Glucosa promedio — bajo
    if glucosa_prom < 70:
        alertas.append(
            f"Glucosa promedio baja ({glucosa_prom:.0f} mg/dL). "
            f"Revisa tu pauta alimentaria y de medicación con tu médico."
        )
    elif glucosa_prom < 80:
        alertas.append(
            f"Glucosa promedio en límite bajo ({glucosa_prom:.0f} mg/dL). "
            f"Observa si hay síntomas de hipoglucemia."
        )
    # Glucosa promedio — alto
    elif glucosa_prom >= 250:
        alertas.append(
            f"Glucosa promedio muy elevada ({glucosa_prom:.0f} mg/dL). "
            f"Hiperglucemia severa. Consulta a tu médico."
        )
    elif glucosa_prom >= 180:
        alertas.append(
            f"Glucosa promedio elevada ({glucosa_prom:.0f} mg/dL). "
            f"Considera revisar tu medicación o alimentación post-comida."
        )
    elif glucosa_prom >= 126:
        alertas.append(
            f"Glucosa promedio en rango alto ({glucosa_prom:.0f} mg/dL). "
            f"Monitorea con más frecuencia y consulta a tu médico."
        )
    elif glucosa_prom >= 100:
        alertas.append(
            f"Glucosa promedio ligeramente elevada ({glucosa_prom:.0f} mg/dL). "
            f"Registra también lecturas en ayunas y post-comida para mejor contexto."
        )

    # Presión promedio — alta
    if sis_prom >= 160:
        alertas.append(
            f"Presión sistólica muy elevada en promedio ({sis_prom:.0f} mmHg). "
            f"Consulta a tu médico pronto."
        )
    elif sis_prom >= 140:
        alertas.append(
            f"Presión sistólica elevada en promedio ({sis_prom:.0f} mmHg). "
            f"Monitorea con regularidad."
        )
    elif sis_prom >= 130:
        alertas.append(
            f"Presión sistólica ligeramente alta ({sis_prom:.0f} mmHg). "
            f"Considera reducir la ingesta de sal."
        )

    # IMC
    if features["imc"] >= 30:
        alertas.append(f"IMC en rango de obesidad ({features['imc']:.1f}).")
    elif features["imc"] >= 25:
        alertas.append(f"IMC con sobrepeso ({features['imc']:.1f}).")

    if features["antecedentes_familiares"]:
        alertas.append("Tienes antecedentes familiares de diabetes registrados.")

    if features["sedentarismo"]:
        alertas.append(
            "La actividad física regular ayuda a estabilizar la glucosa y la presión."
        )

    if not alertas:
        alertas.append(
            "Tus registros recientes están dentro de rangos normales. "
            "Sigue monitoreando con regularidad para detectar variaciones a tiempo."
        )

    return alertas
