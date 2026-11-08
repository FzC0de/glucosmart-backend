"""
Esquemas Pydantic v0.5.

Adiciones respecto a v0.4:
- Schemas de auth: registro, login, Google sign-in, reset password.
- UserResponse incluye email_verificado.
- ReadingUpdate permite actualizar parcialmente una medición.
"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------------------- AUTH ----------------------

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    nombre: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class GoogleLoginRequest(BaseModel):
    id_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserResponse"


# ---------------------- USERS ----------------------

class UserUpdate(BaseModel):
    nombre: str | None = None
    fecha_nacimiento: datetime | None = None
    peso: float | None = None
    altura: float | None = None
    telefono: str | None = None
    condiciones_medicas: list[str] | None = None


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
    email_verificado: bool
    foto_path: str | None = None


# ---------------------- READINGS ----------------------

class ReadingCreate(BaseModel):
    glucosa: float | None = None
    presion_sis: int | None = None
    presion_dia: int | None = None
    notas: str = ""
    fecha: datetime | None = None


class ReadingUpdate(BaseModel):
    """Todos los campos son opcionales para permitir PATCH parcial."""

    glucosa: float | None = None
    presion_sis: int | None = None
    presion_dia: int | None = None
    notas: str | None = None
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
    risk_class: int
    risk_label: str
    risk_probability: float
    alertas: list[str]
    recomendaciones: list[str]
    features_usadas: dict[str, Any]


# ---------------------- GENERIC ----------------------

class MessageResponse(BaseModel):
    message: str


# Resolver forward references
TokenResponse.model_rebuild()
