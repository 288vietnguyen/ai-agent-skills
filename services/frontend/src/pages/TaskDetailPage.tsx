import { useEffect, useRef, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { taskService, TaskDetail, TaskStep } from '@/services/taskService'
import { useTaskWebSocket } from '@/hooks/useTaskWebSocket'
import { useTaskLogs, LogEntry, LogLevel } from '@/hooks/useTaskLogs'
import styles from './TaskDetailPage.module.css'

type Tab = 'overview' | 'logs' | 'artifacts' | 'configuration'

const MOCK_DETAIL: TaskDetail = {
  id: '1', task_code: 'TASK-2847', name: 'Data Pipeline Sync', description: 'Syncs data from source DB to staging.',
  status: 'running', priority: 'high', assigned_agent_id: 'a1', agent_name: 'Agent-01',
  pipeline: 'Data Sync', tags: ['prod', 'scheduled'], timeout_minutes: 30,
  progress_pct: 75, steps_completed: 9, steps_total: 12,
  elapsed: '0:14:32', created_at: '2026-04-19T10:23:00Z', started_at: '2026-04-19T10:23:14Z',
  steps: [
    { id: '1',  step_order: 1,  name: 'Initialize Connection',   status: 'completed', duration_ms: 12000 },
    { id: '2',  step_order: 2,  name: 'Fetch Source Schema',      status: 'completed', duration_ms: 34000 },
    { id: '3',  step_order: 3,  name: 'Validate Schema',          status: 'completed', duration_ms: 8000  },
    { id: '4',  step_order: 4,  name: 'Pull Records (batch 1/4)', status: 'completed', duration_ms: 82000 },
    { id: '5',  step_order: 5,  name: 'Pull Records (batch 2/4)', status: 'completed', duration_ms: 78000 },
    { id: '6',  step_order: 6,  name: 'Pull Records (batch 3/4)', status: 'completed', duration_ms: 91000 },
    { id: '7',  step_order: 7,  name: 'Transform Data',           status: 'completed', duration_ms: 134000},
    { id: '8',  step_order: 8,  name: 'Validate Output',          status: 'completed', duration_ms: 44000 },
    { id: '9',  step_order: 9,  name: 'Write to Staging DB',      status: 'completed', duration_ms: 75000 },
    { id: '10', step_order: 10, name: 'Run Quality Checks',       status: 'running',   duration_ms: null  },
    { id: '11', step_order: 11, name: 'Sync to Production',       status: 'pending',   duration_ms: null  },
    { id: '12', step_order: 12, name: 'Finalize and Log',         status: 'pending',   duration_ms: null  },
  ],
  resources: { cpu_pct: 58, mem_pct: 67, disk_io_mbps: 12.4, net_mbps: 3.2 },
}

const MOCK_LOGS: LogEntry[] = [
  { timestamp: '10:23:14', level: 'INFO', message: 'Initializing task TASK-2847' },
  { timestamp: '10:23:26', level: 'INFO', message: 'Connection established to source DB' },
  { timestamp: '10:24:00', level: 'INFO', message: 'Schema fetched: 42 tables' },
  { timestamp: '10:24:08', level: 'INFO', message: 'Schema validation passed' },
  { timestamp: '10:25:30', level: 'INFO', message: 'Batch 1/4 pulled: 12,450 records' },
  { timestamp: '10:26:48', level: 'INFO', message: 'Batch 3/4 pulled: 11,880 records' },
  { timestamp: '10:29:02', level: 'WARN', message: 'Transform: 3 null fields coerced' },
  { timestamp: '10:31:16', level: 'INFO', message: 'Staging write complete (48,231 rows)' },
  { timestamp: '10:37:46', level: 'STEP', message: 'Running quality checks...' },
  { timestamp: '10:37:46', level: 'LIVE', message: 'Checking row count integrity  █' },
]

export default function TaskDetailPage() {
  const { id = '1' } = useParams()
  const navigate = useNavigate()
  const [task, setTask] = useState<TaskDetail>(MOCK_DETAIL)
  const [tab, setTab] = useState<Tab>('overview')
  const logRef = useRef<HTMLDivElement>(null)

  const wsEvent = useTaskWebSocket(id)
  const streamLogs = useTaskLogs(id, tab === 'logs')
  const logs = streamLogs.length > 0 ? streamLogs : MOCK_LOGS

  useEffect(() => {
    taskService.get(id).then(setTask).catch(() => {})
  }, [id])

  useEffect(() => {
    if (!wsEvent) return
    setTask((prev) => ({
      ...prev,
      status: wsEvent.status ?? prev.status,
      progress_pct: wsEvent.progress_pct ?? prev.progress_pct,
      steps_completed: wsEvent.steps_completed ?? prev.steps_completed,
    }))
  }, [wsEvent])

  useEffect(() => {
    if (tab === 'logs') logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: 'smooth' })
  }, [logs, tab])

  const handleStop = async () => {
    await taskService.stop(id).catch(() => {})
    setTask((prev) => ({ ...prev, status: 'cancelled' }))
  }

  const handleRerun = async () => {
    const newTask = await taskService.rerun(id).catch(() => null)
    if (newTask) navigate(`/tasks/${newTask.id}`)
  }

  return (
    <div className={styles.root}>
      {/* ── Page header ─────────────────────────────────────── */}
      <div className={styles.header}>
        <div className={styles.headerLeft}>
          <p className={styles.breadcrumb}>
            <Link to="/tasks">Task Queue</Link>  ›  {task.task_code}
          </p>
          <div className={styles.titleRow}>
            <h1 className={styles.title}>{task.name}</h1>
            <StatusBadge status={task.status} />
            <PriorityBadge priority={task.priority} />
          </div>
        </div>
        <div className={styles.headerActions}>
          {(task.status === 'running' || task.status === 'queued') && (
            <button className={styles.btnStop} onClick={handleStop}>⏹ Stop</button>
          )}
          <button className={styles.btnRerun} onClick={handleRerun}>↺ Re-run</button>
        </div>
      </div>

      {/* ── Tab bar ─────────────────────────────────────────── */}
      <div className={styles.tabBar}>
        {(['overview', 'logs', 'artifacts', 'configuration'] as Tab[]).map((t) => (
          <button
            key={t}
            className={`${styles.tab} ${tab === t ? styles.tabActive : ''}`}
            onClick={() => setTab(t)}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {/* ── Content ─────────────────────────────────────────── */}
      {tab === 'overview' && (
        <div className={styles.overviewGrid}>
          {/* Left column */}
          <div className={styles.leftCol}>
            <MetaCard task={task} />
            <ProgressCard task={task} />
            <StepsCard steps={task.steps} />
          </div>

          {/* Right column */}
          <div className={styles.rightCol}>
            <AgentCard agentName={task.agent_name} />
            <ResourceCard resources={task.resources} />
            <LogTerminal logs={MOCK_LOGS} ref={logRef} />
          </div>
        </div>
      )}

      {tab === 'logs' && (
        <div className={styles.logsFullPage}>
          <LogTerminal logs={logs} ref={logRef} fullPage />
        </div>
      )}

      {tab === 'artifacts' && <PlaceholderTab label="Artifacts" />}
      {tab === 'configuration' && <PlaceholderTab label="Configuration" />}
    </div>
  )
}

/* ── Sub-components ─────────────────────────────────────────── */

function MetaCard({ task }: { task: TaskDetail }) {
  return (
    <div className={styles.card}>
      <div className={styles.cardHeader}>Task Metadata</div>
      <div className={styles.metaGrid}>
        <MetaItem label="TASK ID" value={task.task_code} />
        <MetaItem label="AGENT" value={task.agent_name ?? '—'} />
        <MetaItem label="PIPELINE" value={task.pipeline ?? '—'} />
        <MetaItem label="CREATED" value={new Date(task.created_at).toLocaleString()} />
        <MetaItem label="TIMEOUT" value={`${task.timeout_minutes} min`} />
        <MetaItem label="TAGS" value={(task.tags ?? []).join(', ') || '—'} />
      </div>
    </div>
  )
}

function MetaItem({ label, value }: { label: string; value: string }) {
  return (
    <div className={styles.metaItem}>
      <span className={styles.metaLabel}>{label}</span>
      <span className={styles.metaValue}>{value}</span>
    </div>
  )
}

function ProgressCard({ task }: { task: TaskDetail }) {
  return (
    <div className={styles.card}>
      <div className={styles.progressHeader}>
        <span className={styles.cardHeaderText}>Overall Progress</span>
        <span className={styles.progressPct}>{task.progress_pct}%</span>
      </div>
      <div className={styles.progressTrack}>
        <div className={styles.progressFill} style={{ width: `${task.progress_pct}%` }} />
      </div>
      <p className={styles.progressMeta}>
        {task.steps_completed} of {task.steps_total} steps completed · {task.elapsed} elapsed
      </p>
    </div>
  )
}

function fmtDuration(ms: number): string {
  const s = Math.round(ms / 1000)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
}

function StepsCard({ steps }: { steps: TaskStep[] }) {
  return (
    <div className={`${styles.card} ${styles.stepsCard}`}>
      <div className={styles.cardHeader}>
        Execution Steps
        <span className={styles.stepsCount}>{steps.length} steps</span>
      </div>
      <div className={styles.stepsList}>
        {steps.map((step, i) => {
          const durationLabel = step.duration_ms != null ? fmtDuration(step.duration_ms) : '—'
          const isRunning = step.status === 'running'
          return (
            <div
              key={step.step_order}
              className={`${styles.stepRow} ${isRunning ? styles.stepRowActive : ''}`}
            >
              <div className={styles.stepConnector}>
                <StepIcon status={step.status} />
                {i < steps.length - 1 && <div className={styles.connectorLine} />}
              </div>
              <span className={`${styles.stepName} ${step.status === 'pending' ? styles.stepPending : ''} ${isRunning ? styles.stepRunning : ''}`}>
                {step.name}
              </span>
              <span className={`${styles.stepDuration} ${isRunning ? styles.stepDurationRunning : ''}`}>
                {isRunning ? 'running…' : durationLabel}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function StepIcon({ status }: { status: string }) {
  if (status === 'completed') return <div className={`${styles.stepIcon} ${styles.stepIconDone}`}>✓</div>
  if (status === 'running')   return <div className={`${styles.stepIcon} ${styles.stepIconRunning}`}><span className={styles.dot} /></div>
  if (status === 'failed')    return <div className={`${styles.stepIcon} ${styles.stepIconFailed}`}>✗</div>
  return <div className={`${styles.stepIcon} ${styles.stepIconPending}`} />
}

function AgentCard({ agentName }: { agentName?: string }) {
  const name = agentName ?? '—'
  const initials = name !== '—' ? name.slice(0, 2).toUpperCase() : '??'
  return (
    <div className={styles.card}>
      <div className={styles.cardHeader}>Assigned Agent</div>
      <div className={styles.agentRow}>
        <div className={styles.agentAvatar}>{initials}</div>
        <div>
          <div className={styles.agentName}>{name}</div>
          <div className={styles.agentMeta}>Active · 3 tasks running</div>
        </div>
        <span className={styles.onlineBadge}>● Online</span>
      </div>
    </div>
  )
}

function ResourceCard({ resources }: { resources: TaskDetail['resources'] }) {
  const cpuBars = [11, 10, 15, 17, 13, 14, 18, 19, 17, 16]
  const memBars = [18, 18, 18, 18, 18, 18, 19, 19, 18, 18]
  const r = resources ?? {}
  return (
    <div className={styles.card}>
      <div className={styles.resourceHeader}>
        <span className={styles.cardHeaderText}>Resource Usage</span>
        <span className={styles.liveTag}>Live</span>
      </div>
      <div className={styles.resourceRow}>
        <span className={styles.resourceLabel}>CPU</span>
        <div className={styles.miniBarChart}>
          {cpuBars.map((h, i) => <div key={i} className={styles.miniBar} style={{ height: h, background: '#1658D6' }} />)}
        </div>
        <span className={styles.resourceVal} style={{ color: '#1658D6' }}>{r.cpu_pct ?? '—'}%</span>
      </div>
      <div className={styles.resourceRow}>
        <span className={styles.resourceLabel}>MEM</span>
        <div className={styles.miniBarChart}>
          {memBars.map((h, i) => <div key={i} className={styles.miniBar} style={{ height: h, background: '#8B5CF6' }} />)}
        </div>
        <span className={styles.resourceVal} style={{ color: '#8B5CF6' }}>{r.mem_pct ?? '—'}%</span>
      </div>
      <div className={styles.resourceStats}>
        <div className={styles.resourceStat}>
          <span className={styles.resourceStatLabel}>DISK I/O</span>
          <span className={styles.resourceStatVal}>{r.disk_io_mbps ?? '—'} MB/s</span>
        </div>
        <div className={styles.resourceStat}>
          <span className={styles.resourceStatLabel}>NETWORK</span>
          <span className={styles.resourceStatVal}>{r.net_mbps ?? '—'} MB/s</span>
        </div>
      </div>
    </div>
  )
}

const LOG_COLORS: Record<LogLevel, string> = {
  INFO:  '#10B981',
  WARN:  '#F59E0B',
  ERROR: '#EF4444',
  STEP:  '#60A5FA',
  LIVE:  '#60A5FA',
}

const LogTerminal = ({ logs, fullPage }: { logs: LogEntry[]; fullPage?: boolean; ref?: React.Ref<HTMLDivElement> }) => {
  const ref = useRef<HTMLDivElement>(null)
  return (
    <div className={`${styles.terminal} ${fullPage ? styles.terminalFull : ''}`}>
      <div className={styles.terminalBar}>
        <span className={styles.terminalDot} style={{ background: '#EF4444' }} />
        <span className={styles.terminalDot} style={{ background: '#F59E0B' }} />
        <span className={styles.terminalDot} style={{ background: '#10B981' }} />
        <span className={styles.terminalTitle}>Live Log · TASK-2847</span>
      </div>
      <div className={styles.terminalBody} ref={ref}>
        {logs.map((log, i) => (
          <div key={i} className={styles.logLine}>
            <span className={styles.logTs}>[{log.timestamp}]</span>
            <span className={styles.logLevel} style={{ color: LOG_COLORS[log.level] }}>{log.level}</span>
            <span className={styles.logMsg}>{log.message}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function PlaceholderTab({ label }: { label: string }) {
  return (
    <div className={styles.placeholder}>
      <p>{label} content coming soon.</p>
    </div>
  )
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { bg: string; color: string; dot?: string }> = {
    running:   { bg: '#ECFDF5', color: '#065F46', dot: '#10B981' },
    queued:    { bg: '#EFF6FF', color: '#1D4ED8' },
    paused:    { bg: '#FFFBEB', color: '#92400E' },
    completed: { bg: '#EFF6FF', color: '#1D4ED8' },
    failed:    { bg: '#FEF2F2', color: '#DC2626' },
    cancelled: { bg: '#F1F5F9', color: '#475569' },
  }
  const { bg, color, dot } = map[status] ?? { bg: '#F1F5F9', color: '#475569' }
  return (
    <span style={{ background: bg, color, padding: '4px 12px', borderRadius: 11, fontSize: 10, fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 5 }}>
      {dot && <span style={{ width: 8, height: 8, borderRadius: '50%', background: dot, display: 'inline-block' }} />}
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  )
}

function PriorityBadge({ priority }: { priority: string }) {
  const map: Record<string, { bg: string; color: string }> = {
    high:   { bg: '#FEF3C7', color: '#92400E' },
    medium: { bg: '#FFFBEB', color: '#92400E' },
    low:    { bg: '#ECFDF5', color: '#065F46' },
  }
  const { bg, color } = map[priority] ?? { bg: '#F1F5F9', color: '#475569' }
  return (
    <span style={{ background: bg, color, padding: '4px 12px', borderRadius: 11, fontSize: 10, fontWeight: 600 }}>
      ⚑  {priority.charAt(0).toUpperCase() + priority.slice(1)}
    </span>
  )
}
