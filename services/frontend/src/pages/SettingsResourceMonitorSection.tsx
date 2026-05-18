import { useEffect, useMemo, useRef, useState } from 'react'
import {
  CartesianGrid, Legend, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import {
  HistoryPoint, LiveSnapshot, ResourceSample, resourceMonitorService,
} from '@/services/resourceMonitorService'
import styles from './SettingsResourceMonitorSection.module.css'

type SubTab = 'live' | 'history'
type Window = 5 | 15 | 60

const POLL_MS = 10_000

export default function SettingsResourceMonitorSection() {
  const [subTab, setSubTab] = useState<SubTab>('live')
  const [snapshot, setSnapshot] = useState<LiveSnapshot | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    const load = () =>
      resourceMonitorService
        .live()
        .then((data) => { if (alive) { setSnapshot(data); setError(null) } })
        .catch(() => { if (alive) setError('Failed to load live metrics') })

    load()
    const id = setInterval(load, POLL_MS)
    return () => { alive = false; clearInterval(id) }
  }, [])

  return (
    <div className={styles.root}>
      <div className={styles.subTabs}>
        <button
          className={`${styles.subTab} ${subTab === 'live' ? styles.subTabActive : ''}`}
          onClick={() => setSubTab('live')}
        >Live</button>
        <button
          className={`${styles.subTab} ${subTab === 'history' ? styles.subTabActive : ''}`}
          onClick={() => setSubTab('history')}
        >History</button>
        <span style={{ flex: 1 }} />
        {snapshot && subTab === 'live' && (
          <>
            <span className={styles.liveBadge}>LIVE · {POLL_MS / 1000}s</span>
            <span className={styles.timestamp}>{new Date(snapshot.timestamp).toLocaleTimeString()}</span>
          </>
        )}
      </div>

      {error && <div className={styles.error}>{error}</div>}

      {subTab === 'live' && snapshot && (
        <>
          <Group title="MICROSERVICES" rows={snapshot.services} />
          <Group title="INFRASTRUCTURE" rows={snapshot.infra} />
          <Group title={`SUBAGENTS (${snapshot.subagents.length})`} rows={snapshot.subagents} emptyMsg="No active subagents" />
        </>
      )}

      {subTab === 'history' && <HistoryView snapshot={snapshot} />}
    </div>
  )
}

function Group({ title, rows, emptyMsg }: { title: string; rows: ResourceSample[]; emptyMsg?: string }) {
  return (
    <div className={styles.group}>
      <div className={styles.groupTitle}>{title}</div>
      {rows.length === 0 ? (
        <div className={styles.empty}>{emptyMsg ?? 'No data'}</div>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Name</th>
              <th>Status</th>
              <th>CPU</th>
              <th>Memory</th>
              <th>RSS</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.target_name}>
                <td className={styles.nameCell}>{r.target_name}</td>
                <td>{r.down ? <span className={styles.downBadge}>DOWN</span> : <span className={styles.liveBadge}>UP</span>}</td>
                <td><Bar pct={r.cpu_pct} /></td>
                <td><Bar pct={r.mem_pct} /></td>
                <td>{formatBytes(r.mem_bytes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function Bar({ pct }: { pct: number }) {
  const clamped = Math.max(0, Math.min(100, pct))
  return (
    <div className={styles.barWrap}>
      <div className={styles.barTrack}>
        <div className={styles.barFill} style={{ width: `${clamped}%` }} />
      </div>
      <span className={styles.barLabel}>{pct.toFixed(1)}%</span>
    </div>
  )
}

function formatBytes(n: number): string {
  if (!n) return '—'
  const units = ['B', 'KB', 'MB', 'GB']
  let val = n
  let i = 0
  while (val >= 1024 && i < units.length - 1) { val /= 1024; i++ }
  return `${val.toFixed(1)} ${units[i]}`
}

function HistoryView({ snapshot }: { snapshot: LiveSnapshot | null }) {
  const targets = useMemo(() => {
    if (!snapshot) return [] as string[]
    return [
      ...snapshot.services.map((s) => s.target_name),
      ...snapshot.infra.map((s) => s.target_name),
      ...snapshot.subagents.map((s) => s.target_name),
    ]
  }, [snapshot])

  const [target, setTarget] = useState<string>('')
  const [windowMin, setWindowMin] = useState<Window>(15)
  const [points, setPoints] = useState<HistoryPoint[]>([])
  const [loading, setLoading] = useState(false)
  const lastTarget = useRef<string>('')

  useEffect(() => {
    if (!target && targets.length > 0) setTarget(targets[0])
  }, [targets, target])

  useEffect(() => {
    if (!target) return
    let alive = true
    setLoading(true)
    lastTarget.current = target
    resourceMonitorService
      .history(windowMin, target)
      .then((data) => { if (alive && lastTarget.current === target) setPoints(data) })
      .catch(() => { if (alive) setPoints([]) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [target, windowMin])

  const chartData = points.map((p) => ({
    ts: new Date(p.ts).toLocaleTimeString(),
    cpu_pct: p.cpu_pct,
    mem_pct: p.mem_pct,
  }))

  return (
    <>
      <div className={styles.controls}>
        <span className={styles.controlLabel}>Target</span>
        <select
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          style={{ padding: '6px 10px', border: '1px solid var(--color-border)', borderRadius: 6, fontSize: 12 }}
        >
          {targets.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        <span className={styles.controlLabel}>Window</span>
        {[5, 15, 60].map((w) => (
          <button
            key={w}
            className={`${styles.subTab} ${windowMin === w ? styles.subTabActive : ''}`}
            onClick={() => setWindowMin(w as Window)}
          >{w}m</button>
        ))}
      </div>

      <div className={styles.chartWrap}>
        {loading && points.length === 0 ? (
          <div className={styles.empty}>Loading…</div>
        ) : points.length === 0 ? (
          <div className={styles.empty}>No samples in this window yet</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 10, right: 24, left: 0, bottom: 8 }}>
              <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} interval="preserveStartEnd" minTickGap={32} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} unit="%" />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="cpu_pct" name="CPU %" stroke="#1658D6" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="mem_pct" name="Memory %" stroke="#F59E0B" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </>
  )
}
