import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { taskService, Task, TaskStatus } from '@/services/taskService'
import { usePermissionStore } from '@/store/permissionStore'
import styles from './TaskQueuePage.module.css'

type OpenFilter = 'status' | 'service' | 'action' | null

const STATUS_FILTERS: { label: string; value: TaskStatus | 'all' }[] = [
  { label: 'All',       value: 'all'       },
  { label: 'Running',   value: 'running'   },
  { label: 'Queued',    value: 'queued'    },
  { label: 'Paused',    value: 'paused'    },
  { label: 'Completed', value: 'completed' },
  { label: 'Failed',    value: 'failed'    },
]

export default function TaskQueuePage() {
  const canCreate = usePermissionStore((s) => s.has('task_queue', 'create'))
  const [tasks, setTasks]                 = useState<Task[]>([])
  const [statusFilter,  setStatusFilter]  = useState<string>('all')
  const [serviceFilter, setServiceFilter] = useState<string>('all')
  const [actionFilter,  setActionFilter]  = useState<string>('all')
  const [search, setSearch]               = useState('')
  const [loading, setLoading]             = useState(false)
  const [openFilter, setOpenFilter]       = useState<OpenFilter>(null)
  const filterRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (filterRef.current && !filterRef.current.contains(e.target as Node)) {
        setOpenFilter(null)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  useEffect(() => {
    setLoading(true)
    taskService.list({ status: statusFilter === 'all' ? undefined : statusFilter, search })
      .then(setTasks)
      .catch(() => setTasks([]))
      .finally(() => setLoading(false))
  }, [statusFilter, search])

  const services = useMemo(() => {
    const unique = Array.from(new Set(
      tasks.map((t) => t.labels?.category as string | undefined).filter(Boolean)
    )) as string[]
    return unique.sort()
  }, [tasks])

  const actions = useMemo(() => {
    const source = serviceFilter === 'all'
      ? tasks
      : tasks.filter((t) => (t.labels?.category as string) === serviceFilter)
    const unique = Array.from(new Set(
      source.map((t) => t.labels?.action as string | undefined).filter(Boolean)
    )) as string[]
    return unique.sort()
  }, [tasks, serviceFilter])

  useEffect(() => {
    if (actionFilter !== 'all' && !actions.includes(actionFilter)) {
      setActionFilter('all')
    }
  }, [actions, actionFilter])

  const filtered = tasks.filter((t) => {
    const matchStatus  = statusFilter  === 'all' || t.status                       === statusFilter
    const matchService = serviceFilter === 'all' || (t.labels?.category as string) === serviceFilter
    const matchAction  = actionFilter  === 'all' || (t.labels?.action  as string)  === actionFilter
    const matchSearch  = !search || t.name.toLowerCase().includes(search.toLowerCase()) || t.task_code.toLowerCase().includes(search.toLowerCase())
    return matchStatus && matchService && matchAction && matchSearch
  })

  const counts = {
    running: tasks.filter((t) => t.status === 'running').length,
    queued:  tasks.filter((t) => t.status === 'queued').length,
    failed:  tasks.filter((t) => t.status === 'failed').length,
  }

  const toggle = (f: NonNullable<OpenFilter>) => setOpenFilter((p) => p === f ? null : f)
  const anyActive = statusFilter !== 'all' || serviceFilter !== 'all' || actionFilter !== 'all'

  return (
    <div className={styles.root}>
      <div className={styles.panel}>

        {/* ── Filter bar ─────────────────────────────────── */}
        <div className={styles.filterBar} ref={filterRef}>
          <div className={styles.filterPills}>

            {/* Status */}
            <div className={styles.pillWrap}>
              <button
                className={`${styles.pill} ${openFilter === 'status' ? styles.pillOpen : ''} ${statusFilter !== 'all' ? styles.pillActive : ''}`}
                onClick={() => toggle('status')}
              >
                <span className={styles.pillName}>Status</span>
                {statusFilter !== 'all' && <span className={styles.pillVal}>{statusFilter}</span>}
                <ChevronIcon open={openFilter === 'status'} />
              </button>
              {openFilter === 'status' && (
                <div className={styles.dropdown}>
                  <div className={styles.dropTitle}>Filter by Status</div>
                  <div className={styles.dropList}>
                    {STATUS_FILTERS.map((f) => (
                      <button
                        key={f.value}
                        className={`${styles.dropItem} ${statusFilter === f.value ? styles.dropItemActive : ''}`}
                        onClick={() => { setStatusFilter(f.value); setOpenFilter(null) }}
                      >
                        <span className={styles.dropCheck}>{statusFilter === f.value ? '✓' : ''}</span>
                        <span className={styles.dropItemLabel}>{f.label}</span>
                        {f.value === 'running' && counts.running > 0 && <span className={styles.dropBadge} style={{ background: '#10B981' }}>{counts.running}</span>}
                        {f.value === 'failed'  && counts.failed  > 0 && <span className={styles.dropBadge} style={{ background: '#EF4444' }}>{counts.failed}</span>}
                        {f.value === 'queued'  && counts.queued  > 0 && <span className={styles.dropBadge} style={{ background: '#F59E0B' }}>{counts.queued}</span>}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Service */}
            <div className={styles.pillWrap}>
              <button
                className={`${styles.pill} ${openFilter === 'service' ? styles.pillOpen : ''} ${serviceFilter !== 'all' ? styles.pillActive : ''}`}
                onClick={() => toggle('service')}
              >
                <span className={styles.pillName}>Service</span>
                {serviceFilter !== 'all' && (
                  <span className={styles.pillVal}>
                    <ServiceIcon name={serviceFilter} />
                    {serviceFilter.toUpperCase()}
                  </span>
                )}
                <ChevronIcon open={openFilter === 'service'} />
              </button>
              {openFilter === 'service' && (
                <div className={styles.dropdown}>
                  <div className={styles.dropTitle}>Filter by Service</div>
                  <div className={styles.dropList}>
                    <button
                      className={`${styles.dropItem} ${serviceFilter === 'all' ? styles.dropItemActive : ''}`}
                      onClick={() => { setServiceFilter('all'); setOpenFilter(null) }}
                    >
                      <span className={styles.dropCheck}>{serviceFilter === 'all' ? '✓' : ''}</span>
                      <span className={styles.dropItemLabel}>All services</span>
                    </button>
                    {services.map((s) => (
                      <button
                        key={s}
                        className={`${styles.dropItem} ${serviceFilter === s ? styles.dropItemActive : ''}`}
                        onClick={() => { setServiceFilter(s); setOpenFilter(null) }}
                      >
                        <span className={styles.dropCheck}>{serviceFilter === s ? '✓' : ''}</span>
                        <ServiceIcon name={s} />
                        <span className={styles.dropItemLabel}>{s.toUpperCase()}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Action */}
            <div className={styles.pillWrap}>
              <button
                className={`${styles.pill} ${openFilter === 'action' ? styles.pillOpen : ''} ${actionFilter !== 'all' ? styles.pillActive : ''}`}
                onClick={() => toggle('action')}
              >
                <span className={styles.pillName}>Action</span>
                {actionFilter !== 'all' && (
                  <span className={styles.pillVal}>{actionFilter.charAt(0).toUpperCase() + actionFilter.slice(1)}</span>
                )}
                <ChevronIcon open={openFilter === 'action'} />
              </button>
              {openFilter === 'action' && (
                <div className={styles.dropdown}>
                  <div className={styles.dropTitle}>Filter by Action</div>
                  <div className={styles.dropList}>
                    <button
                      className={`${styles.dropItem} ${actionFilter === 'all' ? styles.dropItemActive : ''}`}
                      onClick={() => { setActionFilter('all'); setOpenFilter(null) }}
                    >
                      <span className={styles.dropCheck}>{actionFilter === 'all' ? '✓' : ''}</span>
                      <span className={styles.dropItemLabel}>All actions</span>
                    </button>
                    {actions.map((a) => (
                      <button
                        key={a}
                        className={`${styles.dropItem} ${actionFilter === a ? styles.dropItemActive : ''}`}
                        onClick={() => { setActionFilter(a); setOpenFilter(null) }}
                      >
                        <span className={styles.dropCheck}>{actionFilter === a ? '✓' : ''}</span>
                        <span className={styles.dropItemLabel}>{a.charAt(0).toUpperCase() + a.slice(1)}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {anyActive && (
              <button
                className={styles.clearBtn}
                onClick={() => { setStatusFilter('all'); setServiceFilter('all'); setActionFilter('all') }}
              >
                ✕ Clear
              </button>
            )}
          </div>

          <div className={styles.filterRight}>
            <input
              className={styles.searchInput}
              placeholder="Search tasks…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {canCreate && <Link to="/tasks/create" className={styles.createBtn}>+ New Task</Link>}
          </div>
        </div>

        {/* ── Table ──────────────────────────────────────── */}
        <div className={styles.tableScroll}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Task</th>
                <th>Priority</th>
                <th>Status</th>
                <th>Labels</th>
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
                    <div className={styles.taskMeta}>
                      <code className={styles.taskCode}>{task.task_code}</code>
                      {task.pipeline && <span className={styles.pipelinePill}>{task.pipeline.toUpperCase()}</span>}
                    </div>
                  </td>
                  <td><PriorityBadge p={task.priority} /></td>
                  <td><StatusBadge s={task.status} /></td>
                  <td><LabelCatalog labels={task.labels} /></td>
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
                  <td className={styles.metaCell}>{task.elapsed ?? '—'}</td>
                  <td>
                    <Link to={`/tasks/${task.id}`} className={styles.viewLink}>›</Link>
                  </td>
                </tr>
              ))}
              {!loading && filtered.length === 0 && (
                <tr><td colSpan={8} className={styles.emptyCell}>No tasks match the current filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>

      </div>
    </div>
  )
}

/* ── Label catalog ──────────────────────────────────────────── */

const LABEL_COLORS: Record<string, { bg: string; color: string; border: string }> = {
  vault:    { bg: '#FFF7ED', color: '#C2410C', border: '#FED7AA' },
  gitlab:   { bg: '#FFF1F2', color: '#BE123C', border: '#FECDD3' },
  tfe:      { bg: '#F5F3FF', color: '#6D28D9', border: '#DDD6FE' },
  _default: { bg: '#F8FAFC', color: '#475569', border: '#CBD5E1' },
}

function LabelCatalog({ labels }: { labels?: Record<string, unknown> }) {
  if (!labels || Object.keys(labels).length === 0) {
    return <span className={styles.labelEmpty}>—</span>
  }
  const category = labels.category as string | undefined
  const accent = (category ? LABEL_COLORS[category] : undefined) ?? LABEL_COLORS._default
  return (
    <div className={styles.labelGrid}>
      {Object.entries(labels).map(([k, v]) => (
        <span key={k} className={styles.labelPill} style={{ background: accent.bg, borderColor: accent.border }}>
          <span className={styles.labelKey}  style={{ color: accent.color }}>{k}</span>
          <span className={styles.labelSep}>:</span>
          <span className={styles.labelVal}  style={{ color: accent.color }}>{String(v)}</span>
        </span>
      ))}
    </div>
  )
}

/* ── Service helpers ────────────────────────────────────────── */

function ServiceIcon({ name }: { name: string }) {
  const icons: Record<string, string> = { vault: '🔐', gitlab: '🦊', tfe: '⬟' }
  const icon = icons[name]
  if (!icon) return null
  return <span style={{ fontSize: 11, marginRight: 3 }}>{icon}</span>
}

/* ── Status / Priority badges ───────────────────────────────── */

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
    <span style={{ background: bg, color, padding: '3px 10px', borderRadius: 10, fontSize: 11, fontWeight: 600, whiteSpace: 'nowrap' }}>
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

/* ── Helpers ────────────────────────────────────────────────── */

function progressColor(status: TaskStatus) {
  if (status === 'completed') return '#1658D6'
  if (status === 'failed')    return '#EF4444'
  if (status === 'paused')    return '#F59E0B'
  return '#10B981'
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      width="11" height="11" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
      style={{ transition: 'transform .18s', transform: open ? 'rotate(180deg)' : 'none', flexShrink: 0 }}
    >
      <path d="m6 9 6 6 6-6"/>
    </svg>
  )
}
