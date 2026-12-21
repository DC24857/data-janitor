import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  Loader2,
  ShieldCheck,
  Sparkles,
  Table2,
  Wand2,
} from 'lucide-react'
import { ApiError, analyzeFile, cleanJob, confirmCheckout, getEntitlement } from './api'
import { ClaimDialog } from './components/ClaimDialog'
import { DataTable, buildFlagSet } from './components/DataTable'
import { DownloadPanel } from './components/DownloadPanel'
import { Dropzone } from './components/Dropzone'
import { IssuePanel } from './components/IssuePanel'
import { OptionsPanel } from './components/OptionsPanel'
import { PaywallDialog } from './components/PaywallDialog'
import type { CleanOptions, CleanResult, Entitlement, Job } from './types'

const DEFAULT_OPTIONS: CleanOptions = {
  null_strategy: 'fill',
  fill_value: null,
  keep_duplicates: 'first',
  dayfirst: true,
  trim_whitespace: true,
  empty_as_null: true,
  extra_date_formats: [],
}

const SUMMARY_LABELS: Record<string, string> = {
  rows_before: 'Filas originales',
  rows_after: 'Filas limpias',
  rows_removed: 'Filas eliminadas',
  nulls_removed: 'Vacíos resueltos',
  duplicates_removed: 'Duplicados eliminados',
  whitespace_fixed: 'Espacios corregidos',
  dates_parsed: 'Columnas de fecha interpretadas',
}

const PENDING_LABELS: Record<string, string> = {
  nulls_remaining: 'Vacíos sin resolver',
}

