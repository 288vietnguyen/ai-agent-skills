import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { taskService, Task, TaskStatus } from '@/services/taskService'
import styles from './ProcessMonitorPage.module.css'

const MOCK_PROCESSES: Task[] = [
  { id: '1', task_code: 'PROC-2840', name: 'Data Pipeline Sync',  status: 'running',   priority: 'high',   agent_name: 'Agent-01', timeout_minutes: 30, progress_pct: 75,  steps_completed: 9,  steps_total: 12, elapsed: '0:14:32', created_at: '2026-04-19T10:23:00Z' },
  { id: '2', task_code: 'PROC-2841', name: 'Model Inference Job', status: 'running',   priority: 'medium', agent_name: 'Agent-02', timeout_minutes: 60, progress_pct: 40,  steps_completed: 4,  steps_total: 10, elapsed: '0:07:18', created_at: '2026-04-19T10:30:00Z' },
  { id: '3', task_code: 'PROC-2842', name: 'API Health Check',    status: 'completed', priority: 'low',    agent_name: 'Agent-03', timeout_minutes: 5,  progress_pct: 100, steps_completed: 8,  steps_total: 8,  elapsed: '0:02:11', created_at: '2026-04-19T09:45:00Z' },
  { id: '4', task_code: 'PROC-2843', name: 'Report Generation',   status: 'paused',    priority: 'medium', agent_name: 'Agent-01', timeout_minutes: 45, progress_pct: 60,  steps_completed: 6,  steps_total: 10, elapsed: '0:22:05', created_at: '2026-04-19T10:15:00Z' },
  { id: '5', task_code: 'PROC-2844', name: 'Config Sync Task',    status: 'failed',    priority: 'high',   agent_name: 'Agent-04', timeout_minutes: 10, progress_pct: 30,  steps_completed: 3,  steps_total: 10, elapsed: '0:05:33', created_at: '2026-04-19T10:05:00Z' },
  { id: '6', task_code: 'PROC-2845', name: 'Backup Routine',      status: 'running',   priority: 'low',    agent_name: 'Agent-02', timeout_minutes: 20, progress_pct: 20,  steps_completed: 2,  steps_total: 10, elapsed: '0:02:44', created_at: '2026-04-19T10:35:00Z' },
]

type ActionType = 'pause' | 'resume' | 'retry' | 'rerun'

const ACTION_MAP: Record<TaskStatus, { label: string; type: ActionType; bg: string; color: string } | null> = {
  running:   { label: '⏸ Pause',   type: 'pause',  bg: '#FFF7ED', color: '#C2410C' },
  queued:    { label: '⏸ Pause',   type: 'pause',  bg: '#FFF7ED', color: '#C2410C' },
  paused:    { label: '▶ Resume',  type: 'resume', bg: '#ECFDF5', color: '#065F46' },
  failed:    { label: '↺ Retry',   type: 'retry',  bg: '#FEF2F2', color: '#B91C1C' },
  completed: { label: '↺ Re-run',  type: 'rerun',  bg: '#EFF6FF', color: '#1D4ED8' },
  cancelled: null,
}

