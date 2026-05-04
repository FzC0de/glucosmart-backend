"""
Servicio de autenticación de GlucoSmart.

Responsabilidades:
- Hashear contraseñas con bcrypt.
- Verificar contraseñas.
- Generar y validar JWT.
- Generar tokens aleatorios para verificación de email y reset de contraseña.
- Verificar id_tokens de Google Sign-In.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

# ----- Configuración -----
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "cambia-esto-en-produccion")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 días

# ----- Hash de contraseñas -----
# bcrypt es el estándar; passlib lo envuelve para que sea fácil cambiar de algoritmo después
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Convierte una contraseña en su hash bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verifica si la contraseña coincide con el hash guardado."""
    if not password_hash:
        return False
    return pwd_context.verify(plain_password, password_hash)


# ----- JWT -----

def create_access_token(user_id: int, email: str) -> str:
    """Genera un JWT firmado para identificar al usuario en peticiones futuras."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """Devuelve el payload del JWT si es válido, o None si no."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


# ----- Tokens aleatorios (email verification & password reset) -----

def generate_random_token(length: int = 48) -> str:
    """Genera un token URL-safe aleatorio para enlaces por email."""
    return secrets.token_urlsafe(length)


# ----- Google Sign-In -----

def verify_google_id_token(id_token_str: str) -> dict | None:
    """
    Verifica un id_token recibido del cliente Google Sign-In.

    Devuelve el dict con la info del usuario (sub, email, name, etc.)
    si el token es válido, o None si no.

    Importa google.oauth2.id_token sólo cuando se llama, para que el
    backend pueda arrancar incluso si la dependencia no está disponible.
    """
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
    except ImportError:
        print("[auth_service] google-auth no está instalado")
        return None

    client_ids_str = os.getenv("GOOGLE_CLIENT_IDS", "").strip()
    if not client_ids_str:
        print("[auth_service] GOOGLE_CLIENT_IDS no está configurado")
        return None

    # Acepta múltiples client IDs separados por coma (Android, iOS, Web)
    allowed_audiences = [c.strip() for c in client_ids_str.split(",") if c.strip()]

    try:
        info = google_id_token.verify_oauth2_token(
            id_token_str,
            google_requests.Request(),
            audience=None,  # validamos manualmente abajo
        )

        # Validar que el `aud` sea uno de los nuestros
        if info.get("aud") not in allowed_audiences:
            print(f"[auth_service] aud no autorizado: {info.get('aud')}")
            return None

        # Validar que sea Google quien firma
        if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
            return None

        return info
    except ValueError as e:
        print(f"[auth_service] id_token inválido: {e}")
        return None
