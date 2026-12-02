import api from './api'
import type { FixedAsset, FixedAssetListResponse, AssetFilters, AcquisitionDisposal, SummaryMonthly, SummaryByGroup } from '../types'

// Assets
export const fetchAssets = async (filters: AssetFilters = {}): Promise<FixedAssetListResponse> => {
  const { data } = await api.get('/assets', { params: filters })
  return data
}

export const fetchAsset = async (key: string, year_ref?: number): Promise<FixedAsset> => {
  const { data } = await api.get(`/assets/${key}`, { params: year_ref ? { year_ref } : {} })
  return data
}

export const createAsset = async (payload: Partial<FixedAsset>): Promise<FixedAsset> => {
  const { data } = await api.post('/assets', payload)
  return data
}

export const updateAsset = async (
  key: string,
  payload: Partial<FixedAsset>,
  year_ref?: number,
): Promise<FixedAsset> => {
  const { data } = await api.put(`/assets/${key}`, payload, {
    params: year_ref ? { year_ref } : {},
  })
  return data
}

export const deleteAsset = async (id: number): Promise<void> => {
  await api.delete(`/assets/${id}`)
}

/** Distinct values used by the asset form controls. */
export const fetchAssetMeta = async (year_ref?: number) => {
  const { data } = await api.get('/assets/meta', { params: year_ref ? { year_ref } : {} })
  return data as {
    groups: string[]
    categories: string[]
    sites: string[]
    jobs: string[]
    years: number[]
  }
}

/** Previous and next asset in the same fiscal year. */
export const fetchAssetNeighbors = async (key: string, year_ref?: number) => {
  const { data } = await api.get(`/assets/${key}/neighbors`, {
    params: year_ref ? { year_ref } : {},
  })
  return data as { previous: string | null; next: string | null }
}

// Acquisitions
export const fetchAcquisitions = async (params?: {
  year_ref?: number
  status?: string
  asset_id?: number
  /** Comma-separated asset numbers, matched against `fixed_asset_no`. */
  asset_no?: string
}): Promise<AcquisitionDisposal[]> => {
  const { data } = await api.get('/acquisitions', { params })
  return data
}

export const createAcquisition = async (payload: Partial<AcquisitionDisposal>): Promise<AcquisitionDisposal> => {
  const { data } = await api.post('/acquisitions', payload)
  return data
}

export const updateAcquisition = async (id: number, payload: Partial<AcquisitionDisposal>): Promise<AcquisitionDisposal> => {
  const { data } = await api.put(`/acquisitions/${id}`, payload)
  return data
}

export const deleteAcquisition = async (id: number): Promise<void> => {
  await api.delete(`/acquisitions/${id}`)
}

// Summary
export const fetchSummaryMonthly = async (year_ref: number, site_location?: string, group_by?: 'job' | 'category' | 'group_name'): Promise<SummaryMonthly> => {
  const params: Record<string, unknown> = { year_ref }
  if (site_location) params.site_location = site_location
  if (group_by) params.group_by = group_by
  const { data } = await api.get('/summary/monthly', { params })
  return data
}

export const fetchSummaryByGroup = async (year_ref: number, site_location?: string): Promise<SummaryByGroup> => {
  const params: Record<string, unknown> = { year_ref }
  if (site_location) params.site_location = site_location
  const { data } = await api.get('/summary/by-group', { params })
  return data
}

export const fetchSummaryTotals = async (year_ref: number, site_location?: string) => {
  const params: Record<string, unknown> = { year_ref }
  if (site_location) params.site_location = site_location
  const { data } = await api.get('/summary/totals', { params })
  return data
}

export const fetchSummaryByCategory = async (year_ref: number, site_location?: string) => {
  const params: Record<string, unknown> = { year_ref }
  if (site_location) params.site_location = site_location
  const { data } = await api.get('/summary/by-category', { params })
  return data
}

/** Yearly subtotals per dimension: job, category, group_name or site_location. */
export const fetchSummaryByDim = async (
  year_ref: number,
  group_by: 'job' | 'category' | 'group_name' | 'site_location',
  site_location?: string,
) => {
  const params: Record<string, unknown> = { year_ref, group_by }
  if (site_location) params.site_location = site_location
  const { data } = await api.get('/summary/by-dim', { params })
  return data
}

/** Fiscal years that actually contain assets, newest first. */
export const fetchSummaryYears = async (): Promise<number[]> => {
  const { data } = await api.get('/summary/years')
  return data
}

export const fetchSiteLocations = async (year_ref?: number): Promise<{ site_location: string; count: number }[]> => {
  const { data } = await api.get('/summary/site-locations', { params: year_ref ? { year_ref } : {} })
  return data
}

export const fetchJobs = async (site_location?: string, year_ref?: number): Promise<{ job: string; count: number }[]> => {
  const params: Record<string, unknown> = {}
  if (site_location) params.site_location = site_location
  if (year_ref) params.year_ref = year_ref
  const { data } = await api.get('/summary/jobs', { params })
  return data
}

// Import Excel
export type ImportCounts = {
  created: number
  updated: number
  unchanged: number
  deactivated: number
  reactivated: number
}

export type ImportSample = {
  ax: string
  name?: string | null
  purchase_price?: number | null
  dep_expense?: number | null
  fields?: string[]
  field_count?: number
}

export type ImportPreview = {
  filename: string
  file_hash: string
  years: number[]
  assets: ImportCounts
  approvals: { created: number; updated: number }
  create_samples: ImportSample[]
  update_samples: ImportSample[]
  deactivate_samples: ImportSample[]
  reactivate_samples: ImportSample[]
  warnings: string[]
  /** Total 2026 expense of every asset about to be deactivated (not just the samples). */
  deactivation_impact: number
  elapsed_ms: number
  applied?: boolean
}

