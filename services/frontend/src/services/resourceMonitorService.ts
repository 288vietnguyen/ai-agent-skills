import api from './api'

export type TargetKind = 'service' | 'infra' | 'subagent'

export interface ResourceSample {
  target_kind: TargetKind
  target_name: string
  cpu_pct: number
  mem_pct: number
  mem_bytes: number
  down?: boolean
}

export interface LiveSnapshot {
  timestamp: string
  services: ResourceSample[]
  infra: ResourceSample[]
  subagents: ResourceSample[]
}

export interface HistoryPoint {
  ts: string
  target_kind: TargetKind
  target_name: string
  cpu_pct: number
  mem_pct: number
  mem_bytes: number | null
}

export const resourceMonitorService = {
  live: () =>
    api.get<LiveSnapshot>('/resource-monitor/live').then((r) => r.data),

  history: (sinceMinutes = 15, target?: string) =>
    api
      .get<HistoryPoint[]>('/resource-monitor/history', {
        params: { since_minutes: sinceMinutes, target },
      })
      .then((r) => r.data),
}
