from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.logging_config import get_logger
from app.models.alumno import Alumno
from app.models.mensualidad import Mensualidad
from app.repositories.mensualidad_repository import MensualidadRepository
from app.repositories.notification_log_repository import NotificationLogRepository
from app.repositories.school_config_repository import SchoolConfigRepository
from app.services.notification_service import (
    email_activo,
    enviar_email,
    enviar_whatsapp,
    whatsapp_activo,
)

logger = get_logger("notificaciones", settings.LOG_DIR)

# Nombre de cada plantilla tal como está registrada en WhatsApp Manager.
PLANTILLAS = {
    "previo_vencimiento": "nombre_mensualidad_por_vencer",
    "vencido": "mensualidad_vencida",
    "bloqueo": "mensualidad_bloqueo",
}

# Copia de las plantillas de Meta, para el email y la vista previa. WhatsApp envía
# el texto aprobado en Meta: si se edita allá, hay que actualizarlo aquí.
_CONTACTO = "3122888330"
TEXTOS = {
    "previo_vencimiento": (
        "Hola {0} 👋\n\nTe recordamos que la mensualidad de {1} por valor de {2} vence el {3}.\n\n"
        "Si ya realizaste el pago, por favor envíanos el comprobante. Para dudas, escríbenos al "
        + _CONTACTO
        + ".\n\n¡Gracias por apoyar su proceso deportivo! ⚽\nEscuela de Fútbol Yiverth Estrella"
    ),
    "vencido": (
        "Hola {0} 👋\n\nLa mensualidad de {1} presenta un saldo pendiente de {2}, vencido desde el {3}."
        "\n\nTe agradecemos ponerte al día. Si ya realizaste el pago, envíanos el comprobante al "
        + _CONTACTO
        + ".\n\nEscuela de Fútbol Yiverth Estrella ⚽"
    ),
    "bloqueo": (
        "Hola {0} 👋\n\n{1} tiene un saldo pendiente de {2} mensualidades y se cumplió el plazo límite "
        "de pago. Por este motivo no podrá asistir a los entrenamientos hasta ponerse al día.\n\n"
        "Para pagar o resolver dudas, escríbenos al "
        + _CONTACTO
        + "\n\nEscuela de Fútbol Yiverth Estrella ⚽"
    ),
}


@dataclass
class Aviso:
    """Un único mensaje para un alumno, aunque cubra varias mensualidades."""

    tipo: str
    alumno: Alumno
    # Mensualidad con la que se registra el envío (y se evita repetirlo).
    mensualidad: Mensualidad
    parametros: list[str]
    meses: int

    @property
    def texto(self) -> str:
        return TEXTOS[self.tipo].format(*self.parametros)


def _saldo(mensualidad: Mensualidad) -> Decimal:
    return mensualidad.monto - sum((p.monto for p in mensualidad.pagos), Decimal(0))


def _pesos(valor: Decimal) -> str:
    return "$" + f"{valor:,.0f}".replace(",", ".")


def construir_aviso(tipo: str, sin_pagar: list[Mensualidad], hoy: date) -> Aviso | None:
    """Arma el aviso de un alumno a partir de sus mensualidades sin pagar, ordenadas
    por periodo. Devuelve None si no hay nada que avisar de ese tipo."""
    deudas = [m for m in sin_pagar if _saldo(m) > 0]
    if tipo == "previo_vencimiento":
        deudas = [m for m in deudas if m.fecha_vencimiento >= hoy][:1]
    else:
        deudas = [m for m in deudas if m.fecha_vencimiento < hoy]
    if not deudas:
        return None

    alumno = deudas[0].alumno
    parametros = [alumno.acudiente_nombre, f"{alumno.nombres} {alumno.apellidos}"]
    if tipo == "bloqueo":
        parametros.append(str(len(deudas)))
    else:
        total = sum((_saldo(m) for m in deudas), Decimal(0))
        parametros += [_pesos(total), deudas[0].fecha_vencimiento.strftime("%d/%m/%Y")]
    return Aviso(tipo, alumno, deudas[-1], parametros, len(deudas))


