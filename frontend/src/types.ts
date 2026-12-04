export type Finding = { severity: string; title: string; detail: string }
export type ColumnProfile = {
  name: string; dtype: string; missing: number; missing_pct: number; unique: number;
  summary?: Record<string, number | null>; top_values?: { value: string; count: number }[]
}
export type ChartMeta = { name: string; title: string; description: string; filename: string }
export type Analysis = {
  rows: number; columns: number; numeric_columns: number; categorical_columns: number;
  duplicate_rows: number; missing_cells: number; memory_mb: number;
  columns_detail: ColumnProfile[]; findings: Finding[]; generated_at: string;
}
export type DatasetResult = { id: string; name: string; rows: number; columns: number; analysis: Analysis; charts: ChartMeta[] }
