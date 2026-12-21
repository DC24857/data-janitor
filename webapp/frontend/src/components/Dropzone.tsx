import { useCallback, useRef, useState } from 'react'
import { FileSpreadsheet, Upload, X } from 'lucide-react'

interface DropzoneProps {
  onFile: (file: File) => void
  busy: boolean
  filename: string | null
}

const ACCEPTED = '.csv,.xlsx,.xls'

export function Dropzone({ onFile, busy, filename }: DropzoneProps) {
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const handleFiles = useCallback(
    (files: FileList | null) => {
      const file = files?.[0]
      if (file) onFile(file)
    },
    [onFile],
  )

  return (
    <div className="w-full">
      <div
        onDragOver={(event) => {
          event.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault()
          setDragging(false)
          handleFiles(event.dataTransfer.files)
        }}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') inputRef.current?.click()
        }}
        className={`group relative flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-all duration-200 ${
          dragging
            ? 'border-brand-500 bg-brand-50/70 scale-[1.01] dark:bg-brand-950/30'
            : 'border-[var(--border-subtle)] bg-[var(--surface-raised)] hover:border-brand-400'
        } ${busy ? 'pointer-events-none opacity-70' : ''}`}
      >
        {busy && (
          <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-2xl">
            <div className="animate-sweep h-full w-1/3 bg-gradient-to-r from-transparent via-brand-500/15 to-transparent" />
          </div>
        )}

        <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-100 text-brand-700 transition-transform duration-200 group-hover:scale-105 dark:bg-brand-950 dark:text-brand-300">
          {busy ? (
            <FileSpreadsheet className="h-7 w-7 animate-pulse" />
          ) : (
            <Upload className="h-7 w-7" />
          )}
        </div>

        <div className="space-y-1">
          <p className="text-base font-semibold">
            {busy ? 'Analizando tu archivo…' : 'Arrastra aquí tu CSV sucio'}
          </p>
          <p className="text-sm text-muted">
            o haz clic para buscarlo · CSV, XLSX y XLS hasta 25 MB
          </p>
        </div>

        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED}
          className="hidden"
          onChange={(event) => {
            handleFiles(event.target.files)
            event.target.value = ''
          }}
        />
      </div>

      {filename && !busy && (
        <div className="mt-3 flex items-center justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] px-4 py-2.5 text-sm">
          <span className="flex min-w-0 items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 shrink-0 text-brand-600" />
            <span className="truncate font-medium">{filename}</span>
          </span>
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-muted transition hover:bg-[var(--border-subtle)] hover:text-[var(--text-strong)]"
          >
            <X className="h-3.5 w-3.5" />
            Cambiar
          </button>
        </div>
      )}
    </div>
  )
}
