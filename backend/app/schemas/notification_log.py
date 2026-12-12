from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class NotificationLogResponse(BaseModel):
    id: int
    alumno_id: int
    alumno_nombre: str
    mensualidad_id: int
    tipo: str
    canal: str
    enviado_en: datetime
    exitoso: bool
    detalle_error: str | None
    estado: str
    destinatario: str
    mensaje: str

    model_config = {"from_attributes": True}


class NotificationLogListResponse(BaseModel):
    items: list[NotificationLogResponse]
    total: int
    page: int
    size: int
    pages: int


TipoAviso = Literal["previo_vencimiento", "vencido", "bloqueo"]


class AvisoPreview(BaseModel):
    tipo: TipoAviso
    disponible: bool
    mensaje: str | None
    advertencia: str | None
    ultimo_envio: datetime | None


class AvisosAlumnoResponse(BaseModel):
    telefono: str
    canales: list[str]
    avisos: list[AvisoPreview]


class EnviarAvisoRequest(BaseModel):
    tipo: TipoAviso


class EnvioCanalResult(BaseModel):
    canal: str
    exitoso: bool
    detalle_error: str | None


class EnviarRecordatoriosResult(BaseModel):
    revisadas: int
    enviados: int
    fallidos: int
