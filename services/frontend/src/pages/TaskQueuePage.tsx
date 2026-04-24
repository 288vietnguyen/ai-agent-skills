import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { taskService, Task, TaskStatus } from '@/services/taskService'
import { usePermissionStore } from '@/store/permissionStore'
import styles from './TaskQueuePage.module.css'

const MOCK_TASKS: Task[] = [
  { id: '1', task_code: 'TASK-2847', name: 'Data Pipeline Sync',  status: 'running',   priority: 'high',   agent_name: 'Agent-01', pipeline: 'Data Sync',   tags: ['prod', 'scheduled'], timeout_minutes: 30, progress_pct: 75,  steps_completed: 9,  steps_total: 12, elapsed: '14m 32s', created_at: '2026-04-19T10:23:00Z' },
  { id: '2', task_code: 'TASK-2848', name: 'Model Inference Job', status: 'running',   priority: 'medium', agent_name: 'Agent-02', pipeline: 'ML Inference', tags: ['ml'],              timeout_minutes: 60, progress_pct: 40,  steps_completed: 4,  steps_total: 10, elapsed: '7m 18s',  created_at: '2026-04-19T10:30:00Z' },
  { id: '3', task_code: 'TASK-2849', name: 'API Health Check',    status: 'completed', priority: 'low',    agent_name: 'Agent-03', pipeline: 'Health',      tags: ['monitor'],         timeout_minutes: 5,  progress_pct: 100, steps_completed: 8,  steps_total: 8,  elapsed: '2m 11s',  created_at: '2026-04-19T09:45:00Z' },
  { id: '4', task_code: 'TASK-2850', name: 'Report Generation',   status: 'paused',    priority: 'medium', agent_name: 'Agent-01', pipeline: 'Reports',     tags: ['weekly'],          timeout_minutes: 45, progress_pct: 60,  steps_completed: 6,  steps_total: 10, elapsed: '22m 5s',  created_at: '2026-04-19T10:15:00Z' },
  { id: '5', task_code: 'TASK-2851', name: 'Config Sync Task',    status: 'failed',    priority: 'high',   agent_name: 'Agent-04', pipeline: 'Config',      tags: ['infra'],           timeout_minutes: 10, progress_pct: 30,  steps_completed: 3,  steps_total: 10, elapsed: '5m 33s',  created_at: '2026-04-19T10:05:00Z' },
  { id: '6', task_code: 'TASK-2852', name: 'Backup Routine',      status: 'queued',    priority: 'low',    agent_name: '—',        pipeline: 'Backup',      tags: ['nightly'],         timeout_minutes: 20, progress_pct: 0,   steps_completed: 0,  steps_total: 8,  elapsed: undefined, created_at: '2026-04-19T10:40:00Z' },
]

const STATUS_FILTERS: { label: string; value: TaskStatus | 'all' }[] = [
  { label: 'All', value: 'all' },
  { label: 'Running', value: 'running' },
  { label: 'Queued', value: 'queued' },
  { label: 'Paused', value: 'paused' },
  { label: 'Completed', value: 'completed' },
  { label: 'Failed', value: 'failed' },
]

