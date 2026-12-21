import type { Cell, TablePreview } from '../types'

interface DataTableProps {
  preview: TablePreview
  flagged?: Set<string>
  emptyMessage?: string
}

function cellKey(row: number, column: string): string {
  return `${row}::${column}`
}

export function buildFlagSet(cells: Cell[]): Set<string> {
  const flagged = new Set<string>()
  for (const cell of cells) flagged.add(cellKey(cell.row, cell.column))
  return flagged
}

export function DataTable({ preview, flagged, emptyMessage }: DataTableProps) {
  if (preview.rows.length === 0) {
    return (
      <p className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)] p-8 text-center text-sm text-muted">
        {emptyMessage ?? 'No hay filas para mostrar.'}
      </p>
    )
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-raised)]">
      <div className="max-h-[26rem] overflow-auto">
        <table className="w-full border-collapse text-sm">
          <thead className="sticky top-0 z-10 bg-[var(--surface)]/95 backdrop-blur">
            <tr>
              <th className="w-12 border-b border-[var(--border-subtle)] px-3 py-2.5 text-left text-xs font-medium text-muted">
                #
              </th>
              {preview.columns.map((column) => (
                <th
                  key={column}
                  className="whitespace-nowrap border-b border-[var(--border-subtle)] px-3 py-2.5 text-left text-xs font-semibold"
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.rows.map((row, rowIndex) => (
              <tr
                key={rowIndex}
                className="border-b border-[var(--border-subtle)]/60 last:border-0 hover:bg-[var(--surface)]/60"
              >
                <td className="px-3 py-2 text-xs text-muted tabular-nums">
                  {rowIndex + 1}
                </td>
                {row.map((value, columnIndex) => {
                  const column = preview.columns[columnIndex] ?? ''
                  const isFlagged = flagged?.has(cellKey(rowIndex, column))
                  return (
                    <td
                      key={columnIndex}
                      className={`max-w-[18rem] truncate px-3 py-2 ${
                        isFlagged
                          ? 'bg-rose-50/70 text-rose-900 dark:bg-rose-950/40 dark:text-rose-200'
                          : ''
                      }`}
                      title={value === null ? 'Vacío' : String(value)}
                    >
                      {value === null || value === undefined ? (
                        <span className="italic text-muted">vacío</span>
                      ) : (
                        String(value)
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
