import { AlertTriangle, Bug, CalendarClock, Info, ScanLine } from 'lucide-react'
import type { Issue } from '../types'

interface IssuePanelProps {
  issues: Issue[]
  total: number
}

const SEVERITY_STYLES: Record<
  Issue['severity'],
  { chip: string; icon: typeof Bug; label: string }
> = {
  error: {
    chip: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:ring-rose-900',
    icon: Bug,
    label: 'Error',
  },
  warning: {
    chip: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:ring-amber-900',
    icon: AlertTriangle,
    label: 'Aviso',
  },
  info: {
    chip: 'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-950/50 dark:text-sky-300 dark:ring-sky-900',
    icon: Info,
    label: 'Info',
  },
}

const CODE_ICONS: Record<string, typeof Bug> = {
  nulls: ScanLine,
  empty_strings: ScanLine,
  whitespace: ScanLine,
  duplicates: AlertTriangle,
  mixed_dates: CalendarClock,
  type_mismatch: Info,
}

export function IssuePanel({ issues, total }: IssuePanelProps) {
  if (issues.length === 0) {
    return (
      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-8 text-center">
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
          <ScanLine className="h-6 w-6" />
        </div>
        <p className="font-semibold">No encontramos problemas</p>
        <p className="mt-1 text-sm text-muted">
          Tus datos se ven limpios. Ya puedes descargarlos.
        </p>
      </div>
    )
  }

  const errors = issues.filter((issue) => issue.severity === 'error').length
  const warnings = issues.filter((issue) => issue.severity === 'warning').length

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded-full bg-[var(--surface-raised)] px-3 py-1 font-medium ring-1 ring-[var(--border-subtle)]">
          {total} {total === 1 ? 'problema' : 'problemas'}
        </span>
        {errors > 0 && (
          <span className="rounded-full bg-rose-50 px-3 py-1 font-medium text-rose-700 ring-1 ring-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:ring-rose-900">
            {errors} {errors === 1 ? 'error' : 'errores'}
          </span>
        )}
        {warnings > 0 && (
          <span className="rounded-full bg-amber-50 px-3 py-1 font-medium text-amber-700 ring-1 ring-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:ring-amber-900">
            {warnings} {warnings === 1 ? 'aviso' : 'avisos'}
          </span>
        )}
      </div>

      <ul className="space-y-2.5">
        {issues.map((issue, index) => {
          const style = SEVERITY_STYLES[issue.severity]
          const Icon = CODE_ICONS[issue.code] ?? style.icon
          return (
            <li
              key={`${issue.code}-${issue.column ?? 'all'}-${index}`}
              className="animate-rise rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-4"
            >
              <div className="flex items-start gap-3">
                <div className={`mt-0.5 rounded-xl p-2 ring-1 ${style.chip}`}>
                  <Icon className="h-4 w-4" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold">{issue.title}</p>
                    {issue.column && (
                      <code className="rounded-md bg-[var(--surface)] px-1.5 py-0.5 text-xs text-muted ring-1 ring-[var(--border-subtle)]">
                        {issue.column}
                      </code>
                    )}
                  </div>
                  <p className="mt-1 text-sm leading-relaxed text-muted">
                    {issue.description}
                  </p>

                  {issue.examples.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {issue.examples.slice(0, 4).map((example, exampleIndex) => (
                        <code
                          key={exampleIndex}
                          className="max-w-[16rem] truncate rounded-md bg-[var(--surface)] px-2 py-0.5 text-xs text-muted ring-1 ring-[var(--border-subtle)]"
                        >
                          {String(example)}
                        </code>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
