from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.alumno import Alumno
from app.models.notification_log import NotificationLog


class NotificationLogRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def existe_exitoso(self, mensualidad_id: int, tipo: str, canal: str) -> bool:
        stmt = select(NotificationLog.id).where(
            NotificationLog.mensualidad_id == mensualidad_id,
            NotificationLog.tipo == tipo,
            NotificationLog.canal == canal,
            NotificationLog.exitoso.is_(True),
        )
        return (await self.db.execute(stmt.limit(1))).first() is not None

    async def get_by_wamid(self, wamid: str) -> NotificationLog | None:
        result = await self.db.execute(select(NotificationLog).where(NotificationLog.wamid == wamid))
        return result.scalar_one_or_none()

    async def ultimo_envio(self, alumno_id: int, tipo: str) -> datetime | None:
        stmt = select(func.max(NotificationLog.enviado_en)).where(
            NotificationLog.alumno_id == alumno_id,
            NotificationLog.tipo == tipo,
            NotificationLog.exitoso.is_(True),
        )
        return (await self.db.execute(stmt)).scalar_one()

    async def list(
        self,
        page: int = 1,
        size: int = 20,
        alumno_id: int | None = None,
        tipo: str | None = None,
        canal: str | None = None,
        estado: str | None = None,
        search: str | None = None,
    ) -> tuple[list[NotificationLog], int]:
        conditions = []
        if alumno_id:
            conditions.append(NotificationLog.alumno_id == alumno_id)
        if tipo:
            conditions.append(NotificationLog.tipo == tipo)
        if canal:
            conditions.append(NotificationLog.canal == canal)
        if estado:
            conditions.append(NotificationLog.estado == estado)
        if search:
            nombre = Alumno.nombres + " " + Alumno.apellidos
            conditions.append(NotificationLog.alumno.has(nombre.ilike(f"%{search}%")))

        count_stmt = select(func.count()).select_from(NotificationLog)
        list_stmt = select(NotificationLog).options(selectinload(NotificationLog.alumno))
        for cond in conditions:
            count_stmt = count_stmt.where(cond)
            list_stmt = list_stmt.where(cond)

        total = (await self.db.execute(count_stmt)).scalar_one()
        list_stmt = list_stmt.order_by(NotificationLog.enviado_en.desc()).offset((page - 1) * size).limit(size)
        items = (await self.db.execute(list_stmt)).scalars().all()
        return list(items), total

    async def create(self, data: dict) -> NotificationLog:
        registro = NotificationLog(**data)
        self.db.add(registro)
        await self.db.flush()
        return registro
