"""
Router de autenticación.

Endpoints:
    POST /api/auth/register          registro con email/contraseña
    POST /api/auth/login             login con email/contraseña
    POST /api/auth/google            login/registro con Google id_token
    POST /api/auth/forgot-password   solicita reset por email
    POST /api/auth/reset-password    cambia la contraseña con un token
    POST /api/auth/resend-verification reenvía el email de verificación
    GET  /api/auth/me                devuelve el usuario actual

Páginas HTML (no JSON):
    GET /verify-email?token=...      verifica el email
    GET /reset-password?token=...    formulario web para nueva contraseña
    POST /reset-password             procesa el formulario
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

import auth_service
import email_service
from auth_dependency import get_current_user
from database import get_db
from models import User
from schemas import (
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ----------------------------------------------------------------------
# REGISTER
# ----------------------------------------------------------------------

@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese email")

    verification_token = auth_service.generate_random_token()

    user = User(
        email=email,
        nombre=payload.nombre or email.split("@")[0],
        password_hash=auth_service.hash_password(payload.password),
        email_verificado=False,
        verificacion_token=verification_token,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Enviar email de verificación (no bloqueamos el registro si falla)
    email_service.send_verification_email(
        to=user.email,
        nombre=user.nombre or "",
        token=verification_token,
    )

    access_token = auth_service.create_access_token(user.id, user.email)
    return TokenResponse(access_token=access_token, user=UserResponse.model_validate(user))


# ----------------------------------------------------------------------
# LOGIN (email + password)
# ----------------------------------------------------------------------

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()

    if not user or not auth_service.verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

    access_token = auth_service.create_access_token(user.id, user.email)
    return TokenResponse(access_token=access_token, user=UserResponse.model_validate(user))


# ----------------------------------------------------------------------
# GOOGLE SIGN-IN
# ----------------------------------------------------------------------

@router.post("/google", response_model=TokenResponse)
def google_login(payload: GoogleLoginRequest, db: Session = Depends(get_db)):
    info = auth_service.verify_google_id_token(payload.id_token)
    if info is None:
        raise HTTPException(status_code=401, detail="Token de Google inválido")

    google_sub = info["sub"]
    email = info["email"].lower().strip()
    nombre = info.get("name") or email.split("@")[0]

    picture = info.get("picture")

    # Buscar primero por google_sub, luego por email
    user = db.query(User).filter(User.google_sub == google_sub).first()
    if not user:
        user = db.query(User).filter(User.email == email).first()
        if user:
            # Vincular cuenta existente con Google
            user.google_sub = google_sub
            if info.get("email_verified"):
                user.email_verificado = True
            if picture and not user.foto_path:
                user.foto_path = picture
        else:
            # Crear cuenta nueva con foto de Google
            user = User(
                email=email,
                nombre=nombre,
                google_sub=google_sub,
                email_verificado=bool(info.get("email_verified")),
                foto_path=picture,
            )
            db.add(user)
        db.commit()
        db.refresh(user)
    else:
        # Usuario ya conocido por google_sub.
        # Solo actualizamos la foto de Google si el usuario NO tiene
        # una foto propia subida (las fotos propias no son URLs de Google).
        foto_actual = user.foto_path or ""
        es_foto_google = "googleusercontent.com" in foto_actual or foto_actual == ""
        if picture and es_foto_google:
            user.foto_path = picture
            db.commit()
            db.refresh(user)

    access_token = auth_service.create_access_token(user.id, user.email)
    return TokenResponse(access_token=access_token, user=UserResponse.model_validate(user))


# ----------------------------------------------------------------------
# FORGOT PASSWORD
# ----------------------------------------------------------------------

@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()

    # Respuesta neutra: no revelamos si el email existe (seguridad)
    if user and user.password_hash:
        token = auth_service.generate_random_token()
        user.reset_token = token
        user.reset_token_expira = datetime.now(timezone.utc) + timedelta(hours=1)
        db.commit()

        email_service.send_reset_password_email(
            to=user.email,
            nombre=user.nombre or "",
            token=token,
        )

    return MessageResponse(
        message="Si el email está registrado, te enviamos instrucciones para restablecer tu contraseña."
    )


# ----------------------------------------------------------------------
# RESET PASSWORD (API JSON)
# ----------------------------------------------------------------------

@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.reset_token == payload.token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Token inválido")

    if user.reset_token_expira is None or user.reset_token_expira < datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(status_code=400, detail="Token expirado")

    user.password_hash = auth_service.hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expira = None
    db.commit()

    return MessageResponse(message="Contraseña actualizada correctamente.")


# ----------------------------------------------------------------------
# RESEND VERIFICATION
# ----------------------------------------------------------------------

@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.email_verificado:
        return MessageResponse(message="Tu email ya está verificado.")

    if not current_user.verificacion_token:
        current_user.verificacion_token = auth_service.generate_random_token()
        db.commit()

    email_service.send_verification_email(
        to=current_user.email,
        nombre=current_user.nombre or "",
        token=current_user.verificacion_token,
    )
    return MessageResponse(message="Email de verificación reenviado.")


# ----------------------------------------------------------------------
# ME (info del usuario autenticado)
# ----------------------------------------------------------------------

@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return current_user


# ======================================================================
# PÁGINAS HTML PÚBLICAS (no van bajo /api/auth, se montan en main.py)
# ======================================================================

html_router = APIRouter(tags=["auth-html"])


_HTML_BASE = """
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{title}</title>
  <style>
    body {{
      font-family: -apple-system, system-ui, Arial, sans-serif;
      background: #F4F8FF;
      color: #12305B;
      display: flex;
      min-height: 100vh;
      margin: 0;
      align-items: center;
      justify-content: center;
      padding: 16px;
    }}
    .card {{
      background: white;
      border-radius: 16px;
      padding: 32px;
      max-width: 420px;
      width: 100%;
      box-shadow: 0 8px 24px rgba(0,0,0,0.08);
      text-align: center;
    }}
    h1 {{ color: #2F80ED; margin-top: 0; }}
    input, button {{
      width: 100%;
      box-sizing: border-box;
      padding: 14px;
      margin: 8px 0;
      border-radius: 8px;
      font-size: 15px;
      font-family: inherit;
    }}
    input {{ border: 1px solid #D1D5DB; }}
    button {{
      background: #2F80ED;
      color: white;
      border: none;
      cursor: pointer;
      font-weight: 600;
    }}
    button:hover {{ background: #1E6FD9; }}
    .ok {{ color: #1DB954; font-weight: 600; }}
    .err {{ color: #FF3B30; font-weight: 600; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>GlucoSmart</h1>
    {body}
  </div>
</body>
</html>
"""


@html_router.get("/verify-email", response_class=HTMLResponse)
def verify_email_page(token: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.verificacion_token == token).first()
    if not user:
        body = '<p class="err">Enlace inválido o ya utilizado.</p>'
    else:
        user.email_verificado = True
        user.verificacion_token = None
        db.commit()
        body = (
            '<p class="ok">¡Tu email fue verificado correctamente!</p>'
            '<p>Ya puedes cerrar esta ventana y volver a la app.</p>'
        )
    return HTMLResponse(content=_HTML_BASE.format(title="Verificar email", body=body))


@html_router.get("/reset-password", response_class=HTMLResponse)
def reset_password_page(token: str):
    body = f"""
    <p>Ingresa tu nueva contraseña (mínimo 8 caracteres):</p>
    <form method="POST" action="/reset-password">
      <input type="hidden" name="token" value="{token}">
      <input type="password" name="new_password" placeholder="Nueva contraseña"
             minlength="8" required>
      <input type="password" name="confirm_password" placeholder="Confirmar contraseña"
             minlength="8" required>
      <button type="submit">Restablecer</button>
    </form>
    """
    return HTMLResponse(content=_HTML_BASE.format(title="Restablecer contraseña", body=body))


@html_router.post("/reset-password", response_class=HTMLResponse)
def reset_password_submit(
    request: Request,
    token: str = Form(...),
    new_password: str = Form(..., min_length=8),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    if new_password != confirm_password:
        body = '<p class="err">Las contraseñas no coinciden.</p><a href="javascript:history.back()">Volver</a>'
        return HTMLResponse(content=_HTML_BASE.format(title="Error", body=body))

    user = db.query(User).filter(User.reset_token == token).first()
    if not user:
        body = '<p class="err">Enlace inválido o ya utilizado.</p>'
    elif user.reset_token_expira is None or user.reset_token_expira < datetime.now(timezone.utc).replace(tzinfo=None):
        body = '<p class="err">El enlace expiró. Solicita uno nuevo desde la app.</p>'
    else:
        user.password_hash = auth_service.hash_password(new_password)
        user.reset_token = None
        user.reset_token_expira = None
        db.commit()
        body = (
            '<p class="ok">Tu contraseña fue actualizada correctamente.</p>'
            '<p>Ya puedes volver a la app e iniciar sesión.</p>'
        )

    return HTMLResponse(content=_HTML_BASE.format(title="Restablecer contraseña", body=body))
