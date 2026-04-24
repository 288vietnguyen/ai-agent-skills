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
  assigned_agent_id?: string
  agent_name?: string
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
  resources?: {
    cpu_pct?: number
    mem_pct?: number
    disk_io_mbps?: number
    net_mbps?: number
  } | null
  labels?: Record<string, string>
}

export interface CreateTaskPayload {
  name: string
  description?: string
  priority: TaskPriority
  assigned_agent_id?: string
  timeout_minutes: number
  pipeline?: string
  tags?: string[]
  labels?: Record<string, string>
  steps?: string[]
}

export interface Agent {
  id: string
  name: string
  status: string
  max_concurrent_tasks: number
  active_task_count: number
  last_heartbeat_at?: string | null
  created_at: string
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
  agents: Agent[]
  tasks: Task[]
}

export const taskService = {
  list: (params?: { status?: string; agent_id?: string; search?: string }) =>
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

  rerun: (id: string) =>
    api.post<Task>(`/tasks/${id}/clone`).then((r) => r.data),

  logs: (id: string, params?: { limit?: number; offset?: number }) =>
    api.get(`/tasks/${id}/logs`, { params }).then((r) => r.data),

  processMonitor: () =>
    api.get<ProcessMonitorData>('/process-monitor').then((r) => r.data),

  agents: () =>
    api.get<Agent[]>('/agents').then((r) => r.data),

}
