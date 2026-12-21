import { Crown, Download, FileArchive, FileSpreadsheet, FileText, Lock } from 'lucide-react'
import type { Downloads, Entitlement } from '../types'

interface DownloadPanelProps {
  jobId: string
  downloads: Downloads
  entitlement: Entitlement | null
  onUpgrade: () => void
  onClaim: () => void
}

const FORMATS = [
  { id: 'csv', label: 'CSV limpio', icon: FileSpreadsheet, pro: false },
  { id: 'parquet', label: 'Parquet', icon: FileArchive, pro: true },
  { id: 'report', label: 'Informe de calidad', icon: FileText, pro: true },
  { id: 'bundle', label: 'Todo en un ZIP', icon: Download, pro: true },
]

export function DownloadPanel({
  jobId,
  downloads,
  entitlement,
  onUpgrade,
  onClaim,
}: DownloadPanelProps) {
  const isPaid = entitlement?.is_paid ?? false
  const remaining = downloads.downloads_remaining

  return (
    <div className="space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold">Descargar</h3>
          <p className="text-sm text-muted">
            {isPaid
              ? 'Plan Pro: descargas ilimitadas en todos los formatos.'
              : remaining !== null
                ? `Te quedan ${remaining} ${remaining === 1 ? 'descarga' : 'descargas'} gratuitas este mes.`
                : 'Plan gratuito.'}
          </p>
        </div>
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ${
            isPaid
              ? 'bg-brand-50 text-brand-700 ring-brand-200 dark:bg-brand-950/50 dark:text-brand-300 dark:ring-brand-900'
              : 'bg-[var(--surface)] text-muted ring-[var(--border-subtle)]'
          }`}
        >
          {isPaid ? 'PRO' : 'GRATUITO'}
        </span>
      </div>

      {!isPaid && downloads.downloads_limit !== null && (
        <div>
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Descargas usadas</span>
            <span>
              {downloads.downloads_used} / {downloads.downloads_limit}
            </span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-[var(--border-subtle)]">
            <div
              className="h-full rounded-full bg-brand-500 transition-all"
              style={{
                width: `${Math.min(
                  (downloads.downloads_used / Math.max(downloads.downloads_limit, 1)) * 100,
                  100,
                )}%`,
              }}
            />
          </div>
        </div>
      )}

      <div className="grid gap-2 sm:grid-cols-2">
        {FORMATS.map((format) => {
          const Icon = format.icon
          const allowed = downloads.formats.includes(format.id)
          const blocked = format.pro && !allowed
          const exhausted = !isPaid && remaining !== null && remaining <= 0

          if (blocked || exhausted) {
            return (
              <button
                key={format.id}
                type="button"
                onClick={onUpgrade}
                className="flex items-center justify-between gap-2 rounded-xl border border-dashed border-[var(--border-subtle)] px-3.5 py-3 text-left transition hover:border-brand-400 hover:bg-brand-50/40 dark:hover:bg-brand-950/20"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 text-muted" />
                  <span className="text-sm font-medium text-muted">{format.label}</span>
                </span>
                <span className="flex items-center gap-1 rounded-full bg-[var(--surface)] px-2 py-0.5 text-[11px] font-semibold text-muted ring-1 ring-[var(--border-subtle)]">
                  <Lock className="h-3 w-3" />
                  Pro
                </span>
              </button>
            )
          }

          return (
            <a
              key={format.id}
              href={`/api/jobs/${jobId}/download?fmt=${format.id}`}
              className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] px-3.5 py-3 transition hover:border-brand-500 hover:bg-brand-50/40 dark:hover:bg-brand-950/20"
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4 text-brand-600" />
                <span className="text-sm font-medium">{format.label}</span>
              </span>
              <Download className="h-4 w-4 text-muted" />
            </a>
          )
        })}
      </div>

      {!isPaid && (
        <button
          type="button"
          onClick={onUpgrade}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 focus:ring-offset-[var(--surface)]"
        >
          <Crown className="h-4 w-4" />
          Desbloquear descargas ilimitadas
        </button>
      )}

      {!isPaid && (
        <button
          type="button"
          onClick={onClaim}
          className="w-full text-center text-xs text-muted underline-offset-4 transition hover:text-[var(--text-strong)] hover:underline"
        >
          ¿Ya compraste? Vincula tu compra con este navegador
        </button>
      )}
    </div>
  )
}
