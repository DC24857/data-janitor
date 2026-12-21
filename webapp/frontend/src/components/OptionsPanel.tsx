import type { CleanOptions } from '../types'

interface OptionsPanelProps {
  options: CleanOptions
  onChange: (options: CleanOptions) => void
  disabled: boolean
}

const NULL_STRATEGIES: { value: CleanOptions['null_strategy']; label: string; hint: string }[] = [
  { value: 'fill', label: 'Rellenar', hint: 'Sustituye cada vacío por un valor' },
  { value: 'drop', label: 'Eliminar filas', hint: 'Descarta las filas con algún vacío' },
  { value: 'interpolate', label: 'Interpolar', hint: 'Estima los vacíos en columnas numéricas' },
]

const DUPLICATE_OPTIONS: { value: CleanOptions['keep_duplicates']; label: string }[] = [
  { value: 'first', label: 'Conservar la primera' },
  { value: 'last', label: 'Conservar la última' },
  { value: 'none', label: 'Eliminar todas' },
]

export function OptionsPanel({ options, onChange, disabled }: OptionsPanelProps) {
  const update = <K extends keyof CleanOptions>(
    key: K,
    value: CleanOptions[K],
  ) => onChange({ ...options, [key]: value })

  return (
    <div className="space-y-5 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-5">
      <div>
        <h3 className="font-semibold">Cómo limpiar</h3>
        <p className="text-sm text-muted">Ajusta las reglas y vuelve a limpiar cuando quieras.</p>
      </div>

      <fieldset disabled={disabled} className="space-y-2.5">
        <legend className="mb-2 text-sm font-medium">Valores vacíos</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {NULL_STRATEGIES.map((strategy) => (
            <button
              key={strategy.value}
              type="button"
              onClick={() => update('null_strategy', strategy.value)}
              className={`rounded-xl border px-3 py-2.5 text-left transition ${
                options.null_strategy === strategy.value
                  ? 'border-brand-500 bg-brand-50 ring-1 ring-brand-500 dark:bg-brand-950/40'
                  : 'border-[var(--border-subtle)] hover:border-brand-300'
              }`}
            >
              <span className="block text-sm font-medium">{strategy.label}</span>
              <span className="mt-0.5 block text-xs text-muted">{strategy.hint}</span>
            </button>
          ))}
        </div>
        {options.null_strategy === 'fill' && (
          <div className="mt-2">
            <input
              type="text"
              value={options.fill_value ?? ''}
              onChange={(event) => update('fill_value', event.target.value)}
              placeholder="Valor para rellenar (por ejemplo: Desconocido)"
              className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--surface)] px-3 py-2 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            />
            <p className="mt-1.5 text-xs text-muted">
              Los textos vacíos se rellenan con «Sin dato» y los números con 0. Las
              fechas sin valor se quedan como están: no se pueden inventar.
            </p>
          </div>
        )}
      </fieldset>

      <fieldset disabled={disabled} className="space-y-2.5">
        <legend className="mb-2 text-sm font-medium">Filas duplicadas</legend>
        <div className="flex flex-wrap gap-2">
          {DUPLICATE_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => update('keep_duplicates', option.value)}
              className={`rounded-xl border px-3 py-2 text-sm transition ${
                options.keep_duplicates === option.value
                  ? 'border-brand-500 bg-brand-50 font-medium ring-1 ring-brand-500 dark:bg-brand-950/40'
                  : 'border-[var(--border-subtle)] hover:border-brand-300'
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset disabled={disabled} className="space-y-2.5">
        <legend className="mb-2 text-sm font-medium">Fechas</legend>
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-[var(--border-subtle)] px-3 py-2.5">
          <input
            type="checkbox"
            checked={options.dayfirst}
            onChange={(event) => update('dayfirst', event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-[var(--border-subtle)] accent-[var(--color-brand-600)]"
          />
          <span>
            <span className="block text-sm font-medium">Interpretar como día/mes/año</span>
            <span className="block text-xs text-muted">
              Para fechas ambiguas como 03/04/2024.
            </span>
          </span>
        </label>
      </fieldset>

      <fieldset disabled={disabled} className="space-y-2.5">
        <legend className="mb-2 text-sm font-medium">Normalización</legend>
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-[var(--border-subtle)] px-3 py-2.5">
          <input
            type="checkbox"
            checked={options.trim_whitespace}
            onChange={(event) => update('trim_whitespace', event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-[var(--border-subtle)] accent-[var(--color-brand-600)]"
          />
          <span>
            <span className="block text-sm font-medium">Quitar espacios sobrantes</span>
            <span className="block text-xs text-muted">
              Recorta espacios al inicio y al final de cada texto.
            </span>
          </span>
        </label>
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-[var(--border-subtle)] px-3 py-2.5">
          <input
            type="checkbox"
            checked={options.empty_as_null}
            onChange={(event) => update('empty_as_null', event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-[var(--border-subtle)] accent-[var(--color-brand-600)]"
          />
          <span>
            <span className="block text-sm font-medium">Convertir textos vacíos en nulos</span>
            <span className="block text-xs text-muted">
              Un espacio en blanco deja de contar como dato válido.
            </span>
          </span>
        </label>
      </fieldset>
    </div>
  )
}
