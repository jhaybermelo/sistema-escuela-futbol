from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NotificationLog(Base):
    """Historial de mensajes: una fila por cada envío (o intento), nunca se sobrescribe."""

    __tablename__ = "notification_log"
    __table_args__ = (
        Index("ix_notification_log_mensualidad_tipo_canal", "mensualidad_id", "tipo", "canal"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    alumno_id: Mapped[int] = mapped_column(ForeignKey("alumnos.id"))
    mensualidad_id: Mapped[int] = mapped_column(ForeignKey("mensualidades.id"))
    tipo: Mapped[str] = mapped_column(String(30))  # previo_vencimiento|vencido|bloqueo
    canal: Mapped[str] = mapped_column(String(20))  # email|whatsapp
    enviado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    exitoso: Mapped[bool] = mapped_column(Boolean)
    detalle_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # enviado|entregado|leido|fallido. Entregado y leído solo llegan por el webhook de Meta.
    estado: Mapped[str] = mapped_column(String(20), default="enviado", server_default="enviado")
    destinatario: Mapped[str] = mapped_column(String(255), default="", server_default="")
    mensaje: Mapped[str] = mapped_column(Text, default="", server_default="")
    # ID del mensaje en WhatsApp, con el que el webhook identifica la fila.
    wamid: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    alumno = relationship("Alumno")
    mensualidad = relationship("Mensualidad")