export default function ProcessMonitorPage() {
  const [processes, setProcesses] = useState<Task[]>(MOCK_PROCESSES)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [agentFilter, setAgentFilter] = useState('all')

  useEffect(() => {
    taskService.processMonitor()
      .then((data) => setProcesses(data.tasks))
      .catch(() => setProcesses(MOCK_PROCESSES))
  }, [])

  const summary = {
    total: processes.length,
    running: processes.filter(p => p.status === 'running').length,
    paused: processes.filter(p => p.status === 'paused').length,
    failed: processes.filter(p => p.status === 'failed').length,
  }

  const agents = [...new Set(processes.map(p => p.agent_name))].filter(Boolean)

  const filtered = processes.filter((p) => {
    const matchStatus = statusFilter === 'all' || p.status === statusFilter
    const matchAgent = agentFilter === 'all' || p.agent_name === agentFilter
    const matchSearch = !search || p.name.toLowerCase().includes(search.toLowerCase()) || p.task_code.toLowerCase().includes(search.toLowerCase())
    return matchStatus && matchAgent && matchSearch
  })

  const handleAction = async (process: Task, type: ActionType) => {
    const action = type === 'pause' ? taskService.pause : type === 'resume' ? taskService.resume : type === 'retry' ? taskService.retry : taskService.rerun
    await action(process.id).catch(() => {})
    setProcesses((prev) => prev.map((p) =>
      p.id === process.id ? { ...p, status: type === 'pause' ? 'paused' : type === 'resume' ? 'running' : 'queued' } : p
    ))
  }

  return (
    <div className={styles.root}>
      {/* Stats row */}
      <div className={styles.statsGrid}>
        <StatCard label="Total Processes" value={summary.total} color="#1658D6" bg="#EFF6FF" border="#BFDBFE" />
        <StatCard label="Running"          value={summary.running}  color="#10B981" bg="#ECFDF5" border="#A7F3D0" />
        <StatCard label="Paused"           value={summary.paused}   color="#F59E0B" bg="#FFFBEB" border="#FDE68A" />
        <StatCard label="Failed"           value={summary.failed}   color="#EF4444" bg="#FEF2F2" border="#FECACA" />
      </div>

      {/* Filter bar */}
      <div className={styles.filterBar}>
        <input className={styles.searchInput} placeholder="🔍  Search processes..." value={search} onChange={(e) => setSearch(e.target.value)} />
        <select className={styles.select} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">Status: All</option>
          <option value="running">Running</option>
          <option value="paused">Paused</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="queued">Queued</option>
        </select>
        <select className={styles.select} value={agentFilter} onChange={(e) => setAgentFilter(e.target.value)}>
          <option value="all">Agent: All</option>
          {agents.map((a) => <option key={a}>{a}</option>)}
        </select>
        <span className={styles.countLabel}>{filtered.length} processes</span>
        <button className={styles.refreshBtn}>⟳ Refresh All</button>
      </div>

      {/* Table */}
      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Process</th>
              <th>Agent</th>
              <th>Status</th>
              <th>Progress</th>
              <th>Steps</th>
              <th>Started</th>
              <th>Duration</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((p, i) => {
              const action = ACTION_MAP[p.status]
              return (
                <tr key={p.id} className={`${styles.row} ${i % 2 === 0 ? styles.rowAlt : ''}`}>
                  <td>
                    <div className={styles.processIcon}>⚙</div>
                    <div className={styles.processInfo}>
                      <div className={styles.processName}>{p.name}</div>
                      <div className={styles.processCode}>ID: {p.task_code}</div>
                    </div>
                  </td>
                  <td><span className={styles.agentPill}>{p.agent_name}</span></td>
                  <td><StatusBadge status={p.status} /></td>
                  <td>
                    <div className={styles.progressCell}>
                      <div className={styles.progressTrack}>
                        <div className={styles.progressFill} style={{ width: `${p.progress_pct}%`, background: barColor(p.status) }} />
                      </div>
                      <span style={{ fontSize: 10, fontWeight: 600, color: barColor(p.status), minWidth: 32 }}>{p.progress_pct}%</span>
                    </div>
                  </td>
                  <td className={styles.cell}>{p.steps_completed}/{p.steps_total}</td>
                  <td className={styles.cell}>{formatTime(p.created_at)}</td>
                  <td className={styles.cell}>{p.elapsed}</td>
                  <td>
                    <div className={styles.actionsCell}>
                      {action && (
                        <button
                          className={styles.actionBtn}
                          style={{ background: action.bg, color: action.color }}
                          onClick={() => handleAction(p, action.type)}
                        >
                          {action.label}
                        </button>
                      )}
                      <Link to={`/tasks/${p.id}`} className={styles.viewChevron}>›</Link>
                    </div>
                  </td>
                </tr>
              )
            })}
            {filtered.length === 0 && (
              <tr><td colSpan={8} className={styles.emptyCell}>No processes found.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function StatCard({ label, value, color, bg, border }: { label: string; value: number; color: string; bg: string; border: string }) {
  return (
    <div className={styles.statCard} style={{ background: bg, borderColor: border }}>
      <div className={styles.statIcon} style={{ background: `${color}20` }}>
        <span style={{ width: 16, height: 16, borderRadius: '50%', background: color, display: 'inline-block' }} />
      </div>
      <div>
        <div className={styles.statLabel}>{label}</div>
        <div className={styles.statValue} style={{ color }}>{value}</div>
      </div>
    </div>
  )
}

function StatusBadge({ status }: { status: TaskStatus }) {
  const map: Record<TaskStatus, { bg: string; color: string }> = {
    running:   { bg: '#ECFDF5', color: '#10B981' },
    queued:    { bg: '#EFF6FF', color: '#1658D6' },
    paused:    { bg: '#FFFBEB', color: '#F59E0B' },
    completed: { bg: '#EFF6FF', color: '#1658D6' },
    failed:    { bg: '#FEF2F2', color: '#EF4444' },
    cancelled: { bg: '#F1F5F9', color: '#64748B' },
  }
  const { bg, color } = map[status]
  return (
    <span style={{ background: bg, color, padding: '3px 10px', borderRadius: 10, fontSize: 10, fontWeight: 600 }}>
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  )
}

function barColor(status: TaskStatus) {
  if (status === 'completed') return '#1658D6'
  if (status === 'failed') return '#EF4444'
  if (status === 'paused') return '#F59E0B'
  return '#10B981'
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
