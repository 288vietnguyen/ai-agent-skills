import { useEffect, useRef, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { taskService, TaskDetail } from '@/services/taskService'
import styles from './TaskRerunPage.module.css'

const SUGGESTIONS = ['rerun', 'hotfix', 'manual', 'reviewed', 'debug']

export default function TaskRerunPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()

  const [original, setOriginal] = useState<TaskDetail | null>(null)
  const [request, setRequest]   = useState('')
  const [notes, setNotes]       = useState('')
  const [tags, setTags]         = useState<string[]>([])
  const [tagInput, setTagInput] = useState('')
  const [loading, setLoading]   = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [newCode, setNewCode]   = useState('')
  const tagsEndRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    taskService.get(id).then((task) => {
      setOriginal(task)
      setRequest(task.description ?? '')
      setTags(task.tags ?? [])
    }).catch(() => {})
  }, [id])

  const origRequest = original?.description ?? ''
  const reqChanged  = request !== origRequest
  const charCount   = request.length

  const addTag = (name: string) => {
    const n = name.trim().replace(/\s+/g, '-').toLowerCase()
    if (!n || tags.includes(n)) return
    setTags((prev) => [...prev, n])
  }
  const removeTag = (t: string) => setTags((prev) => prev.filter((x) => x !== t))

  const handleTagKey = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if ((e.key === 'Enter' || e.key === ',') && tagInput.trim()) {
      e.preventDefault()
      addTag(tagInput)
      setTagInput('')
    } else if (e.key === 'Backspace' && !tagInput && tags.length) {
      setTags((prev) => prev.slice(0, -1))
    }
  }

  const handleSubmit = async () => {
    if (!original || loading || submitted) return
    setLoading(true)
    try {
      const task = await taskService.create({
        name:            original.name,
        description:     request || undefined,
        priority:        original.priority,
        timeout_minutes: original.timeout_minutes,
        pipeline:        original.pipeline || undefined,
        tags,
        labels: {
          ...(original.labels ?? {}),
          rerun_from:   original.task_code,
          rerun_notes:  notes || undefined,
        } as Record<string, string>,
      })
      setNewCode(task.task_code)
      setSubmitted(true)
      setTimeout(() => navigate(`/tasks/${task.id}`), 900)
    } catch {
      setLoading(false)
    }
  }

  return (
    <div className={styles.root}>

      {/* ── Topbar ─────────────────────────────────────────── */}
      <div className={styles.topbar}>
        <div className={styles.titleWrap}>
          <div className={styles.crumb}>
            <Link to="/tasks">Task Queue</Link>{'  ›  '}
            <Link to={`/tasks/${id}`}><code>{original?.task_code ?? '…'}</code></Link>
            {'  ›  '}<span>Re-run</span>
          </div>
          <div className={styles.titleRow}>
            <h1 className={styles.title}>Re-run task</h1>
            <span className={styles.chip}>
              <span className={styles.chipLed} />
              New run from {original?.task_code ?? '…'}
            </span>
          </div>
        </div>
      </div>

      {/* ── Scroll area ─────────────────────────────────────── */}
      <div className={styles.scroll}>
        <div className={styles.content}>

          {/* Hero */}
          <div className={styles.hero}>
            <div className={styles.heroIco}>
              <RefreshIcon size={18} />
            </div>
            <div className={styles.heroBody}>
              <h2 className={styles.heroTitle}>
                Re-run&nbsp;
                <code className={styles.heroCode}>{original?.task_code} · {original?.name}</code>
              </h2>
              <p className={styles.heroDesc}>
                Submit a new run using the original request as a starting point. Edit any inputs below — the original task remains untouched and you can track the new run separately.
              </p>
            </div>
          </div>

          {/* Two-column grid */}
          <div className={styles.grid}>

            {/* ── Left: Form ───────────────────────────────── */}
            <div className={styles.formCol}>

              <section className={styles.card}>
                <div className={styles.cardHead}>
                  <span className={styles.cardTitle}>Request</span>
                  <div className={styles.spacer} />
                  <span className={styles.cardSub}>Edit the request for this re-run</span>
                </div>

                {/* Request field */}
                <div className={`${styles.fieldBlock} ${reqChanged ? styles.fieldChanged : ''}`}>
                  <div className={styles.fieldLabelRow}>
                    <label className={styles.fieldLabel}>
                      User request <span className={styles.req}>*</span>
                    </label>
                    <div className={styles.spacer} />
                    <button
                      type="button"
                      className={styles.btnReset}
                      onClick={() => setRequest(origRequest)}
                      disabled={!reqChanged}
                    >
                      <RefreshIcon size={10} /> Reset to original
                    </button>
                  </div>
                  <textarea
                    className={styles.textarea}
                    value={request}
                    onChange={(e) => setRequest(e.target.value)}
                    rows={9}
                  />
                  <div className={styles.fieldHint}>
                    <InfoIcon />
                    <span>
                      Matches the <code>REQUEST</code> field on the task detail. The new run will be created from this message.
                    </span>
                    <div className={styles.spacer} />
                    <span className={styles.charCount}>{charCount} chars</span>
                  </div>
                </div>

                {/* Notes field */}
                <div className={styles.fieldBlock} style={{ borderTop: '1px solid var(--color-divider)' }}>
                  <label className={styles.fieldLabel}>
                    Notes
                    <span className={styles.fieldSub}> — Optional · why this re-run?</span>
                  </label>
                  <textarea
                    className={styles.textarea}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder='e.g. "Re-running after fix in transform step for null coercion."'
                    rows={3}
                  />
                </div>
              </section>

            </div>

            {/* ── Right: Rail ──────────────────────────────── */}
            <aside className={styles.rail}>

              {/* Summary */}
              <section className={styles.card}>
                <div className={styles.cardHead}>
                  <span className={styles.cardTitle}>Run summary</span>
                </div>
                <div className={styles.summaryBody}>
                  <SummaryRow label="Task"     value={original?.name ?? '—'} />
                  <SummaryRow label="Based on" value={<code className={styles.mono}>{original?.task_code ?? '…'}</code>} />
                  <SummaryRow label="Priority" value={original?.priority ?? '—'} />
                  <SummaryRow label="Timeout"  value={`${original?.timeout_minutes ?? 30} min`} />
                  <SummaryRow label="Starts"   value="Immediately" />
                  <SummaryRow
                    label="Request"
                    value={`${charCount} chars`}
                    changed={reqChanged}
                  />
                </div>
              </section>

              {/* Tags */}
              <section className={styles.card}>
                <div className={styles.cardHead}>
                  <span className={styles.cardTitle}>Tags</span>
                  <div className={styles.spacer} />
                  <span className={styles.cardSub}>{tags.length} {tags.length === 1 ? 'tag' : 'tags'}</span>
                </div>
                <div className={styles.tagsBody}>
                  <div className={styles.tagField} onClick={() => tagsEndRef.current?.focus()}>
                    {tags.map((t) => (
                      <span key={t} className={styles.tagPill}>
                        {t}
                        <button type="button" onClick={(e) => { e.stopPropagation(); removeTag(t) }}>×</button>
                      </span>
                    ))}
                    <input
                      ref={tagsEndRef}
                      className={styles.tagInput}
                      value={tagInput}
                      onChange={(e) => setTagInput(e.target.value)}
                      onKeyDown={handleTagKey}
                      placeholder={tags.length === 0 ? 'Add a tag…' : ''}
                    />
                  </div>
                  <div className={styles.suggestions}>
                    <span className={styles.sugLabel}>Suggested:</span>
                    {SUGGESTIONS.filter((s) => !tags.includes(s)).map((s) => (
                      <button
                        key={s}
                        type="button"
                        className={styles.sugBtn}
                        onClick={() => addTag(s)}
                      >
                        + {s}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              {/* Actions */}
              <div className={styles.actions}>
                <Link to={`/tasks/${id}`} className={styles.btnGhost}>Cancel</Link>
                <button
                  className={`${styles.btnPrimary} ${submitted ? styles.btnSubmitted : ''}`}
                  onClick={handleSubmit}
                  disabled={loading || submitted || !request.trim()}
                >
                  {submitted
                    ? <>✓ Submitted</>
                    : loading
                      ? <>Submitting…</>
                      : <><PlayIcon /> Run now</>
                  }
                </button>
              </div>

            </aside>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ── Sub-components ──────────────────────────────────────── */

function SummaryRow({ label, value, changed }: {
  label: string
  value: React.ReactNode
  changed?: boolean
}) {
  return (
    <div className={`${styles.sRow} ${changed ? styles.sRowChanged : ''}`}>
      <span className={styles.sKey}>{label}</span>
      <span className={styles.sVal}>
        {changed && <span className={styles.sChangedDot}>●</span>}
        {value}
      </span>
    </div>
  )
}

/* ── Icons ───────────────────────────────────────────────── */

function RefreshIcon({ size = 14 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
      style={{ verticalAlign: -2 }}>
      <path d="M21 12a9 9 0 1 1-3-6.7L21 8"/>
      <path d="M21 3v5h-5"/>
    </svg>
  )
}

function PlayIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"
      stroke="none" style={{ verticalAlign: -1 }}>
      <path d="m6 4 14 8-14 8Z"/>
    </svg>
  )
}

function InfoIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
      style={{ verticalAlign: -1, flexShrink: 0, color: 'var(--color-text-muted)' }}>
      <circle cx="12" cy="12" r="10"/>
      <path d="M12 16v-4"/><path d="M12 8h.01"/>
    </svg>
  )
}
