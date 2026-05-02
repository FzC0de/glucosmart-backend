"""
Modelos ORM (tablas) de GlucoSmart.

Tablas:
- users:        perfil del usuario
- readings:     mediciones de glucosa y presión
- predictions:  predicciones del modelo Random Forest
- suggestions:  recomendaciones generadas por Gemini
"""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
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
    peso = Column(Float)  # kg
    altura = Column(Float)  # m
    telefono = Column(String(50), default="")
    condiciones_medicas = Column(JSON, default=list)
    foto_path = Column(String(500), nullable=True)
    notificaciones_activas = Column(Integer, default=1)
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
        edad = hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))
        return edad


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
    risk_class = Column(Integer, nullable=False)  # 0=Bajo, 1=Moderado, 2=Alto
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
    source = Column(String(20), default="gemini")  # 'gemini' o 'fallback'
    created_at = Column(DateTime, server_default=func.now())

    prediction = relationship("Prediction", back_populates="suggestions")
