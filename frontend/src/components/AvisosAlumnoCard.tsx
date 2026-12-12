import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Send } from 'lucide-react'
import * as notificacionesApi from '../api/notificaciones'
import type { AvisoPreview, TipoNotificacion } from '../types'
import { Button } from './ui/Button'
import { Modal } from './ui/Modal'
import { getErrorMessage } from '../lib/errors'

const TITULO: Record<TipoNotificacion, string> = {
  previo_vencimiento: 'Próxima a vencer',
  vencido: 'Mensualidad vencida',
  bloqueo: 'Suspensión por mora',
}

export function AvisosAlumnoCard({ alumnoId }: { alumnoId: number }) {
  const queryClient = useQueryClient()
  const [seleccion, setSeleccion] = useState<AvisoPreview | null>(null)

  const { data } = useQuery({
    queryKey: ['avisos-alumno', alumnoId],
    queryFn: () => notificacionesApi.getAvisosAlumno(alumnoId),
  })

  const mutation = useMutation({
    mutationFn: (tipo: TipoNotificacion) => notificacionesApi.enviarAvisoAlumno(alumnoId, tipo),
    onSuccess: (resultados) => {
      queryClient.invalidateQueries({ queryKey: ['avisos-alumno', alumnoId] })
      queryClient.invalidateQueries({ queryKey: ['notificaciones'] })
      for (const r of resultados) {
        const canal = r.canal === 'email' ? 'Email' : 'WhatsApp'
        if (r.exitoso) toast.success(`${canal} enviado`)
        else toast.error(`${canal} falló: ${r.detalle_error}`)
      }
      setSeleccion(null)
    },
    onError: (err) => toast.error(getErrorMessage(err, 'Error al enviar el mensaje')),
  })

  if (!data) return null

  const sinCanales = data.canales.length === 0

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-500">Mensajes al acudiente</h2>
        <Link to={`/notificaciones?alumno_id=${alumnoId}`} className="text-xs text-green-700 hover:underline">
          Ver historial
        </Link>
      </div>
      {sinCanales && (
        <p className="mb-3 text-xs text-amber-600">
          No hay un canal de envío disponible: WhatsApp está sin configurar o el alumno no tiene contacto.
        </p>
      )}
      <ul className="space-y-3">
        {data.avisos.map((aviso) => (
          <li key={aviso.tipo} className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm">
              <div className="text-slate-800">{TITULO[aviso.tipo]}</div>
              <div className="text-xs text-slate-500">
                {aviso.ultimo_envio
                  ? `Último envío: ${new Date(aviso.ultimo_envio).toLocaleString('es-CO')}`
                  : aviso.disponible
                    ? 'Sin envíos'
                    : 'No aplica por ahora'}
              </div>
            </div>
            <Button
              variant="secondary"
              className="gap-2"
              disabled={!aviso.disponible}
              onClick={() => setSeleccion(aviso)}
            >
              <Send size={16} /> Enviar
            </Button>
          </li>
        ))}
      </ul>

      {seleccion && (
        <Modal title={TITULO[seleccion.tipo]} onClose={() => setSeleccion(null)}>
          <p className="mb-2 text-sm text-slate-500">Acudiente: {data.telefono}</p>
          <p className="whitespace-pre-line rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
            {seleccion.mensaje}
          </p>
          {seleccion.advertencia && <p className="mt-2 text-sm text-amber-600">{seleccion.advertencia}</p>}
          <div className="flex justify-end gap-2 pt-4">
            <Button type="button" variant="secondary" onClick={() => setSeleccion(null)}>
              Cancelar
            </Button>
            <Button onClick={() => mutation.mutate(seleccion.tipo)} disabled={sinCanales || mutation.isPending}>
              Enviar ahora
            </Button>
          </div>
        </Modal>
      )}
    </div>
  )
}
