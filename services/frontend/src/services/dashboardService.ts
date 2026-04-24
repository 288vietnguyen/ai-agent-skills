import api from './api'

export interface DashboardStats {
  total_today: number
  running: number
  queued: number
  paused: number
  failed: number
  completed: number
}

export interface JiraSprint {
  name: string
  status: string
  progress_pct: number
  total_points: number
  completed_points: number
  start_date: string
  end_date: string
}

export interface SystemHealth {
  auth_service: string
  supervisor_service: string
  queue_worker: string
  mcp_bridge: string
}

export interface DashboardData {
  stats: DashboardStats
  jira_sprint: JiraSprint | null
  system_health: SystemHealth
}

export const dashboardService = {
  get: () => api.get<DashboardData>('/dashboard').then((r) => r.data),
}