export type ImportResult = {
  applied: true
  message: string
  run_id: number
  details: {
    assets_created: number
    assets_updated: number
    assets_unchanged: number
    assets_deactivated: number
    assets_reactivated: number
    approval_created: number
    approval_updated: number
  }
  years: string | null
  snapshot: string | null
  elapsed_ms: number
}

const importForm = (file: File) => {
  const formData = new FormData()
  formData.append('file', file)
  return formData
}

/** Parse the workbook and report what would change. Writes nothing. */
export const previewImport = async (file: File, onProgress?: (percent: number) => void): Promise<ImportPreview> => {
  const { data } = await api.post<ImportPreview>('/import/preview', importForm(file), {
    onUploadProgress: event => {
      if (!event.total) return
      onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)))
    },
  })
  return data
}

/** Apply the workbook. One transaction: either everything lands or nothing does. */
export const applyImport = async (
  file: File,
  expectedHash: string,
  onProgress?: (percent: number) => void,
): Promise<ImportResult> => {
  const { data } = await api.post<ImportResult>('/import/excel', importForm(file), {
    params: { confirm: true, expected_hash: expectedHash },
    onUploadProgress: event => {
      if (!event.total) return
      onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)))
    },
  })
  return data
}

export type ImportRun = {
  id: number
  filename: string | null
  file_hash: string | null
  status: string
  years: string | null
  assets_created: number
  assets_updated: number
  assets_unchanged: number
  assets_deactivated: number
  assets_reactivated: number
  approval_created: number
  approval_updated: number
  elapsed_ms: number | null
  snapshot_path: string | null
  created_at: string | null
}

export const fetchImportRuns = async (limit = 10): Promise<ImportRun[]> => {
  const { data } = await api.get('/import/runs', { params: { limit } })
  return data
}

// Forecast
export const fetchForecastTotals = async (forecast_year: number, site_location?: string, include_planned?: boolean) => {
  const params: Record<string, unknown> = { forecast_year }
  if (site_location) params.site_location = site_location
  if (include_planned) params.include_planned = true
  const { data } = await api.get('/forecast/totals', { params })
  return data
}

export const fetchForecastMonthly = async (forecast_year: number, site_location?: string, group_by?: 'job' | 'category' | 'group_name', include_planned?: boolean) => {
  const params: Record<string, unknown> = { forecast_year }
  if (site_location) params.site_location = site_location
  if (group_by) params.group_by = group_by
  if (include_planned) params.include_planned = true
  const { data } = await api.get('/forecast/monthly', { params })
  return data
}

export const fetchForecastByGroup = async (
  forecast_year: number,
  site_location?: string,
  include_planned?: boolean,
  group_by?: 'job' | 'group_name' | 'category',
) => {
  const params: Record<string, unknown> = { forecast_year }
  if (site_location) params.site_location = site_location
  if (include_planned) params.include_planned = true
  if (group_by) params.group_by = group_by
  const { data } = await api.get('/forecast/by-group', { params })
  return data
}

export const fetchForecastByCategory = async (forecast_year: number, site_location?: string, include_planned?: boolean) => {
  const params: Record<string, unknown> = { forecast_year }
  if (site_location) params.site_location = site_location
  if (include_planned) params.include_planned = true
  const { data } = await api.get('/forecast/by-category', { params })
  return data
}

export const fetchForecastAssets = async (
  forecast_year: number,
  params?: {
    site_location?: string
    job?: string
    group_name?: string
    category?: string
    search?: string
    page?: number
    size?: number
    include_planned?: boolean
    include_excluded?: boolean
  }
) => {
  const { data } = await api.get('/forecast/assets', { params: { forecast_year, ...params } })
  return data
}

// Planned Assets
export const fetchPlannedAssets = async (forecast_year?: number, site_location?: string) => {
  const params: Record<string, unknown> = {}
  if (forecast_year) params.forecast_year = forecast_year
  if (site_location) params.site_location = site_location
  const { data } = await api.get('/planned-assets', { params })
  return data
}

export const createPlannedAsset = async (payload: {
  forecast_year: number
  name: string
  purchase_price?: number
  depreciation_period_total?: number
  planned_purchase_month: number
  planned_purchase_year: number
  site_location?: string
  job?: string
  category?: string
  group_name?: string
}) => {
  const { data } = await api.post('/planned-assets', payload)
  return data
}

export const updatePlannedAsset = async (id: number, payload: Partial<{
  name: string
  purchase_price: number
  depreciation_period_total: number
  planned_purchase_month: number
  planned_purchase_year: number
  site_location: string
  job: string
  category: string
  group_name: string
}>) => {
  const { data } = await api.put(`/planned-assets/${id}`, payload)
  return data
}

export const deletePlannedAsset = async (id: number): Promise<void> => {
  await api.delete(`/planned-assets/${id}`)
}

// Forecast Excel Export
//
// A plain anchor click is used instead of fetching a blob: the request then
// keeps the user-gesture context (Chrome blocks async "downloads"), the server
// filename from Content-Disposition is preserved, and nothing is buffered in
// memory.
export const downloadForecastExcel = (forecast_year: number, site_location?: string): void => {
  const params = new URLSearchParams({ forecast_year: String(forecast_year) })
  if (site_location) params.set('site_location', site_location)

  const link = document.createElement('a')
  link.href = `${api.defaults.baseURL}/export/forecast-excel?${params.toString()}`
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
}