export default function TaskQueuePage() {
  const canCreate = usePermissionStore((s) => s.has('task_queue', 'create'))
  const [tasks, setTasks] = useState<Task[]>(MOCK_TASKS)
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    taskService.list({ status: statusFilter === 'all' ? undefined : statusFilter, search })
      .then(setTasks)
      .catch(() => setTasks(MOCK_TASKS))
      .finally(() => setLoading(false))
  }, [statusFilter, search])

  const filtered = tasks.filter((t) => {
    const matchStatus = statusFilter === 'all' || t.status === statusFilter
    const matchSearch = !search || t.name.toLowerCase().includes(search.toLowerCase()) || t.task_code.toLowerCase().includes(search.toLowerCase())
    return matchStatus && matchSearch
  })

  const counts = { running: tasks.filter(t => t.status === 'running').length, queued: tasks.filter(t => t.status === 'queued').length, failed: tasks.filter(t => t.status === 'failed').length }

  return (
    <div className={styles.root}>
      {/* Top action bar */}
      <div className={styles.actionBar}>
        <div className={styles.filterTabs}>
          {STATUS_FILTERS.map((f) => (
            <button
              key={f.value}
              className={`${styles.filterTab} ${statusFilter === f.value ? styles.filterTabActive : ''}`}
              onClick={() => setStatusFilter(f.value)}
            >
              {f.label}
              {f.value === 'running' && counts.running > 0 && <span className={styles.badge} style={{ background: '#10B981' }}>{counts.running}</span>}
              {f.value === 'failed' && counts.failed > 0 && <span className={styles.badge} style={{ background: '#EF4444' }}>{counts.failed}</span>}
              {f.value === 'queued' && counts.queued > 0 && <span className={styles.badge} style={{ background: '#F59E0B' }}>{counts.queued}</span>}
            </button>
          ))}
        </div>
        <div className={styles.rightActions}>
          <input
            className={styles.searchInput}
            placeholder="🔍  Search tasks..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {canCreate && <Link to="/tasks/create" className={styles.createBtn}>+ Create Task</Link>}
        </div>
      </div>

      {/* Table */}
      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Task</th>
              <th>Priority</th>
              <th>Status</th>
              <th>Agent</th>
              <th>Progress</th>
              <th>Created</th>
              <th>Elapsed</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={8} className={styles.loadingCell}>Loading…</td></tr>
            )}
            {!loading && filtered.map((task) => (
              <tr key={task.id} className={styles.row}>
                <td>
                  <div className={styles.taskName}>{task.name}</div>
                  <div className={styles.taskCode}>{task.task_code}</div>
                </td>
                <td><PriorityBadge p={task.priority} /></td>
                <td><StatusBadge s={task.status} /></td>
                <td><span className={styles.agentPill}>{task.agent_name}</span></td>
                <td>
                  <div className={styles.progressCell}>
                    <div className={styles.progressTrack}>
                      <div className={styles.progressFill} style={{ width: `${task.progress_pct}%`, background: progressColor(task.status) }} />
                    </div>
                    <span className={styles.progressPct} style={{ color: progressColor(task.status) }}>{task.progress_pct}%</span>
                  </div>
                  <div className={styles.stepsLabel}>{task.steps_completed}/{task.steps_total} steps</div>
                </td>
                <td className={styles.metaCell}>{formatDate(task.created_at)}</td>
                <td className={styles.metaCell}>{task.elapsed}</td>
                <td>
                  <Link to={`/tasks/${task.id}`} className={styles.viewLink}>›</Link>
                </td>
              </tr>
            ))}
            {!loading && filtered.length === 0 && (
              <tr><td colSpan={8} className={styles.emptyCell}>No tasks found.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function StatusBadge({ s }: { s: TaskStatus }) {
  const map: Record<TaskStatus, { label: string; bg: string; color: string }> = {
    running:   { label: 'Running',   bg: '#ECFDF5', color: '#10B981' },
    queued:    { label: 'Queued',    bg: '#EFF6FF', color: '#1658D6' },
    paused:    { label: 'Paused',    bg: '#FFFBEB', color: '#F59E0B' },
    completed: { label: 'Completed', bg: '#EFF6FF', color: '#1658D6' },
    failed:    { label: 'Failed',    bg: '#FEF2F2', color: '#EF4444' },
    cancelled: { label: 'Cancelled', bg: '#F1F5F9', color: '#64748B' },
  }
  const { label, bg, color } = map[s]
  return (
    <span style={{ background: bg, color, padding: '3px 10px', borderRadius: 10, fontSize: 11, fontWeight: 600 }}>
      {label}
    </span>
  )
}

function PriorityBadge({ p }: { p: string }) {
  const map: Record<string, { label: string; color: string }> = {
    high:   { label: '⚑ High',   color: '#EF4444' },
    medium: { label: '⚑ Medium', color: '#F59E0B' },
    low:    { label: '⚑ Low',    color: '#10B981' },
  }
  const { label, color } = map[p] ?? { label: p, color: '#64748B' }
  return <span style={{ color, fontSize: 11, fontWeight: 600 }}>{label}</span>
}

function progressColor(status: TaskStatus) {
  if (status === 'completed') return '#1658D6'
  if (status === 'failed') return '#EF4444'
  if (status === 'paused') return '#F59E0B'
  return '#10B981'
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
