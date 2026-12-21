import { useState } from 'react'
import { Check, CreditCard, Loader2, Sparkles, X, Zap } from 'lucide-react'
import { ApiError, createCheckout } from '../api'

interface PaywallDialogProps {
  open: boolean
  onClose: () => void
}

const PLANS = [
  {
    id: 'lifetime' as const,
    name: 'Acceso de por vida',
    price: '29 €',
    cadence: 'pago único',
    highlight: true,
    features: [
      'Descargas ilimitadas',
      'CSV, Parquet y ZIP',
      'Informe de calidad en Markdown',
      'Sin límites de tamaño por archivo',
    ],
  },
  {
    id: 'monthly' as const,
    name: 'Plan mensual',
    price: '9 €',
    cadence: 'al mes',
    highlight: false,
    features: [
      'Descargas ilimitadas',
      'CSV, Parquet y ZIP',
      'Informe de calidad en Markdown',
      'Cancela cuando quieras',
    ],
  },
]

export function PaywallDialog({ open, onClose }: PaywallDialogProps) {
  const [email, setEmail] = useState('')
  const [plan, setPlan] = useState<'lifetime' | 'monthly'>('lifetime')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  const startCheckout = async () => {
    setBusy(true)
    setError(null)
    try {
      const checkout = await createCheckout(email, plan)
      window.location.href = checkout.url
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'No se pudo abrir el pago. Inténtalo de nuevo.',
      )
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/60 p-0 backdrop-blur-sm sm:items-center sm:p-6">
      <div className="animate-rise max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-t-3xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-6 shadow-2xl sm:rounded-3xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 ring-1 ring-brand-200 dark:bg-brand-950/50 dark:text-brand-300 dark:ring-brand-900">
              <Sparkles className="h-3.5 w-3.5" />
              Data Janitor Pro
            </div>
            <h2 className="text-2xl font-bold tracking-tight">
              Descargas sin límites
            </h2>
            <p className="mt-1 max-w-lg text-sm text-muted">
              Ya puedes limpiar y previsualizar tus archivos gratis. Con Pro descargas
              cuanto quieras, en todos los formatos y sincupo mensual.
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

        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          {PLANS.map((option) => (
            <button
              key={option.id}
              type="button"
              onClick={() => setPlan(option.id)}
              className={`relative rounded-2xl border p-5 text-left transition ${
                plan === option.id
                  ? 'border-brand-500 bg-brand-50/60 ring-2 ring-brand-500/30 dark:bg-brand-950/30'
                  : 'border-[var(--border-subtle)] hover:border-brand-300'
              }`}
            >
              {option.highlight && (
                <span className="absolute -top-2.5 right-4 rounded-full bg-brand-600 px-2.5 py-1 text-[11px] font-bold text-white">
                  MÁS POPULAR
                </span>
              )}
              <p className="font-semibold">{option.name}</p>
              <p className="mt-2 flex items-baseline gap-1.5">
                <span className="text-3xl font-bold tracking-tight">{option.price}</span>
                <span className="text-sm text-muted">{option.cadence}</span>
              </p>
              <ul className="mt-4 space-y-2">
                {option.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-2 text-sm">
                    <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                    <span className="text-muted">{feature}</span>
                  </li>
                ))}
              </ul>
            </button>
          ))}
        </div>

        <div className="mt-6">
          <label
            htmlFor="checkout-email"
            className="mb-1.5 block text-sm font-medium"
          >
            Correo electrónico
          </label>
          <input
            id="checkout-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="tu@empresa.com"
            className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--surface)] px-3.5 py-3 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
          />
          <p className="mt-1.5 text-xs text-muted">
            Lo usamos para enviarte el recibo y vincular la compra a tu navegador.
          </p>
        </div>

        {error && (
          <p className="mt-4 rounded-xl bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:ring-rose-900">
            {error}
          </p>
        )}

        <button
          type="button"
          onClick={startCheckout}
          disabled={busy || email.length < 3}
          className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 focus:ring-offset-[var(--surface-raised)] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <CreditCard className="h-4 w-4" />
          )}
          {busy ? 'Abriendo el pago…' : 'Pagar y desbloquear'}
        </button>

        <p className="mt-3 flex items-center justify-center gap-1.5 text-xs text-muted">
          <Zap className="h-3.5 w-3.5" />
          Pago seguro gestionado por Stripe · Acceso inmediato
        </p>
      </div>
    </div>
  )
}
