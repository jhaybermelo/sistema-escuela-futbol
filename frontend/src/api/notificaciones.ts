import { api } from './client'
import type { AvisosAlumno, CanalNotificacion, EstadoEnvio, ListResponse, NotificationLog, TipoNotificacion } from '../types'

export async function getNotificaciones(params: {
  page?: number
  size?: number
  tipo?: TipoNotificacion
  canal?: CanalNotificacion
  estado?: EstadoEnvio
  search?: string
  alumno_id?: number
}) {
  const { data } = await api.get<ListResponse<NotificationLog>>('/notificaciones', { params })
  return data
}

export async function enviarRecordatorios() {
  const { data } = await api.post<{ revisadas: number; enviados: number; fallidos: number }>(
    '/notificaciones/enviar-recordatorios',
  )
  return data
}

export async function getAvisosAlumno(alumnoId: number) {
  const { data } = await api.get<AvisosAlumno>(`/notificaciones/alumnos/${alumnoId}`)
  return data
}

export async function enviarAvisoAlumno(alumnoId: number, tipo: TipoNotificacion) {
  const { data } = await api.post<
    { canal: CanalNotificacion; exitoso: boolean; detalle_error: string | null }[]
  >(`/notificaciones/alumnos/${alumnoId}/enviar`, { tipo })
  return data
}