def canales_disponibles(alumno: Alumno) -> list[str]:
    canales = []
    if whatsapp_activo() and alumno.acudiente_telefono:
        canales.append("whatsapp")
    if email_activo() and alumno.acudiente_email:
        canales.append("email")
    return canales


class ReminderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.mensualidad_repo = MensualidadRepository(db)
        self.log_repo = NotificationLogRepository(db)

    async def enviar(self, aviso: Aviso, forzar: bool = False) -> list[dict]:
        """Envía el aviso por los canales configurados. Sin `forzar`, omite los canales
        donde ya salió con éxito; los fallidos sí se reintentan."""
        resultados = []
        for canal in canales_disponibles(aviso.alumno):
            if not forzar and await self.log_repo.existe_exitoso(aviso.mensualidad.id, aviso.tipo, canal):
                continue

            error, wamid = None, None
            destinatario = (
                aviso.alumno.acudiente_telefono if canal == "whatsapp" else aviso.alumno.acudiente_email
            )
            try:
                if canal == "whatsapp":
                    wamid = await enviar_whatsapp(destinatario, PLANTILLAS[aviso.tipo], aviso.parametros)
                else:
                    await enviar_email(
                        destinatario,
                        f"Recordatorio de mensualidad - {aviso.parametros[1]}",
                        aviso.texto,
                    )
            except Exception as e:  # noqa: BLE001 - se registra el error, no debe interrumpir el job
                error = str(e)[:500]
                logger.warning(
                    f"[{canal.upper()}_FALLIDO] mensualidad_id={aviso.mensualidad.id} "
                    f"tipo={aviso.tipo} error={e}"
                )

            datos = {"exitoso": error is None, "detalle_error": error}
            await self.log_repo.create(
                {
                    "alumno_id": aviso.alumno.id,
                    "mensualidad_id": aviso.mensualidad.id,
                    "tipo": aviso.tipo,
                    "canal": canal,
                    "estado": "enviado" if error is None else "fallido",
                    "destinatario": destinatario,
                    "mensaje": aviso.texto,
                    "wamid": wamid,
                    **datos,
                }
            )
            # Se confirma uno por uno: si el proceso se corta, lo ya enviado no se repite.
            await self.db.commit()
            resultados.append({"canal": canal, **datos})
        return resultados

    async def enviar_recordatorios(self) -> dict:
        """Envío automático: solo 'próxima a vencer' y 'vencida'. El aviso de bloqueo
        nunca sale de aquí, lo envía el administrador desde la ficha del alumno."""
        config = await SchoolConfigRepository(self.db).get()
        hoy = date.today()
        limite = hoy + timedelta(days=config.dias_recordatorio_previo)

        por_alumno: dict[int, list[Mensualidad]] = {}
        for mensualidad in await self.mensualidad_repo.list_sin_pagar():
            if mensualidad.alumno.estado == "activo":
                por_alumno.setdefault(mensualidad.alumno_id, []).append(mensualidad)

        revisadas, enviados, fallidos = 0, 0, 0
        for sin_pagar in por_alumno.values():
            previo = construir_aviso("previo_vencimiento", sin_pagar, hoy)
            if previo and previo.mensualidad.fecha_vencimiento > limite:
                previo = None
            for aviso in (previo, construir_aviso("vencido", sin_pagar, hoy)):
                if aviso is None:
                    continue
                revisadas += 1
                for resultado in await self.enviar(aviso):
                    if resultado["exitoso"]:
                        enviados += 1
                    else:
                        fallidos += 1

        await self.db.commit()
        logger.info(f"[RECORDATORIOS] revisadas={revisadas} enviados={enviados} fallidos={fallidos}")
        return {"revisadas": revisadas, "enviados": enviados, "fallidos": fallidos}
