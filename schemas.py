"""
Esquemas Pydantic.

Definen el contrato de entrada/salida de la API:
- *Create:   datos que el cliente ENVÍA al servidor.
- *Response: datos que el servidor RESPONDE al cliente.
"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr


# ---------------------- USERS ----------------------

class UserCreate(BaseModel):
    email: EmailStr
    nombre: str | None = None
    fecha_nacimiento: datetime | None = None
    peso: float | None = None
    altura: float | None = None
    telefono: str = ""
    condiciones_medicas: list[str] = []


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    nombre: str | None
    fecha_nacimiento: datetime | None
    peso: float | None
    altura: float | None
    telefono: str
    condiciones_medicas: list[str]


# ---------------------- READINGS ----------------------

class ReadingCreate(BaseModel):
    user_id: int
    glucosa: float | None = None
    presion_sis: int | None = None
    presion_dia: int | None = None
    notas: str = ""
    fecha: datetime | None = None


class ReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    glucosa: float | None
    presion_sis: int | None
    presion_dia: int | None
    notas: str
    fecha: datetime


# ---------------------- NOTIFICATIONS ----------------------

class NotificationResponse(BaseModel):
    risk_class: int  # 0, 1, 2
    risk_label: str  # "Bajo", "Moderado", "Alto"
    risk_probability: float  # 0.0 - 1.0
    alertas: list[str]
    recomendaciones: list[str]
    features_usadas: dict[str, Any]
