from email.message import EmailMessage

import aiosmtplib
import httpx

from app.config import settings
from app.core.logging_config import get_logger

logger = get_logger("notificaciones", settings.LOG_DIR)


async def enviar_email(destinatario: str, asunto: str, cuerpo: str) -> None:
    if not email_activo():
        raise RuntimeError("SMTP no configurado (SMTP_HOST/SMTP_USER faltantes)")

    mensaje = EmailMessage()
    mensaje["From"] = settings.SMTP_FROM or settings.SMTP_USER
    mensaje["To"] = destinatario
    mensaje["Subject"] = asunto
    mensaje.set_content(cuerpo)

    await aiosmtplib.send(
        mensaje,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        start_tls=True,
    )


def whatsapp_activo() -> bool:
    return bool(settings.WHATSAPP_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)


def email_activo() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USER)


def _numero_internacional(telefono: str) -> str:
    """Deja solo dígitos y antepone 57 a los celulares colombianos de 10 dígitos."""
    digitos = "".join(c for c in telefono if c.isdigit())
    if len(digitos) == 10 and digitos.startswith("3"):
        return "57" + digitos
    if len(digitos) == 12 and digitos.startswith("57"):
        return digitos
    raise ValueError(f"Teléfono no válido para WhatsApp: {telefono!r}")


async def enviar_whatsapp(telefono: str, plantilla: str, parametros: list[str]) -> str | None:
    """Envía una plantilla aprobada por Meta (WhatsApp Cloud API) y devuelve el ID
    del mensaje.

    Que no lance error significa que Meta aceptó el mensaje, no que ya se entregó
    (eso lo informa después el webhook).
    """
    if not whatsapp_activo():
        raise RuntimeError("WhatsApp sin configurar")

    cuerpo = {
        "messaging_product": "whatsapp",
        "to": _numero_internacional(telefono),
        "type": "template",
        "template": {
            "name": plantilla,
            "language": {"code": "es_CO"},
            "components": [
                {"type": "body", "parameters": [{"type": "text", "text": p} for p in parametros]}
            ],
        },
    }
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"https://graph.facebook.com/v23.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
            json=cuerpo,
        )
    if response.is_error:
        raise RuntimeError(f"Meta respondió {response.status_code}: {response.text[:400]}")
    mensajes = response.json().get("messages") or [{}]
    return mensajes[0].get("id")
