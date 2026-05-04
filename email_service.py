"""
Servicio de envío de emails transaccionales con Resend.

Si RESEND_API_KEY no está configurado, los métodos imprimen el contenido
en consola en lugar de fallar (útil para desarrollo local).
"""
import os

import resend

API_KEY = os.getenv("RESEND_API_KEY", "").strip()
FROM_EMAIL = os.getenv("RESEND_FROM_EMAIL", "onboarding@resend.dev").strip()

# URL pública del backend (donde están las páginas /verify-email y /reset-password)
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

if API_KEY:
    resend.api_key = API_KEY


def _send(to: str, subject: str, html: str) -> bool:
    """Envío genérico. Devuelve True si se envió, False si falló o estaba mockeado."""
    if not API_KEY:
        print(f"\n[email_service] (mock) Para: {to}")
        print(f"[email_service] (mock) Asunto: {subject}")
        print(f"[email_service] (mock) HTML:\n{html}\n")
        return False

    try:
        resend.Emails.send({
            "from": FROM_EMAIL,
            "to": [to],
            "subject": subject,
            "html": html,
        })
        return True
    except Exception as e:
        print(f"[email_service] Error enviando email a {to}: {e}")
        return False


def send_verification_email(to: str, nombre: str, token: str) -> bool:
    """Envía un email con el link para verificar el correo del usuario."""
    link = f"{PUBLIC_BASE_URL}/verify-email?token={token}"
    html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
      <h2 style="color: #2F80ED;">¡Bienvenido a GlucoSmart, {nombre}!</h2>
      <p>Gracias por registrarte. Para verificar tu correo electrónico, haz clic en el siguiente botón:</p>
      <p style="text-align: center; margin: 30px 0;">
        <a href="{link}"
           style="background: #2F80ED; color: white; padding: 14px 28px;
                  text-decoration: none; border-radius: 8px; font-weight: bold;
                  display: inline-block;">
          Verificar mi correo
        </a>
      </p>
      <p style="color: #6B7280; font-size: 13px;">
        Si el botón no funciona, copia y pega este enlace en tu navegador:<br>
        <a href="{link}">{link}</a>
      </p>
      <hr style="border: none; border-top: 1px solid #E5E7EB; margin: 30px 0;">
      <p style="color: #9CA3AF; font-size: 12px;">
        Si no creaste esta cuenta, puedes ignorar este mensaje.
      </p>
    </div>
    """
    return _send(to, "Verifica tu correo en GlucoSmart", html)


def send_reset_password_email(to: str, nombre: str, token: str) -> bool:
    """Envía un email con el link para restablecer la contraseña."""
    link = f"{PUBLIC_BASE_URL}/reset-password?token={token}"
    html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
      <h2 style="color: #2F80ED;">Restablecer tu contraseña</h2>
      <p>Hola {nombre or ''},</p>
      <p>Recibimos una solicitud para restablecer la contraseña de tu cuenta GlucoSmart.
         Haz clic en el botón para crear una nueva contraseña:</p>
      <p style="text-align: center; margin: 30px 0;">
        <a href="{link}"
           style="background: #2F80ED; color: white; padding: 14px 28px;
                  text-decoration: none; border-radius: 8px; font-weight: bold;
                  display: inline-block;">
          Restablecer contraseña
        </a>
      </p>
      <p style="color: #6B7280; font-size: 13px;">
        Si el botón no funciona, copia y pega este enlace:<br>
        <a href="{link}">{link}</a>
      </p>
      <p style="color: #6B7280; font-size: 13px;">
        Este enlace expira en 1 hora.
      </p>
      <hr style="border: none; border-top: 1px solid #E5E7EB; margin: 30px 0;">
      <p style="color: #9CA3AF; font-size: 12px;">
        Si tú no solicitaste restablecer tu contraseña, ignora este mensaje.
        Tu contraseña actual seguirá funcionando.
      </p>
    </div>
    """
    return _send(to, "Restablecer tu contraseña - GlucoSmart", html)
