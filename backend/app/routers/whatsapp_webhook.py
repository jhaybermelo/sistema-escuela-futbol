import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.logging_config import get_logger
from app.database import get_db
from app.repositories.notification_log_repository import NotificationLogRepository

# Sin JWT porque lo llama Meta: el GET exige el token de verificación y el POST
# una firma HMAC con el secreto de la app.
router = APIRouter(prefix="/public/whatsapp", tags=["public"])
logger = get_logger("notificaciones", settings.LOG_DIR)

_ESTADOS = {"sent": "enviado", "delivered": "entregado", "read": "leido", "failed": "fallido"}
# Meta puede entregar los avisos desordenados: el estado nunca retrocede.
_ORDEN = {"enviado": 0, "fallido": 1, "entregado": 2, "leido": 3}


@router.get("/webhook", response_class=PlainTextResponse)
async def verificar(request: Request):
    params = request.query_params
    esperado = settings.WHATSAPP_VERIFY_TOKEN
    if (
        not esperado
        or params.get("hub.mode") != "subscribe"
        or not hmac.compare_digest(params.get("hub.verify_token", "").encode(), esperado.encode())
    ):
        raise HTTPException(status_code=403)
    return params.get("hub.challenge", "")


@router.post("/webhook")
async def recibir(request: Request, db: AsyncSession = Depends(get_db)):
    cuerpo = await request.body()
    secreto = settings.WHATSAPP_APP_SECRET
    firma = "sha256=" + hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
    recibida = request.headers.get("x-hub-signature-256", "")
    if not secreto or not hmac.compare_digest(recibida.encode(), firma.encode()):
        raise HTTPException(status_code=403)

    repo = NotificationLogRepository(db)
    for entry in json.loads(cuerpo).get("entry", []):
        for change in entry.get("changes", []):
            for aviso in change.get("value", {}).get("statuses", []):
                estado = _ESTADOS.get(aviso.get("status"))
                registro = await repo.get_by_wamid(aviso.get("id", "")) if estado else None
                if not registro or _ORDEN[estado] <= _ORDEN[registro.estado]:
                    continue
                registro.estado = estado
                if estado == "fallido":
                    error = (aviso.get("errors") or [{}])[0]
                    registro.exitoso = False
                    registro.detalle_error = f"{error.get('code', '')} {error.get('title', '')}".strip()
                    logger.warning(f"[WHATSAPP_NO_ENTREGADO] id={registro.id} error={registro.detalle_error}")
                else:
                    registro.exitoso = True
                    registro.detalle_error = None
    await db.commit()
    return {"status": "ok"}
