import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Send, Check, CheckCheck, X } from 'lucide-react'
import * as notificacionesApi from '../api/notificaciones'
import type { EstadoEnvio, NotificationLog, TipoNotificacion } from '../types'
import { Button } from '../components/ui/Button'
import { Modal } from '../components/ui/Modal'
import { Pagination } from '../components/ui/Pagination'
import { getErrorMessage } from '../lib/errors'

const TIPO_LABEL: Record<string, string> = {
  previo_vencimiento: 'Próximo a vencer',
  vencido: 'Vencido',
  bloqueo: 'Bloqueo por mora',
}

const CANAL_LABEL: Record<string, string> = {
  email: 'Email',
  whatsapp: 'WhatsApp',
  whatsapp_profesor: 'WhatsApp (profesor)',
}

const ESTADOS: Record<EstadoEnvio, { label: string; clase: string; Icono: typeof Check }> = {
  enviado: { label: 'Enviado', clase: 'text-slate-600', Icono: Check },
  entregado: { label: 'Entregado', clase: 'text-green-700', Icono: CheckCheck },
  leido: { label: 'Leído', clase: 'text-blue-600', Icono: CheckCheck },
  fallido: { label: 'Falló', clase: 'text-red-600', Icono: X },
}

const CLASE_FILTRO = 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm'

function Estado({ estado }: { estado: EstadoEnvio }) {
  const { label, clase, Icono } = ESTADOS[estado]
  return (
    <span className={`flex items-center gap-1 ${clase}`}>
      <Icono size={14} /> {label}
    </span>
  )
}

export default function NotificacionesLogPage() {
  const queryClient = useQueryClient()
  const [params, setParams] = useSearchParams()
  const [detalle, setDetalle] = useState<NotificationLog | null>(null)

  const page = Number(params.get('page') ?? 1)
  const search = params.get('search') ?? ''
  const tipo = (params.get('tipo') ?? '') as TipoNotificacion | ''
  const estado = (params.get('estado') ?? '') as EstadoEnvio | ''
  const alumnoId = Number(params.get('alumno_id')) || undefined

  function filtrar(clave: string, valor: string) {
    setParams(
      (actual) => {
        const nuevo = new URLSearchParams(actual)
        if (valor) nuevo.set(clave, valor)
        else nuevo.delete(clave)
        if (clave !== 'page') nuevo.delete('page')
        return nuevo
      },
      { replace: true },
    )
  }

  const { data, isLoading } = useQuery({
    queryKey: ['notificaciones', page, search, tipo, estado, alumnoId],
    queryFn: () =>
      notificacionesApi.getNotificaciones({
        page,
        size: 30,
        search: search || undefined,
        tipo: tipo || undefined,
        estado: estado || undefined,
        alumno_id: alumnoId,
      }),
    // El estado cambia solo cuando Meta avisa que se entregó o se leyó.
    refetchInterval: 30_000,
  })

  const enviarMutation = useMutation({
    mutationFn: notificacionesApi.enviarRecordatorios,
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ['notificaciones'] })
      toast.success(
        `${result.revisadas} revisadas, ${result.enviados} enviados, ${result.fallidos} fallidos`,
      )
    },
    onError: (err) => toast.error(getErrorMessage(err, 'Error al enviar recordatorios')),
  })

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-slate-800">Notificaciones</h1>
        <Button className="gap-2" onClick={() => {
            if (window.confirm('Se enviarán mensajes a todos los acudientes con recordatorios pendientes. ¿Continuar?')) {
              enviarMutation.mutate()
            }
          }} disabled={enviarMutation.isPending}>
          <Send size={16} /> Enviar recordatorios ahora
        </Button>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          className={CLASE_FILTRO}
          placeholder="Buscar alumno..."
          value={search}
          onChange={(e) => filtrar('search', e.target.value)}
        />
        <select className={CLASE_FILTRO} value={tipo} onChange={(e) => filtrar('tipo', e.target.value)}>
          <option value="">Todos los tipos</option>
          {Object.entries(TIPO_LABEL).map(([valor, label]) => (
            <option key={valor} value={valor}>
              {label}
            </option>
          ))}
        </select>
        <select className={CLASE_FILTRO} value={estado} onChange={(e) => filtrar('estado', e.target.value)}>
          <option value="">Todos los estados</option>
          {Object.entries(ESTADOS).map(([valor, { label }]) => (
            <option key={valor} value={valor}>
              {label}
            </option>
          ))}
        </select>
        {alumnoId && (
          <button className="text-sm text-green-700 hover:underline" onClick={() => filtrar('alumno_id', '')}>
            Ver todos los alumnos
          </button>
        )}
      </div>

      {isLoading ? (
        <p className="text-slate-500">Cargando...</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="responsive-table w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-4 py-3">Fecha</th>
                <th className="px-4 py-3">Alumno</th>
                <th className="px-4 py-3">Tipo</th>
                <th className="px-4 py-3">Canal</th>
                <th className="px-4 py-3">Estado</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {data?.items.map((n) => (
                <tr key={n.id} className="border-t border-slate-100">
                  <td className="px-4 py-3 text-slate-600" data-label="Fecha">{new Date(n.enviado_en).toLocaleString('es-CO')}</td>
                  <td className="px-4 py-3 text-slate-800" data-label="Alumno">{n.alumno_nombre}</td>
                  <td className="px-4 py-3 text-slate-600" data-label="Tipo">{TIPO_LABEL[n.tipo] ?? n.tipo}</td>
                  <td className="px-4 py-3 text-slate-600" data-label="Canal">{CANAL_LABEL[n.canal] ?? n.canal}</td>
                  <td className="px-4 py-3" data-label="Estado">
                    <Estado estado={n.estado} />
                  </td>
                  <td className="px-4 py-3 text-right" data-label="Acciones">
                    <button className="text-xs text-green-700 hover:underline" onClick={() => setDetalle(n)}>
                      Ver mensaje
                    </button>
                  </td>
                </tr>
              ))}
              {data?.items.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                    No hay mensajes que mostrar.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          {data && <Pagination page={data.page} pages={data.pages} onPageChange={(p) => filtrar('page', String(p))} />}
        </div>
      )}

      {detalle && (
        <Modal title={detalle.alumno_nombre} onClose={() => setDetalle(null)}>
          <div className="space-y-2 text-sm">
            <Estado estado={detalle.estado} />
            <p className="text-slate-500">
              {new Date(detalle.enviado_en).toLocaleString('es-CO')}
              {detalle.destinatario && ` · ${detalle.destinatario}`}
            </p>
            <p className="whitespace-pre-line rounded-lg bg-slate-50 p-3 text-slate-800">
              {detalle.mensaje || 'El texto de este envío no se guardó.'}
            </p>
            {detalle.detalle_error && <p className="break-words text-red-600">{detalle.detalle_error}</p>}
          </div>
        </Modal>
      )}
    </div>
  )
}
