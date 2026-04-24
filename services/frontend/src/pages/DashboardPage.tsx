import { useEffect, useState } from 'react'
import { dashboardService, DashboardData } from '@/services/dashboardService'
import styles from './DashboardPage.module.css'

const MOCK: DashboardData = {
  stats: { total_today: 248, running: 18, queued: 34, paused: 2, failed: 2, completed: 192 },
  jira_sprint: { name: 'Sprint 12', status: 'active', progress_pct: 68, total_points: 50, completed_points: 34, start_date: '2026-04-14', end_date: '2026-04-25' },
  system_health: { auth_service: 'ok', supervisor_service: 'ok', queue_worker: 'unknown', mcp_bridge: 'unknown' },
}

const HEALTH_COLOR: Record<string, string> = { ok: '#10B981', degraded: '#F59E0B', error: '#EF4444', unknown: '#94A3B8' }
const HEALTH_LABEL: Record<string, string> = { ok: 'Online', degraded: 'Degraded', error: 'Error', unknown: 'Unknown' }

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData>(MOCK)

  useEffect(() => {
    dashboardService.get().then(setData).catch(() => {})
  }, [])

  const { stats, jira_sprint, system_health } = data

  const statCards = [
    { label: 'Total Tasks Today', value: stats.total_today, delta: '', color: 'blue', icon: '⊞' },
    { label: 'Running',           value: stats.running,     delta: '', color: 'green', icon: '▶' },
    { label: 'Queued',            value: stats.queued,      delta: '', color: 'amber', icon: '⏳' },
    { label: 'Failed',            value: stats.failed,      delta: '', color: 'red',   icon: '✗' },
  ]

  const healthEntries = Object.entries(system_health) as [string, string][]

  return (
    <div className={styles.root}>
      {/* Stat cards */}
      <div className={styles.statsGrid}>
        {statCards.map((s) => (
          <div key={s.label} className={`${styles.statCard} ${styles[s.color]}`}>
            <div className={styles.statIcon}>{s.icon}</div>
            <div>
              <p className={styles.statLabel}>{s.label}</p>
              <p className={styles.statValue}>{s.value}</p>
            </div>
            {s.delta && <span className={styles.statDelta}>{s.delta}</span>}
          </div>
        ))}
      </div>

      {/* Lower grid: sprint + health */}
      <div className={styles.lowerGrid}>
        {/* Jira Sprint */}
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <span className={styles.cardTitle}>Active Sprint</span>
            {jira_sprint && (
              <span className={styles.sprintStatus}>{jira_sprint.status.toUpperCase()}</span>
            )}
          </div>
          {jira_sprint ? (
            <div className={styles.sprintBody}>
              <div className={styles.sprintName}>{jira_sprint.name}</div>
              <div className={styles.sprintDates}>
                {jira_sprint.start_date} → {jira_sprint.end_date}
              </div>
              <div className={styles.sprintProgressRow}>
                <div className={styles.progressTrack}>
                  <div className={styles.progressFill} style={{ width: `${jira_sprint.progress_pct}%` }} />
                </div>
                <span className={styles.sprintPct}>{jira_sprint.progress_pct}%</span>
              </div>
              <div className={styles.sprintPoints}>
                {jira_sprint.completed_points} / {jira_sprint.total_points} story points
              </div>
            </div>
          ) : (
            <p className={styles.noData}>No active sprint</p>
          )}
        </div>

        {/* System Health */}
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <span className={styles.cardTitle}>System Health</span>
          </div>
          <div className={styles.healthList}>
            {healthEntries.map(([key, val]) => (
              <div key={key} className={styles.healthRow}>
                <span className={styles.healthDot} style={{ background: HEALTH_COLOR[val] ?? '#94A3B8' }} />
                <span className={styles.healthLabel}>
                  {key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
                </span>
                <span className={styles.healthStatus} style={{ color: HEALTH_COLOR[val] ?? '#94A3B8' }}>
                  {HEALTH_LABEL[val] ?? val}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Task breakdown */}
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <span className={styles.cardTitle}>Task Breakdown</span>
          </div>
          <div className={styles.breakdownList}>
            {[
              { label: 'Completed', value: stats.completed, color: '#1658D6' },
              { label: 'Running',   value: stats.running,   color: '#10B981' },
              { label: 'Queued',    value: stats.queued,    color: '#F59E0B' },
              { label: 'Paused',    value: stats.paused,    color: '#8B5CF6' },
              { label: 'Failed',    value: stats.failed,    color: '#EF4444' },
            ].map(({ label, value, color }) => {
              const pct = stats.total_today ? Math.round((value / stats.total_today) * 100) : 0
              return (
                <div key={label} className={styles.breakdownRow}>
                  <span className={styles.breakdownLabel}>{label}</span>
                  <div className={styles.breakdownBar}>
                    <div style={{ width: `${pct}%`, background: color, height: '100%', borderRadius: 4, transition: 'width .4s' }} />
                  </div>
                  <span className={styles.breakdownCount} style={{ color }}>{value}</span>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
