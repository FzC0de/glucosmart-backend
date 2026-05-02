"""
Configuración de la base de datos.

- En local: usa SQLite por defecto (no requiere instalar Postgres).
- En Render: usa Postgres a través de la variable de entorno DATABASE_URL.

Para usar Postgres localmente, define DATABASE_URL en `.env`:
    DATABASE_URL=postgresql://usuario:password@localhost:5432/glucosmart
"""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./glucosmart.db")

# Render entrega la URL como `postgres://...`
# pero SQLAlchemy 2.x requiere `postgresql://...`
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def init_db() -> None:
    """Crea las tablas si no existen. Se llama al inicio de la app."""
    # Importante: importar models antes de create_all para que las tablas se registren
    from models import User, Reading, Prediction, Suggestion  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db():
    """Dependencia de FastAPI para inyectar una sesión de BD por request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
