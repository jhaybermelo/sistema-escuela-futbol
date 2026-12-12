import math
from datetime import date
from typing import get_args

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_admin
from app.core.logging_config import get_logger
from app.config import settings
from app.database import get_db
from app.models.notification_log import NotificationLog
from app.repositories.alumno_repository import AlumnoRepository
from app.repositories.mensualidad_repository import MensualidadRepository
from app.repositories.notification_log_repository import NotificationLogRepository
from app.repositories.school_config_repository import SchoolConfigRepository
from app.schemas.notification_log import (
    AvisoPreview,
    AvisosAlumnoResponse,
    EnviarAvisoRequest,
    EnviarRecordatoriosResult,
    EnvioCanalResult,
    NotificationLogListResponse,
    NotificationLogResponse,
    TipoAviso,
)
from app.services.reminder_service import ReminderService, canales_disponibles, construir_aviso

router = APIRouter(prefix="/notificaciones", tags=["notificaciones"], dependencies=[Depends(require_admin)])
logger = get_logger("notificaciones", settings.LOG_DIR)


def _to_response(registro: NotificationLog) -> NotificationLogResponse:
    return NotificationLogResponse(
        id=registro.id,
        alumno_id=registro.alumno_id,
        alumno_nombre=f"{registro.alumno.nombres} {registro.alumno.apellidos}",
        mensualidad_id=registro.mensualidad_id,
        tipo=registro.tipo,
        canal=registro.canal,
        enviado_en=registro.enviado_en,
        exitoso=registro.exitoso,
        detalle_error=registro.detalle_error,
        estado=registro.estado,
        destinatario=registro.destinatario,
        mensaje=registro.mensaje,
    )


@router.get("", response_model=NotificationLogListResponse)
async def list_notificaciones(
    page: int = 1,
    size: int = 20,
    alumno_id: int | None = None,
    tipo: str | None = None,
    canal: str | None = None,
    estado: str | None = None,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    repo = NotificationLogRepository(db)
    items, total = await repo.list(page, size, alumno_id=alumno_id, tipo=tipo, canal=canal, estado=estado, search=search)
    return NotificationLogListResponse(
        items=[_to_response(r) for r in items],
        total=total,
        page=page,
        size=size,
        pages=max(1, math.ceil(total / size)),
    )


@router.post("/enviar-recordatorios", response_model=EnviarRecordatoriosResult)
async def enviar_recordatorios(db: AsyncSession = Depends(get_db)):
    service = ReminderService(db)
    resultado = await service.enviar_recordatorios()
    return EnviarRecordatoriosResult(**resultado)


async def _get_alumno(alumno_id: int, db: AsyncSession):
    alumno = await AlumnoRepository(db).get_by_id(alumno_id)
    if not alumno:
        raise HTTPException(status_code=404, detail="Alumno no encontrado")
    return alumno


@router.get("/alumnos/{alumno_id}", response_model=AvisosAlumnoResponse)
async def avisos_alumno(alumno_id: int, db: AsyncSession = Depends(get_db)):
    """Qué avisos se le pueden enviar hoy a un alumno y con qué texto."""
    alumno = await _get_alumno(alumno_id, db)
    config = await SchoolConfigRepository(db).get()
    sin_pagar = await MensualidadRepository(db).list_sin_pagar(alumno_id)
    log_repo = NotificationLogRepository(db)

    avisos = []
    for tipo in get_args(TipoAviso):
        aviso = construir_aviso(tipo, sin_pagar, date.today())
        advertencia = None
        if tipo == "bloqueo" and aviso and aviso.meses <= config.meses_gracia_pago:
            advertencia = (
                f"Debe {aviso.meses} mensualidad(es) y aún no supera los "
                f"{config.meses_gracia_pago} mes(es) de gracia configurados."
            )
        avisos.append(
            AvisoPreview(
                tipo=tipo,
                disponible=aviso is not None,
                mensaje=aviso.texto if aviso else None,
                advertencia=advertencia,
                ultimo_envio=await log_repo.ultimo_envio(alumno_id, tipo),
            )
        )
    return AvisosAlumnoResponse(
        telefono=alumno.acudiente_telefono, canales=canales_disponibles(alumno), avisos=avisos
    )


@router.post("/alumnos/{alumno_id}/enviar", response_model=list[EnvioCanalResult])
async def enviar_aviso_alumno(alumno_id: int, data: EnviarAvisoRequest, db: AsyncSession = Depends(get_db)):
    """Envío manual desde la ficha del alumno; permite repetir un aviso ya enviado."""
    alumno = await _get_alumno(alumno_id, db)
    sin_pagar = await MensualidadRepository(db).list_sin_pagar(alumno_id)
    aviso = construir_aviso(data.tipo, sin_pagar, date.today())
    if not aviso:
        raise HTTPException(status_code=400, detail="El alumno no tiene mensualidades para este aviso")
    if not canales_disponibles(alumno):
        raise HTTPException(
            status_code=400,
            detail="No hay un canal de envío disponible (WhatsApp sin configurar o alumno sin contacto)",
        )
    resultados = await ReminderService(db).enviar(aviso, forzar=True)
    logger.info(f"[AVISO_MANUAL] alumno_id={alumno_id} tipo={data.tipo}")
    return [EnvioCanalResult(**r) for r in resultados]
