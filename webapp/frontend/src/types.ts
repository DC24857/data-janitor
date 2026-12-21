export type Severity = 'error' | 'warning' | 'info'

export interface Cell {
  row: number
  column: string
}

export interface Issue {
  code: string
  severity: Severity
  title: string
  description: string
  count: number
  column: string | null
  examples: unknown[]
  rows_affected: number
  cells: Cell[]
}

export interface ColumnType {
  name: string
  dtype: string
  nulls: number
  null_percentage: number
  unique: number
}

export interface TablePreview {
  columns: string[]
  rows: (string | number | boolean | null)[][]
}

export interface Analysis {
  filename: string
  row_count: number
  column_count: number
  total_issues: number
  issues: Issue[]
  preview: TablePreview
  column_types: ColumnType[]
}

export interface Job {
  job_id: string
  filename: string
  analysis: Analysis
  cleaned: boolean
  summary: Record<string, unknown>
}

export interface CleanOptions {
  null_strategy: 'drop' | 'fill' | 'interpolate'
  fill_value: string | null
  keep_duplicates: 'first' | 'last' | 'any' | 'none'
  dayfirst: boolean
  trim_whitespace: boolean
  empty_as_null: boolean
  extra_date_formats: string[]
}

export interface Downloads {
  available: boolean
  downloads_used: number
  downloads_limit: number | null
  downloads_remaining: number | null
  formats: string[]
  blocked_reason: string | null
}

export interface CleanResult {
  job_id: string
  summary: Record<string, unknown>
  issues: Issue[]
  preview: TablePreview
  downloads: Downloads
}

export interface Entitlement {
  plan: string
  status: string
  is_paid: boolean
  email: string | null
  downloads_used: number
  downloads_limit: number | null
  downloads_remaining: number | null
  formats: string[]
  expires_at: string | null
}
