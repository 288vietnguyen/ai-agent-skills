import { useState } from 'react'
import styles from './AgentsPage.module.css'

interface Agent {
  id: string
  name: string
  status: 'online' | 'offline' | 'busy'
  max_concurrent_tasks: number
  active_task_count: number
  last_heartbeat_at: string | null
  created_at: string
}

const MOCK_AGENTS: Agent[] = [
  { id: '1', name: 'Agent-01', status: 'online', max_concurrent_tasks: 5, active_task_count: 3, last_heartbeat_at: new Date().toISOString(), created_at: '2026-01-01T00:00:00Z' },
  { id: '2', name: 'Agent-02', status: 'busy',   max_concurrent_tasks: 5, active_task_count: 5, last_heartbeat_at: new Date().toISOString(), created_at: '2026-01-01T00:00:00Z' },
  { id: '3', name: 'Agent-03', status: 'online', max_concurrent_tasks: 5, active_task_count: 1, last_heartbeat_at: new Date().toISOString(), created_at: '2026-01-01T00:00:00Z' },
  { id: '4', name: 'Agent-04', status: 'offline', max_concurrent_tasks: 5, active_task_count: 0, last_heartbeat_at: null, created_at: '2026-01-01T00:00:00Z' },
]

const STATUS_MAP: Record<string, { bg: string; color: string; dot: string }> = {
  online:  { bg: '#ECFDF5', color: '#065F46', dot: '#10B981' },
  busy:    { bg: '#FFF7ED', color: '#92400E', dot: '#F59E0B' },
  offline: { bg: '#F1F5F9', color: '#475569', dot: '#94A3B8' },
}

export default function AgentsPage() {
  const agents = MOCK_AGENTS


  const online    = agents.filter((a) => a.status === 'online').length
  const busy      = agents.filter((a) => a.status === 'busy').length
  const totalLoad = agents.reduce((sum, a) => sum + a.active_task_count, 0)

  return (
    <div className={styles.root}>
      {/* Summary */}
      <div className={styles.statsGrid}>
        <StatCard label="Total Agents"  value={agents.length} color="#1658D6" bg="#EFF6FF" />
        <StatCard label="Online"        value={online}        color="#10B981" bg="#ECFDF5" />
        <StatCard label="Busy"          value={busy}          color="#F59E0B" bg="#FFFBEB" />
        <StatCard label="Active Tasks"  value={totalLoad}     color="#8B5CF6" bg="#F5F3FF" />
      </div>

      {/* Agent cards */}
      <div className={styles.agentGrid}>
        {agents.map((agent) => {
          const s = STATUS_MAP[agent.status] ?? STATUS_MAP.offline
          const loadPct = Math.round((agent.active_task_count / agent.max_concurrent_tasks) * 100)
          return (
            <div key={agent.id} className={styles.agentCard}>
              <div className={styles.agentHeader}>
                <div className={styles.agentAvatar}>{agent.name.slice(0, 2).toUpperCase()}</div>
                <div className={styles.agentInfo}>
                  <div className={styles.agentName}>{agent.name}</div>
                  <div className={styles.agentId}>ID: {agent.id.slice(0, 8)}…</div>
                </div>
                <span className={styles.statusBadge} style={{ background: s.bg, color: s.color }}>
                  <span className={styles.statusDot} style={{ background: s.dot }} />
                  {agent.status.charAt(0).toUpperCase() + agent.status.slice(1)}
                </span>
              </div>

              <div className={styles.loadSection}>
                <div className={styles.loadHeader}>
                  <span className={styles.loadLabel}>Task Load</span>
                  <span className={styles.loadCount} style={{ color: s.dot }}>
                    {agent.active_task_count} / {agent.max_concurrent_tasks}
                  </span>
                </div>
                <div className={styles.loadTrack}>
                  <div
                    className={styles.loadFill}
                    style={{ width: `${loadPct}%`, background: s.dot }}
                  />
                </div>
              </div>

              <div className={styles.agentMeta}>
                <span>Max tasks: {agent.max_concurrent_tasks}</span>
                <span>
                  {agent.last_heartbeat_at
                    ? `Last ping: ${new Date(agent.last_heartbeat_at).toLocaleTimeString()}`
                    : 'Never connected'}
                </span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function StatCard({ label, value, color, bg }: { label: string; value: number; color: string; bg: string }) {
  return (
    <div className={styles.statCard} style={{ background: bg, borderColor: `${color}30` }}>
      <div className={styles.statValue} style={{ color }}>{value}</div>
      <div className={styles.statLabel}>{label}</div>
    </div>
  )
}
