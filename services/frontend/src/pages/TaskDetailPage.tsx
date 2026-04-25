import { useEffect, useRef, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { taskService, TaskDetail, TaskStep } from '@/services/taskService'
import { useTaskWebSocket } from '@/hooks/useTaskWebSocket'
import { useTaskLogs, LogEntry, LogLevel } from '@/hooks/useTaskLogs'
import styles from './TaskDetailPage.module.css'

type Tab = 'overview' | 'logs'

const EMPTY: TaskDetail = {
  id: '', task_code: '…', name: 'Loading…', description: '',
  status: 'queued', priority: 'medium', pipeline: '', tags: [], timeout_minutes: 30,
  progress_pct: 0, steps_completed: 0, steps_total: 0,
  created_at: new Date().toISOString(), steps: [],
}

export default function TaskDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [task, setTask] = useState<TaskDetail>(EMPTY)
  const [tab, setTab] = useState<Tab>('overview')
  const [tailing, setTailing] = useState(true)
  const logBodyRef = useRef<HTMLDivElement>(null)

  const wsEvent = useTaskWebSocket(id)
  const logs = useTaskLogs(id, true)

  useEffect(() => { taskService.get(id).then(setTask).catch(() => {}) }, [id])

  // Poll every 3s while running — catches step updates WebSocket may miss
  useEffect(() => {
    if (task.status !== 'running') return
    const poll = setInterval(() => {
      taskService.get(id).then(setTask).catch(() => {})
    }, 3000)
    return () => clearInterval(poll)
  }, [id, task.status])

  useEffect(() => {
    if (!wsEvent) return
    if (wsEvent.type === 'status_changed') {
      // Re-fetch full task when it starts running so we get pre-created steps
      if (wsEvent.status === 'running') {
        taskService.get(id).then(setTask).catch(() => {})
      } else {
        setTask((prev) => ({
          ...prev,
          status:          wsEvent.status          ?? prev.status,
          progress_pct:    wsEvent.progress_pct    ?? prev.progress_pct,
          steps_completed: wsEvent.steps_completed ?? prev.steps_completed,
        }))
      }
    } else if (wsEvent.type === 'step_update' && wsEvent.step_id) {
      setTask((prev) => ({
        ...prev,
        steps: prev.steps.map((s) =>
          s.id === wsEvent.step_id
            ? { ...s, status: (wsEvent.step_status ?? s.status) as typeof s.status }
            : s
        ),
      }))
    }
  }, [wsEvent, id])

  useEffect(() => {
    if (tailing) logBodyRef.current?.scrollTo({ top: logBodyRef.current.scrollHeight })
  }, [logs, tailing])

  const handleExecute = async () => {
    const updated = await taskService.execute(id).catch(() => null)
    if (updated) setTask(updated as unknown as TaskDetail)
  }
  const handleStop = async () => {
    await taskService.stop(id).catch(() => {})
    setTask((prev) => ({ ...prev, status: 'cancelled' }))
  }
  const handleRerun = async () => {
    const newTask = await taskService.rerun(id).catch(() => null)
    if (newTask) navigate(`/tasks/${newTask.id}`)
  }
  const handleCopyId = () => navigator.clipboard.writeText(task.task_code).catch(() => {})

  const isLive = task.status === 'running'

  return (
    <div className={styles.root}>

      {/* ── Topbar ──────────────────────────────────────────── */}
      <div className={styles.topbar}>
        <div className={styles.titleWrap}>
          <div className={styles.crumb}>
            <Link to="/tasks">Task Queue</Link>{'  ›  '}
            <code>{task.task_code}</code>
          </div>
          <div className={styles.titleRow}>
            <h1 className={styles.title}>{task.name}</h1>
            <StatusChip status={task.status} />
            <PriorityChip priority={task.priority} />
          </div>
        </div>
        <div className={styles.spacer} />
        <div className={styles.headerActions}>
          <button className={styles.btnGhost} onClick={handleCopyId}>
            <CopyIcon /> Copy ID
          </button>
          {(task.status === 'queued' || task.status === 'failed') && (
            <button className={styles.btnExecute} onClick={handleExecute}>▶ Execute</button>
          )}
          {(task.status === 'running' || task.status === 'paused') && (
            <button className={styles.btnDanger} onClick={handleStop}>
              <StopIcon /> Stop
            </button>
          )}
          <button className={styles.btnPrimary} onClick={handleRerun}>
            <RefreshIcon /> Re-run
          </button>
        </div>
      </div>

      {/* ── Tab bar ─────────────────────────────────────────── */}
      <div className={styles.tabbar}>
        {(['overview', 'logs'] as Tab[]).map((t) => (
          <button
            key={t}
            className={`${styles.tab} ${tab === t ? styles.tabActive : ''}`}
            onClick={() => setTab(t)}
          >
            {t === 'logs' ? (
              <>Logs {logs.length > 0 && <span className={`${styles.tabCount} ${tab === 'logs' ? styles.tabCountActive : ''}`}>{logs.length}</span>}</>
            ) : 'Overview'}
          </button>
        ))}
        <div className={styles.spacer} />
        {isLive && (
          <span className={styles.liveIndicator}>
            <span className={styles.liveDot} /> Live · streaming
          </span>
        )}
      </div>

      {/* ── Overview ────────────────────────────────────────── */}
      {tab === 'overview' && (
        <div className={styles.content}>
          {/* Full-width metadata card */}
          <section className={styles.card} style={{ marginBottom: 16 }}>
            <div className={styles.cardHead}>
              <span className={styles.cardTitle}>Task Metadata</span>
            </div>
            <div className={styles.metaGrid}>
              <div className={styles.metaCell}>
                <div className={styles.metaKey}>TASK ID</div>
                <div className={styles.metaVal}><code>{task.task_code}</code></div>
              </div>
              <div className={styles.metaCell}>
                <div className={styles.metaKey}>PIPELINE</div>
                <div className={styles.metaVal}>{task.pipeline || '—'}</div>
              </div>
              <div className={styles.metaCell}>
                <div className={styles.metaKey}>CREATED</div>
                <div className={styles.metaVal}>{fmtDate(task.created_at)}</div>
              </div>
              <div className={styles.metaCell}>
                <div className={styles.metaKey}>TIMEOUT</div>
                <div className={styles.metaVal}>{task.timeout_minutes} min</div>
              </div>
              <div className={styles.metaCell}>
                <div className={styles.metaKey}>PRIORITY</div>
                <div className={styles.metaVal}>{task.priority}</div>
              </div>
              {task.description && (
                <div className={`${styles.metaCell} ${styles.metaCellFull}`}>
                  <div className={styles.metaKey}>REQUEST</div>
                  <div className={`${styles.metaVal} ${styles.metaValBlock}`}>{task.description}</div>
                </div>
              )}
              {(task.tags ?? []).length > 0 && (
                <div className={`${styles.metaCell} ${styles.metaCellFull}`}>
                  <div className={styles.metaKey}>TAGS</div>
                  <div className={`${styles.metaVal} ${styles.metaValTags}`}>
                    {(task.tags ?? []).map((tag) => (
                      <span key={tag} className={styles.tagPill}>{tag}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Two-column grid */}
          <div className={styles.grid}>
            <div className={styles.col}>
              <ProgressCard task={task} />
              <StepsCard steps={task.steps} />
            </div>
            <div className={styles.col}>
              <LogTerminal
                logs={logs}
                taskCode={task.task_code}
                tailing={tailing}
                onToggleTail={() => setTailing((v) => !v)}
                bodyRef={logBodyRef}
              />
            </div>
          </div>
        </div>
      )}

      {/* ── Logs tab (full terminal) ─────────────────────────── */}
      {tab === 'logs' && (
        <div className={styles.logsPage}>
          <LogTerminal
            logs={logs}
            taskCode={task.task_code}
            tailing={tailing}
            onToggleTail={() => setTailing((v) => !v)}
            bodyRef={logBodyRef}
            full
          />
        </div>
      )}
    </div>
  )
}

/* ── Helpers ────────────────────────────────────────────────── */

function fmtDate(iso: string) {
  const d = new Date(iso)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function fmtDuration(ms: number) {
  const s = Math.round(ms / 1000)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
}

/* ── Sub-components ─────────────────────────────────────────── */

function ProgressCard({ task }: { task: TaskDetail }) {
  return (
    <section className={styles.card}>
      <div className={styles.progressWrap}>
        <div className={styles.progressHead}>
          <span>Overall Progress</span>
          <span className={styles.progressPct}>{task.progress_pct}%</span>
        </div>
        <div className={styles.bar}>
          <i style={{ width: `${task.progress_pct}%` }} />
        </div>
        <div className={styles.progressFoot}>
          {task.steps_completed} of {task.steps_total} steps completed
          {task.elapsed ? `  ·  ${task.elapsed} elapsed` : ''}
        </div>
      </div>
    </section>
  )
}

function StepsCard({ steps }: { steps: TaskStep[] }) {
  return (
    <section className={styles.card}>
      <div className={styles.cardHead}>
        <span className={styles.cardTitle}>Execution Steps</span>
        <div className={styles.spacer} />
        <span className={styles.cardSub}>{steps.length} steps</span>
      </div>
      <ul className={styles.steps}>
        {steps.map((step) => {
          const cls = step.status === 'completed' ? styles.stepDone
            : step.status === 'running'   ? styles.stepCurrent
            : step.status === 'failed'    ? styles.stepFailed
            : styles.stepPending
          const dur = step.duration_ms != null ? fmtDuration(step.duration_ms)
            : step.status === 'running'   ? 'running…'
            : '—'
          return (
            <li key={step.id} className={`${styles.step} ${cls}`}>
              <StepBullet status={step.status} />
              <span className={styles.stepLabel}>{step.name}</span>
              <span className={styles.stepDur}>{dur}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function StepBullet({ status }: { status: string }) {
  if (status === 'completed') return (
    <span className={`${styles.bullet} ${styles.bulletDone}`}>
      <CheckIcon />
    </span>
  )
  if (status === 'running') return (
    <span className={`${styles.bullet} ${styles.bulletCurrent}`} />
  )
  if (status === 'failed') return (
    <span className={`${styles.bullet} ${styles.bulletFailed}`}>✗</span>
  )
  return <span className={`${styles.bullet} ${styles.bulletPending}`}><span className={styles.bulletDot} /></span>
}

const LOG_LEVEL_CLASS: Record<LogLevel, string> = {
  INFO:  'info',
  WARN:  'warn',
  ERROR: 'err',
  STEP:  'step',
  LIVE:  'live',
}

function LogTerminal({
  logs, taskCode, tailing, onToggleTail, bodyRef, full,
}: {
  logs: LogEntry[]
  taskCode: string
  tailing: boolean
  onToggleTail: () => void
  bodyRef: React.RefObject<HTMLDivElement>
  full?: boolean
}) {
  return (
    <div className={`${styles.term} ${full ? styles.termFull : ''}`}>
      <div className={styles.termHead}>
        <div className={styles.termDots}>
          <i style={{ background: '#EF4444' }} />
          <i style={{ background: '#F59E0B' }} />
          <i style={{ background: '#10B981' }} />
        </div>
        <div className={styles.termTitle}>Live Log  ·  {taskCode}</div>
        <div className={styles.termActions}>
          <button
            className={`${styles.termBtn} ${tailing ? styles.termBtnOn : ''}`}
            onClick={onToggleTail}
          >
            ● Tail
          </button>
        </div>
      </div>
      <div className={`${styles.log} ${full ? styles.logFull : ''}`} ref={bodyRef}>
        {logs.map((entry, i) => {
          const lvCls = LOG_LEVEL_CLASS[entry.level] ?? 'info'
          const isLive = entry.level === 'LIVE'
          return (
            <div key={i} className={`${styles.ln} ${isLive ? styles.lnLive : ''}`}>
              <span className={styles.logTs}>[{entry.timestamp}]</span>
              <span className={`${styles.logLv} ${styles['lv_' + lvCls]}`}>{entry.level}</span>
              <span className={styles.logMsg}>{entry.message}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

/* ── Status / Priority chips ────────────────────────────────── */

function StatusChip({ status }: { status: string }) {
  const isRunning = status === 'running'
  const map: Record<string, { bg: string; color: string; border: string }> = {
    running:   { bg: '#ECFDF5', color: '#065F46', border: '#A7F3D0' },
    queued:    { bg: '#EFF6FF', color: '#1D4ED8', border: '#BFDBFE' },
    paused:    { bg: '#FFFBEB', color: '#92400E', border: '#FDE68A' },
    completed: { bg: '#EFF6FF', color: '#1D4ED8', border: '#BFDBFE' },
    failed:    { bg: '#FEF2F2', color: '#B91C1C', border: '#FECACA' },
    cancelled: { bg: '#F1F5F9', color: '#475569', border: '#E2E8F0' },
  }
  const { bg, color, border } = map[status] ?? map.cancelled
  return (
    <span className={styles.chip} style={{ background: bg, color, borderColor: border }}>
      {isRunning && <span className={styles.chipLed} />}
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  )
}

function PriorityChip({ priority }: { priority: string }) {
  const map: Record<string, { bg: string; color: string; border: string }> = {
    high:   { bg: '#FEF3C7', color: '#92400E', border: '#FDE68A' },
    medium: { bg: '#FFFBEB', color: '#92400E', border: '#FDE68A' },
    low:    { bg: '#ECFDF5', color: '#065F46', border: '#A7F3D0' },
  }
  const { bg, color, border } = map[priority] ?? map.medium
  return (
    <span className={styles.chip} style={{ background: bg, color, borderColor: border }}>
      ⚑ {priority.charAt(0).toUpperCase() + priority.slice(1)}
    </span>
  )
}

/* ── Inline SVG icons ───────────────────────────────────────── */

function StopIcon() {
  return <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" style={{ verticalAlign: -1 }}><rect x="6" y="6" width="12" height="12" rx="1"/></svg>
}
function RefreshIcon() {
  return <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" style={{ verticalAlign: -1 }}><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>
}
function CopyIcon() {
  return <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" style={{ verticalAlign: -1 }}><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
}
function CheckIcon() {
  return <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
}
