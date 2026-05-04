"""
Modelos ORM (tablas) de GlucoSmart v0.5.

Cambios respecto a v0.4:
- User: agregamos password_hash, google_sub, email_verificado,
  verificacion_token, reset_token, reset_token_expira.
"""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import relationship

from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    nombre = Column(String(255))
    fecha_nacimiento = Column(DateTime)
    peso = Column(Float)
    altura = Column(Float)
    telefono = Column(String(50), default="")
    condiciones_medicas = Column(JSON, default=list)
    foto_path = Column(String(500), nullable=True)
    notificaciones_activas = Column(Integer, default=1)

    # ----- Auth (v0.5) -----
    password_hash = Column(String(255), nullable=True)
    google_sub = Column(String(255), unique=True, nullable=True, index=True)
    email_verificado = Column(Boolean, default=False, nullable=False)
    verificacion_token = Column(String(255), nullable=True, index=True)
    reset_token = Column(String(255), nullable=True, index=True)
    reset_token_expira = Column(DateTime, nullable=True)

    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    readings = relationship(
        "Reading", back_populates="user", cascade="all, delete-orphan"
    )
    predictions = relationship(
        "Prediction", back_populates="user", cascade="all, delete-orphan"
    )

    def calcular_imc(self) -> float:
        if self.peso and self.altura and self.altura > 0:
            return self.peso / (self.altura ** 2)
        return 0.0

    def calcular_edad(self) -> int:
        if not self.fecha_nacimiento:
            return 0
        hoy = date.today()
        nac = (
            self.fecha_nacimiento.date()
            if isinstance(self.fecha_nacimiento, datetime)
            else self.fecha_nacimiento
        )
        return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


class Reading(Base):
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    glucosa = Column(Float, nullable=True)
    presion_sis = Column(Integer, nullable=True)
    presion_dia = Column(Integer, nullable=True)
    notas = Column(String(500), default="")
    fecha = Column(DateTime, server_default=func.now())
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="readings")


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_class = Column(Integer, nullable=False)
    risk_probability = Column(Float, nullable=False)
    features_used = Column(JSON)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="predictions")
    suggestions = relationship(
        "Suggestion", back_populates="prediction", cascade="all, delete-orphan"
    )


class Suggestion(Base):
    __tablename__ = "suggestions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prediction_id = Column(
        Integer, ForeignKey("predictions.id", ondelete="CASCADE"), nullable=True
    )
    suggestion_text = Column(String(2000), nullable=False)
    source = Column(String(20), default="gemini")
    created_at = Column(DateTime, server_default=func.now())

    prediction = relationship("Prediction", back_populates="suggestions")
