import axios from 'axios'
import api from './api'

const publicApi = axios.create({ baseURL: '/api', timeout: 10_000 })

export interface BannerSettings {
  enabled: boolean
  message: string
  type: 'info' | 'warning' | 'error'
}

export interface GeneralSetting {
  key: string
  value: string | boolean | number | null
  value_type: 'string' | 'boolean' | 'integer' | 'json'
  category: string
  description: string
}

export interface AdminSettings {
  max_concurrent_tasks: number
  task_timeout_default_min: number
  enable_task_retry: boolean
  max_retry_attempts: number
  global_session_timeout: number
  enforce_2fa: boolean
  min_password_length: number
  password_complexity: string
  maintenance_mode: boolean
  maintenance_message: string
  maintenance_end_time: string | null
}

export interface MaintenanceStatus {
  maintenance_mode: boolean
  maintenance_message: string
  maintenance_end_time: string | null
}

export const settingsService = {
  listGeneral: () =>
    api.get<GeneralSetting[]>('/settings/general').then((r) => r.data),

  updateGeneral: (settings: { key: string; value: string }[]) =>
    api.patch('/settings/general', { settings }).then((r) => r.data),

  getAdmin: () =>
    api.get<AdminSettings>('/settings/admin').then((r) => r.data),

  updateAdmin: (patch: Partial<AdminSettings>) =>
    api.patch<AdminSettings>('/settings/admin', patch).then((r) => r.data),

  getBanner: () =>
    publicApi.get<BannerSettings>('/settings/banner').then((r) => r.data),

  getMaintenance: () =>
    publicApi.get<MaintenanceStatus>('/settings/maintenance').then((r) => r.data),
}
