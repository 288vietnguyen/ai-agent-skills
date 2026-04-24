import { FormEvent, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { taskService, CreateTaskPayload, TaskPriority } from '@/services/taskService'
import styles from './CreateTaskPage.module.css'

type Category = 'vault' | 'terraform' | 'gitlab' | 'jenkins'

const CATALOG: Record<Category, { label: string; color: string; actions: string[] }> = {
  vault:     { label: 'Vault',     color: '#7C3AED', actions: ['Create', 'Update']},
  terraform: { label: 'Terraform', color: '#059669', actions: ['Create', 'CR Report', 'Review'] },
  gitlab:    { label: 'GitLab',    color: '#EA580C', actions: ['Grant Permission', 'Review MR', 'Create MR Rules'] },
  jenkins:   { label: 'Jenkins',   color: '#D97706', actions: ['Build', 'Trigger'] },
}

interface LabelSelection { category: Category; action: string }

export default function CreateTaskPage() {
  const navigate = useNavigate()

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState<TaskPriority>('medium')
  const [agentId, setAgentId] = useState('Agent-01')
  const [timeout, setTimeout_] = useState(30)
  const [pipeline, setPipeline] = useState('')
  const [tags, setTags] = useState<string[]>([])
  const [tagInput, setTagInput] = useState('')
  const [selection, setSelection] = useState<LabelSelection | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleTagKeyDown = (e: React.KeyboardEvent) => {
    if ((e.key === 'Enter' || e.key === ',') && tagInput.trim()) {
      e.preventDefault()
      setTags((prev) => [...prev, tagInput.trim()])
      setTagInput('')
    }
  }

  const removeTag = (i: number) => setTags((prev) => prev.filter((_, idx) => idx !== i))

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    const payload: CreateTaskPayload = {
      name, description, priority,
      assigned_agent_id: agentId || undefined,
      timeout_minutes: timeout, pipeline: pipeline || undefined, tags,
      labels: selection ? { category: selection.category, action: selection.action } : undefined,
    }
    try {
      const task = await taskService.create(payload)
      navigate(`/tasks/${task.id}`)
    } catch {
      setError('Failed to create task. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.root}>
      {/* Inline header */}
      <div className={styles.header}>
        <div>
          <p className={styles.breadcrumb}><Link to="/tasks">Task Queue</Link>  /  Create Task</p>
          <h1 className={styles.title}>Create New Task</h1>
        </div>
        <div className={styles.headerActions}>
          <Link to="/tasks" className={styles.cancelBtn}>Cancel</Link>
          <button type="submit" form="create-task-form" className={styles.submitBtn} disabled={loading}>
            {loading ? 'Creating…' : 'Create Task'}
          </button>
        </div>
      </div>

      <div className={styles.body}>
        <form id="create-task-form" className={styles.formCol} onSubmit={handleSubmit} noValidate>
          {/* Task Information */}
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Task Information</h2>
            <div className={styles.field}>
              <label>Task Name</label>
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Deploy staging release v2.1.4" required />
            </div>
            <div className={styles.field}>
              <label>Description</label>
              <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} placeholder="Describe what this task does…" />
            </div>
            <div className={styles.field}>
              <label>Priority</label>
              <div className={styles.priorityGroup}>
                {(['high', 'medium', 'low'] as TaskPriority[]).map((p) => (
                  <button
                    key={p} type="button"
                    className={`${styles.priorityBtn} ${priority === p ? styles.priorityBtnActive : ''}`}
                    onClick={() => setPriority(p)}
                  >
                    <span className={styles.priorityDot} style={{ background: p === 'high' ? '#EF4444' : p === 'medium' ? '#F59E0B' : '#10B981' }} />
                    {p.charAt(0).toUpperCase() + p.slice(1)}
                  </button>
                ))}
              </div>
            </div>
          </section>

          {/* Assignment & Limits */}
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Assignment &amp; Limits</h2>
            <div className={styles.fieldRow}>
              <div className={styles.field}>
                <label>Assigned Agent</label>
                <select value={agentId} onChange={(e) => setAgentId(e.target.value)}>
                  <option>Agent-01</option>
                  <option>Agent-02</option>
                  <option>Agent-03</option>
                  <option>Agent-04</option>
                </select>
              </div>
              <div className={styles.field}>
                <label>Timeout (min)</label>
                <input type="number" min={1} max={480} value={timeout} onChange={(e) => setTimeout_(Number(e.target.value))} />
              </div>
            </div>
            <div className={styles.field}>
              <label>Pipeline</label>
              <input value={pipeline} onChange={(e) => setPipeline(e.target.value)} placeholder="e.g. ci-cd-staging" />
            </div>
          </section>

          {/* Tags */}
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Tags</h2>
            <div className={styles.tagsWrap}>
              {tags.map((tag, i) => (
                <span key={i} className={styles.tag}>
                  {tag}
                  <button type="button" onClick={() => removeTag(i)} className={styles.tagRemove}>×</button>
                </span>
              ))}
              <input
                className={styles.tagInput}
                placeholder="+ Add tag"
                value={tagInput}
                onChange={(e) => setTagInput(e.target.value)}
                onKeyDown={handleTagKeyDown}
              />
            </div>
          </section>

          {error && <div className={styles.errorBox}>{error}</div>}
        </form>

        {/* Label Catalog */}
        <div className={styles.catalogCol}>
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Label Catalog</h2>

            <div className={styles.catalogStep}>
              <div className={styles.stepNum}>1</div>
              <div>
                <span className={styles.stepLabel}>Category</span>
                {selection && <span className={styles.selectedBadge}>✓ {CATALOG[selection.category].label} selected</span>}
              </div>
            </div>

            <div className={styles.categoryGrid}>
              {(Object.entries(CATALOG) as [Category, typeof CATALOG[Category]][]).map(([key, cat]) => (
                <button
                  key={key} type="button"
                  className={`${styles.categoryCard} ${selection?.category === key ? styles.categoryCardActive : ''}`}
                  style={selection?.category === key ? { borderColor: cat.color, background: `${cat.color}12` } : {}}
                  onClick={() => setSelection(selection?.category === key ? null : { category: key, action: cat.actions[0] })}
                >
                  <div className={styles.categoryIcon} style={{ background: `${cat.color}20` }}>
                    <span style={{ color: cat.color, fontSize: 13 }}>◆</span>
                  </div>
                  <span className={styles.categoryLabel} style={selection?.category === key ? { color: cat.color } : {}}>{cat.label}</span>
                  {selection?.category === key && (
                    <span className={styles.checkMark} style={{ background: cat.color }}>✓</span>
                  )}
                </button>
              ))}
            </div>

            {selection && (
              <>
                <div className={styles.catalogStep} style={{ marginTop: 16 }}>
                  <div className={styles.stepNum}>2</div>
                  <div>
                    <span className={styles.stepLabel}>Action</span>
                    <span className={styles.stepHint}>Select one action — {CATALOG[selection.category].label} / {selection.action} is active</span>
                  </div>
                </div>

                {(Object.entries(CATALOG) as [Category, typeof CATALOG[Category]][]).map(([key, cat]) => (
                  <div key={key}
                    className={`${styles.actionRow} ${selection.category === key ? styles.actionRowActive : ''}`}
                    style={selection.category === key ? { borderColor: cat.color, background: `${cat.color}08` } : {}}
                  >
                    <span className={styles.actionCategoryLabel} style={{ background: cat.color }}>{cat.label}</span>
                    {cat.actions.map((action) => (
                      <button
                        key={action} type="button"
                        className={`${styles.actionChip} ${selection.category === key && selection.action === action ? styles.actionChipActive : ''}`}
                        style={selection.category === key && selection.action === action ? { background: cat.color, borderColor: cat.color, color: '#fff' } : {}}
                        onClick={() => setSelection({ category: key, action })}
                      >
                        {action}
                      </button>
                    ))}
                  </div>
                ))}

                {/* Active selection summary */}
                <div className={styles.selectionSummary}>
                  <span className={styles.selectionLabel}>Active Selection</span>
                  <span className={styles.selectionChip} style={{ borderColor: CATALOG[selection.category].color, color: CATALOG[selection.category].color }}>
                    {CATALOG[selection.category].label}
                  </span>
                  <span className={styles.arrow}>→</span>
                  <span className={styles.selectionChip} style={{ borderColor: '#1658D6', color: '#1658D6' }}>
                    {selection.action}
                  </span>
                  <button type="button" className={styles.clearBtn} onClick={() => setSelection(null)}>Clear</button>
                  <code className={styles.selectionCode}>task.labels: ["{selection.category}", "{selection.action}"]</code>
                </div>
              </>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}
