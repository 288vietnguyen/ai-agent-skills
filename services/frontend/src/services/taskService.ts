import api from './api'

export type TaskStatus = 'queued' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'
export type TaskPriority = 'high' | 'medium' | 'low'
export type StepStatus = 'completed' | 'running' | 'pending' | 'failed' | 'skipped'

export interface Task {
  id: string
  task_code: string
  name: string
  description?: string
  status: TaskStatus
  priority: TaskPriority
  pipeline?: string
  tags?: string[]
  timeout_minutes: number
  progress_pct: number
  steps_completed: number
  steps_total: number
  elapsed?: string
  created_at: string
  started_at?: string | null
  completed_at?: string | null
  error_message?: string | null
}

export interface TaskStep {
  id: string
  step_order: number
  name: string
  status: StepStatus
  duration_ms?: number | null
  started_at?: string | null
  completed_at?: string | null
  error_message?: string | null
}

export interface TaskDetail extends Task {
  steps: TaskStep[]
  labels?: Record<string, string>
}

export interface CreateTaskPayload {
  name: string
  description?: string
  priority: TaskPriority
  timeout_minutes: number
  pipeline?: string
  tags?: string[]
  labels?: Record<string, string>
  steps?: string[]
}

export interface ProcessMonitorData {
  stats: {
    total: number
    running: number
    queued: number
    paused: number
    completed: number
    failed: number
    cancelled: number
  }
  tasks: Task[]
}

export const taskService = {
  list: (params?: { status?: string; search?: string }) =>
    api.get<Task[]>('/tasks', { params }).then((r) => r.data),

  get: (id: string) =>
    api.get<TaskDetail>(`/tasks/${id}`).then((r) => r.data),

  create: (payload: CreateTaskPayload) =>
    api.post<Task>('/tasks', payload).then((r) => r.data),

  update: (id: string, patch: Partial<{ status: string; priority: string; progress_pct: number }>) =>
    api.patch<Task>(`/tasks/${id}`, patch).then((r) => r.data),

  stop: (id: string) =>
    api.patch(`/tasks/${id}`, { status: 'cancelled' }),

  pause: (id: string) =>
    api.patch(`/tasks/${id}`, { status: 'paused' }),

  resume: (id: string) =>
    api.patch(`/tasks/${id}`, { status: 'running' }),

  retry: (id: string) =>
    api.patch(`/tasks/${id}`, { status: 'queued' }),

  execute: (id: string) =>
    api.post<TaskDetail>(`/tasks/${id}/execute`).then((r) => r.data),

  rerun: (id: string) =>
    api.post<Task>(`/tasks/${id}/clone`).then((r) => r.data),

  logs: (id: string, params?: { limit?: number; offset?: number }) =>
    api.get(`/tasks/${id}/logs`, { params }).then((r) => r.data),

  processMonitor: () =>
    api.get<ProcessMonitorData>('/process-monitor').then((r) => r.data),
}
