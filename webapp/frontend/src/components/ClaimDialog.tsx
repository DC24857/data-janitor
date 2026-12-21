import { useState } from 'react'
import { Link2, Loader2, X } from 'lucide-react'
import { ApiError, claimPurchase } from '../api'

interface ClaimDialogProps {
  open: boolean
  onClose: () => void
  onClaimed: () => void
}

export function ClaimDialog({ open, onClose, onClaimed }: ClaimDialogProps) {
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  if (!open) return null

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await claimPurchase(email)
      setDone(true)
      onClaimed()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'No se pudo vincular la compra. Inténtalo de nuevo.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
      <div className="animate-rise w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold">
              <Link2 className="h-5 w-5 text-brand-600" />
              Vincular mi compra
            </h2>
            <p className="mt-1 text-sm text-muted">
              Escribe el correo con el que pagaste y activaremos el plan Pro en este
              navegador.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-muted transition hover:bg-[var(--surface)] hover:text-[var(--text-strong)]"
            aria-label="Cerrar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {done ? (
          <p className="mt-5 rounded-xl bg-emerald-50 px-3.5 py-3 text-sm text-emerald-700 ring-1 ring-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:ring-emerald-900">
            ¡Listo! Tu plan Pro ya está activo en este navegador.
          </p>
        ) : (
          <>
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="tu@empresa.com"
              className="mt-5 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--surface)] px-3.5 py-3 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            />
            {error && (
              <p className="mt-3 rounded-xl bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:ring-rose-900">
                {error}
              </p>
            )}
            <button
              type="button"
              onClick={submit}
              disabled={busy || email.length < 3}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              Vincular compra
            </button>
          </>
        )}
      </div>
    </div>
  )
}