export default function App() {
  const [job, setJob] = useState<Job | null>(null)
  const [result, setResult] = useState<CleanResult | null>(null)
  const [options, setOptions] = useState<CleanOptions>(DEFAULT_OPTIONS)
  const [entitlement, setEntitlement] = useState<Entitlement | null>(null)
  const [uploading, setUploading] = useState(false)
  const [cleaning, setCleaning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'dirty' | 'clean'>('dirty')
  const [paywallOpen, setPaywallOpen] = useState(false)
  const [claimOpen, setClaimOpen] = useState(false)

  const refreshEntitlement = useCallback(async () => {
    try {
      setEntitlement(await getEntitlement())
    } catch {
      setEntitlement(null)
    }
  }, [])

  useEffect(() => {
    void refreshEntitlement()

    const params = new URLSearchParams(window.location.search)
    const sessionId = params.get('session_id')
    const status = params.get('checkout')
    if (sessionId && status === 'success') {
      confirmCheckout(sessionId)
        .then(() => refreshEntitlement())
        .catch(() => undefined)
        .finally(() => {
          window.history.replaceState({}, '', window.location.pathname)
        })
    }
  }, [refreshEntitlement])

  const handleFile = async (file: File) => {
    setUploading(true)
    setError(null)
    setResult(null)
    try {
      const analyzed = await analyzeFile(file)
      setJob(analyzed)
      setTab('dirty')
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'No se pudo analizar el archivo. Revisa que sea un CSV válido.',
      )
    } finally {
      setUploading(false)
    }
  }

  const handleClean = async () => {
    if (!job) return
    setCleaning(true)
    setError(null)
    try {
      const cleaned = await cleanJob(job.job_id, options)
      setResult(cleaned)
      setTab('clean')
      void refreshEntitlement()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'No se pudo limpiar el archivo. Inténtalo de nuevo.',
      )
    } finally {
      setCleaning(false)
    }
  }

  const flagged = useMemo(() => {
    if (!job) return undefined
    const cells = job.analysis.issues.flatMap((issue) => issue.cells)
    return buildFlagSet(cells)
  }, [job])

  const summaryEntries = useMemo(() => {
    if (!result) return []
    const entries = Object.entries(SUMMARY_LABELS)
      .filter(([key]) => typeof result.summary[key] === 'number')
      .map(([key, label]) => ({
        label,
        value: result.summary[key] as number,
        highlight:
          key === 'rows_removed' ||
          key === 'nulls_removed' ||
          key === 'duplicates_removed' ||
          key === 'whitespace_fixed',
      }))

    // Only point out what could not be fixed, so the summary never hides it.
    for (const [key, label] of Object.entries(PENDING_LABELS)) {
      const value = result.summary[key]
      if (typeof value === 'number' && value > 0) {
        entries.push({ label, value, highlight: false })
      }
    }
    return entries
  }, [result])

  return (
    <div className="min-h-full">
      <header className="border-b border-[var(--border-subtle)] bg-[var(--surface-raised)]/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
              <Wand2 className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold leading-tight">Data Janitor</p>
              <p className="text-xs text-muted">Limpia tus datos en segundos</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {entitlement?.is_paid ? (
              <span className="rounded-full bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700 ring-1 ring-brand-200 dark:bg-brand-950/50 dark:text-brand-300 dark:ring-brand-900">
                Plan Pro
              </span>
            ) : (
              <button
                type="button"
                onClick={() => setPaywallOpen(true)}
                className="flex items-center gap-1.5 rounded-xl bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-700"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Hazte Pro
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-10">
        <section className="mb-10 text-center">
          <h1 className="mx-auto max-w-2xl text-4xl font-bold tracking-tight sm:text-5xl">
            Arrastra tu CSV sucio.
            <span className="block bg-gradient-to-r from-brand-600 to-brand-400 bg-clip-text text-transparent">
              Nosotros encontramos los errores.
            </span>
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-base text-muted">
            Detecta valores vacíos, duplicados, fechas con formatos mezclados y espacios
            sobrantes. Previsualiza los cambios y descarga el archivo limpio.
          </p>
        </section>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="space-y-6">
            <Dropzone
              onFile={handleFile}
              busy={uploading}
              filename={job?.filename ?? null}
            />

            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:ring-rose-900">
                {error}
              </p>
            )}

            {job && (
              <div className="animate-rise space-y-6">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <StatCard label="Filas" value={job.analysis.row_count} />
                  <StatCard label="Columnas" value={job.analysis.column_count} />
                  <StatCard
                    label="Problemas"
                    value={job.analysis.total_issues}
                    tone={job.analysis.total_issues > 0 ? 'warn' : 'ok'}
                  />
                  <StatCard
                    label="Vacíos"
                    value={job.analysis.column_types.reduce(
                      (total, column) => total + column.nulls,
                      0,
                    )}
                  />
                </div>

                <section>
                  <div className="mb-3 flex items-center justify-between gap-3">
                    <h2 className="text-lg font-semibold">Problemas detectados</h2>
                  </div>
                  <IssuePanel
                    issues={job.analysis.issues}
                    total={job.analysis.total_issues}
                  />
                </section>

                <section>
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                    <h2 className="text-lg font-semibold">Vista previa</h2>
                    <div className="flex rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-1">
                      <button
                        type="button"
                        onClick={() => setTab('dirty')}
                        className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                          tab === 'dirty'
                            ? 'bg-brand-600 text-white'
                            : 'text-muted hover:text-[var(--text-strong)]'
                        }`}
                      >
                        <Table2 className="h-4 w-4" />
                        Original
                      </button>
                      <button
                        type="button"
                        onClick={() => setTab('clean')}
                        disabled={!result}
                        className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                          tab === 'clean'
                            ? 'bg-brand-600 text-white'
                            : 'text-muted hover:text-[var(--text-strong)]'
                        }`}
                      >
                        <CheckCircle2 className="h-4 w-4" />
                        Limpio
                      </button>
                    </div>
                  </div>

                  {tab === 'dirty' ? (
                    <DataTable
                      preview={job.analysis.preview}
                      flagged={flagged}
                    />
                  ) : (
                    <DataTable
                      preview={result?.preview ?? { columns: [], rows: [] }}
                      emptyMessage="Limpia el archivo para ver el resultado."
                    />
                  )}
                  <p className="mt-2 text-xs text-muted">
                    Las celdas marcadas en rojo son las que tienen problemas.
                  </p>
                </section>
              </div>
            )}
          </div>

          <aside className="space-y-6 lg:sticky lg:top-6 lg:self-start">
            <OptionsPanel options={options} onChange={setOptions} disabled={!job} />

            <button
              type="button"
              onClick={handleClean}
              disabled={!job || cleaning}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 focus:ring-offset-[var(--surface)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {cleaning ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Wand2 className="h-4 w-4" />
              )}
              {cleaning ? 'Limpiando…' : 'Limpiar archivo'}
            </button>

            {result && (
              <>
                <div className="animate-rise rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-5">
                  <h3 className="font-semibold">Resultado</h3>
                  <dl className="mt-3 space-y-2">
                    {summaryEntries.map((entry) => (
                      <div
                        key={entry.label}
                        className="flex items-center justify-between gap-3 text-sm"
                      >
                        <dt className="text-muted">{entry.label}</dt>
                        <dd
                          className={`font-semibold tabular-nums ${
                            entry.highlight && entry.value > 0
                              ? 'text-brand-600'
                              : ''
                          }`}
                        >
                          {entry.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>

                <DownloadPanel
                  jobId={job!.job_id}
                  downloads={result.downloads}
                  entitlement={entitlement}
                  onUpgrade={() => setPaywallOpen(true)}
                  onClaim={() => setClaimOpen(true)}
                />
              </>
            )}

            {!job && (
              <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-5">
                <h3 className="flex items-center gap-2 font-semibold">
                  <ShieldCheck className="h-4 w-4 text-brand-600" />
                  Tus datos
                </h3>
                <ul className="mt-3 space-y-2 text-sm text-muted">
                  <li className="flex items-start gap-2">
                    <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    Los archivos se borran automáticamente a las 24 horas.
                  </li>
                  <li className="flex items-start gap-2">
                    <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    No entrenar ningún modelo con tus datos.
                  </li>
                  <li className="flex items-start gap-2">
                    <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    3 descargas gratuitas al mes, sin tarjeta.
                  </li>
                </ul>
              </div>
            )}
          </aside>
        </div>
      </main>

      <footer className="border-t border-[var(--border-subtle)] py-8">
        <p className="text-center text-xs text-muted">
          Data Janitor · Limpieza de datos con Polars · Pagos gestionados por Stripe
        </p>
      </footer>

      <PaywallDialog
        open={paywallOpen}
        onClose={() => setPaywallOpen(false)}
      />

      <ClaimDialog
        open={claimOpen}
        onClose={() => setClaimOpen(false)}
        onClaimed={() => void refreshEntitlement()}
      />
    </div>
  )
}

function StatCard({
  label,
  value,
  tone = 'default',
}: {
  label: string
  value: number
  tone?: 'default' | 'warn' | 'ok'
}) {
  const toneClass =
    tone === 'warn'
      ? 'text-amber-600'
      : tone === 'ok'
        ? 'text-emerald-600'
        : 'text-[var(--text-strong)]'

  return (
    <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] px-4 py-3">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className={`mt-1 text-2xl font-bold tabular-nums ${toneClass}`}>{value}</p>
    </div>
  )
}
