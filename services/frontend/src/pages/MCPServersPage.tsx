import { useEffect, useRef, useState } from 'react'
import { MCPServer, mcpService, MCPTool } from '@/services/mcpService'
import { taskService } from '@/services/taskService'
import styles from './MCPServersPage.module.css'

// ── Types ──────────────────────────────────────────────────────────────────

interface ServerRow extends MCPServer {
  host_display: string
  latency_ms?: number
  last_ping?: string
  uptime?: string
}

interface ToolParam {
  name: string
  destructive?: boolean
}

interface ToolRow extends MCPTool {
  params: ToolParam[]
}

interface ServerForm {
  name: string
  url: string
  host: string
  port: string
}

const EMPTY_FORM: ServerForm = { name: '', url: '', host: '', port: '' }

// ── Helpers ────────────────────────────────────────────────────────────────

function deriveHostDisplay(s: MCPServer): string {
  if (s.host) return s.host
  try { return new URL(s.url).hostname } catch { return s.url }
}

function toServerRow(s: MCPServer): ServerRow {
  return { ...s, host_display: deriveHostDisplay(s) }
}

function parseParams(tool: MCPTool): ToolParam[] {
  const schema = tool.inputSchema as Record<string, unknown> | null
  if (!schema?.properties) return []
  return Object.keys(schema.properties as object).map((name) => ({ name }))
}

const BADGE_COLORS: Record<string, { bg: string; color: string }> = {
  filesystem:  { bg: '#EFF6FF', color: '#1658D6' },
  postgres:    { bg: '#F5F3FF', color: '#7C3AED' },
  'web-search':{ bg: '#FFFBEB', color: '#D97706' },
  slack:       { bg: '#FEF2F2', color: '#EF4444' },
}
const DEFAULT_BADGE = { bg: '#F1F5F9', color: '#475569' }

const STATUS_STYLE: Record<string, { bg: string; color: string; dot: string }> = {
  online:   { bg: '#ECFDF5', color: '#065F46', dot: '#10B981' },
  degraded: { bg: '#FFFBEB', color: '#92400E', dot: '#F59E0B' },
  offline:  { bg: '#FEF2F2', color: '#991B1B', dot: '#EF4444' },
}

function initials(name: string) { return name.slice(0, 2).toUpperCase() }

const TOOLS_PREVIEW = 6

// ── Component ──────────────────────────────────────────────────────────────

export default function MCPServersPage() {
  const [servers,       setServers]       = useState<ServerRow[]>([])
  const [selected,      setSelected]      = useState<ServerRow | null>(null)
  const [tools,         setTools]         = useState<ToolRow[]>([])
  const [toolsExpanded, setToolsExpanded] = useState(false)
  const [search,        setSearch]        = useState('')
  const [pinging,       setPinging]       = useState(false)
  const [syncing,       setSyncing]       = useState(false)
  const [nextAutoSync,  setNextAutoSync]  = useState<Date | null>(null)
  const [syncCountdown, setSyncCountdown] = useState<string | null>(null)
  const autoSyncRef   = useRef<ReturnType<typeof setTimeout> | null>(null)
  const countdownRef  = useRef<ReturnType<typeof setInterval> | null>(null)

  // Modal state
  const [modal,       setModal]       = useState<'register' | 'edit' | null>(null)
  const [form,        setForm]        = useState<ServerForm>(EMPTY_FORM)
  const [formSaving,  setFormSaving]  = useState(false)
  const [formError,   setFormError]   = useState('')

  useEffect(() => {
    mcpService.mcpServers.list()
      .then((data) => setServers(data.map(toServerRow)))
      .catch(() => {})
  }, [])

  useEffect(() => {
    return () => {
      if (autoSyncRef.current)   clearTimeout(autoSyncRef.current)
      if (countdownRef.current)  clearInterval(countdownRef.current)
    }
  }, [])

  const handleInspect = (server: ServerRow) => {
    if (selected?.id === server.id) { setSelected(null); setTools([]); return }
    setSelected(server)
    setToolsExpanded(false)
    setTools([])
    mcpService.mcpServers.tools(server.id)
      .then((t) => setTools(t.map((tool) => ({ ...tool, params: parseParams(tool) }))))
      .catch(() => {})
  }

  const openRegister = () => {
    setForm(EMPTY_FORM)
    setFormError('')
    setModal('register')
  }

  const openEdit = (server: ServerRow) => {
    setForm({
      name: server.name,
      url:  server.url,
      host: server.host ?? '',
      port: server.port != null ? String(server.port) : '',
    })
    setFormError('')
    setModal('edit')
  }

  const handleFormSave = async () => {
    if (!form.name.trim() || !form.url.trim()) {
      setFormError('Name and URL are required.')
      return
    }
    setFormSaving(true)
    setFormError('')
    const body = {
      name: form.name.trim(),
      url:  form.url.trim(),
      host: form.host.trim() || undefined,
      port: form.port ? parseInt(form.port, 10) : undefined,
    }
    try {
      if (modal === 'register') {
        const created = await mcpService.mcpServers.create(body)
        setServers((p) => [...p, toServerRow(created)])
      } else if (modal === 'edit' && selected) {
        const updated = await mcpService.mcpServers.update(selected.id, body)
        const row = toServerRow(updated)
        setServers((p) => p.map((s) => s.id === row.id ? row : s))
        setSelected(row)
      }
      setModal(null)
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      setFormError(msg ?? 'Failed to save.')
    } finally {
      setFormSaving(false)
    }
  }

  const handleDisconnect = async () => {
    if (!selected) return
    if (selected.is_locked) { alert('This server is locked and cannot be removed.'); return }
    if (!confirm(`Disconnect and remove "${selected.name}"?`)) return
    await mcpService.mcpServers.delete(selected.id)
    setServers((p) => p.filter((s) => s.id !== selected.id))
    setSelected(null)
    setTools([])
  }

  const [pingMessage, setPingMessage] = useState<{ text: string; ok: boolean } | null>(null)

  const handlePing = async () => {
    if (!selected || pinging) return
    setPinging(true)
    setPingMessage(null)
    try {
      const result = await mcpService.mcpServers.ping(selected.id)
      const now = new Date().toLocaleTimeString()
      const updated: ServerRow = {
        ...selected,
        status:     result.status,
        latency_ms: result.latency_ms ?? undefined,
        last_ping:  now,
      }
      setSelected(updated)
      setServers((p) => p.map((s) => s.id === selected.id ? updated : s))
      setPingMessage({
        text: result.message || result.status,
        ok:   result.status !== 'offline',
      })
    } catch {
      setPingMessage({ text: 'Could not reach MCP service — check service logs', ok: false })
    } finally {
      setPinging(false)
    }
  }

  const handleSyncTools = async (): Promise<void> => {
    if (!selected || syncing) return
    setSyncing(true)

    if (autoSyncRef.current)  clearTimeout(autoSyncRef.current)
    if (countdownRef.current) clearInterval(countdownRef.current)
    setSyncCountdown(null)

    try {
      const updatedTools = await mcpService.mcpServers.syncTools(selected.id)
      setTools(updatedTools.map((tool) => ({ ...tool, params: parseParams(tool) })))

      const nextSync = new Date(Date.now() + 15 * 60 * 1000)
      setNextAutoSync(nextSync)

      countdownRef.current = setInterval(() => {
        const remaining = Math.max(0, nextSync.getTime() - Date.now())
        const m = Math.floor(remaining / 60000)
        const s = Math.floor((remaining % 60000) / 1000)
        setSyncCountdown(`Auto-reload in ${m}:${String(s).padStart(2, '0')}`)
      }, 1000)

      autoSyncRef.current = setTimeout(() => {
        clearInterval(countdownRef.current!)
        setSyncCountdown(null)
        setNextAutoSync(null)
        handleSyncTools()
      }, 15 * 60 * 1000)

    } catch {
      setSyncCountdown(null)
    } finally {
      setSyncing(false)
    }
  }

  const filtered = servers.filter((s) =>
    !search ||
    s.name.toLowerCase().includes(search.toLowerCase()) ||
    s.url.toLowerCase().includes(search.toLowerCase())
  )

  const visibleTools = toolsExpanded ? tools : tools.slice(0, TOOLS_PREVIEW)
  const hiddenCount  = tools.length - TOOLS_PREVIEW

  return (
    <div className={styles.root}>
      {/* ── Server table ── */}
      <div className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 className={styles.cardTitle}>Connected Servers</h2>
          <div className={styles.headerRight}>
            <input
              className={styles.searchInput}
              placeholder="🔍  Search servers…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button className={styles.registerBtn} onClick={openRegister}>+ Register Server</button>
          </div>
        </div>

        <table className={styles.table}>
          <thead>
            <tr>
              <th>Name</th>
              <th>URL / Host</th>
              <th>Status</th>
              <th>Tools</th>
              <th>Latency</th>
              <th>Last Ping</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 && (
              <tr><td colSpan={7} className={styles.emptyRow}>No MCP servers registered yet.</td></tr>
            )}
            {filtered.map((server) => {
              const badge = BADGE_COLORS[server.name] ?? DEFAULT_BADGE
              const st    = STATUS_STYLE[server.status] ?? STATUS_STYLE.offline
              const isActive = selected?.id === server.id
              return (
                <tr
                  key={server.id}
                  className={`${styles.row} ${isActive ? styles.rowActive : ''}`}
                  onClick={() => handleInspect(server)}
                >
                  <td>
                    <div className={styles.nameCell}>
                      <span className={styles.serverBadge} style={{ background: badge.bg, color: badge.color }}>
                        {initials(server.name)}
                      </span>
                      <div>
                        <div className={styles.serverName}>{server.name}</div>
                        <div className={styles.serverSub}>MCP Server</div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div className={styles.urlCell}>
                      <span className={styles.urlText}>{server.url}</span>
                      <span className={styles.hostPill}>{server.host_display}</span>
                    </div>
                  </td>
                  <td>
                    <span className={styles.statusBadge} style={{ background: st.bg, color: st.color }}>
                      <span className={styles.statusDot} style={{ background: st.dot }} />
                      {server.status.charAt(0).toUpperCase() + server.status.slice(1)}
                    </span>
                  </td>
                  <td><span className={styles.toolPill}>{server.tool_count} tools</span></td>
                  <td className={styles.metaCell}>
                    {server.latency_ms != null
                      ? <span style={{ color: server.latency_ms > 100 ? '#F59E0B' : '#10B981', fontWeight: 600 }}>{server.latency_ms}ms</span>
                      : <span className={styles.dash}>—</span>}
                  </td>
                  <td className={styles.metaCell}>{server.last_ping ?? <span className={styles.dash}>—</span>}</td>
                  <td>
                    {server.status === 'offline'
                      ? <button className={styles.reconnectBtn} onClick={(e) => { e.stopPropagation(); handleInspect(server) }}>Reconnect</button>
                      : <button className={styles.inspectBtn}   onClick={(e) => { e.stopPropagation(); handleInspect(server) }}>Inspect</button>}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* ── Detail panel ── */}
      {selected && (() => {
        const badge = BADGE_COLORS[selected.name] ?? DEFAULT_BADGE
        const st    = STATUS_STYLE[selected.status] ?? STATUS_STYLE.offline
        return (
          <div className={styles.detailCard}>
            <div className={styles.detailHeader}>
              <div className={styles.detailTitleRow}>
                <span className={styles.detailBadge} style={{ background: badge.bg, color: badge.color }}>
                  {initials(selected.name)}
                </span>
                <div>
                  <div className={styles.detailName}>{selected.name}</div>
                  <div className={styles.detailSub}>MCP Server</div>
                </div>
                <span className={styles.statusBadge} style={{ background: st.bg, color: st.color }}>
                  <span className={styles.statusDot} style={{ background: st.dot }} />
                  {selected.status.charAt(0).toUpperCase() + selected.status.slice(1)}
                </span>
              </div>
              <button className={styles.closeBtn} onClick={() => setSelected(null)}>✕</button>
            </div>

            <div className={styles.metaStrip}>
              <div className={styles.metaItem}>
                <span className={styles.metaLabel}>URL</span>
                <span className={styles.metaValue}>{selected.url}</span>
              </div>
              <div className={styles.metaDivider} />
              <div className={styles.metaItem}>
                <span className={styles.metaLabel}>Host</span>
                <span className={styles.metaValue}>{selected.host_display}</span>
              </div>
              <div className={styles.metaDivider} />
              <div className={styles.metaItem}>
                <span className={styles.metaLabel}>Latency (avg)</span>
                <span className={styles.metaValue}>{selected.latency_ms != null ? `${selected.latency_ms}ms` : '—'}</span>
              </div>
              <div className={styles.metaDivider} />
              <div className={styles.metaItem}>
                <span className={styles.metaLabel}>Uptime</span>
                <span className={styles.metaValue}>{selected.uptime ?? '—'}</span>
              </div>
            </div>

            <div className={styles.toolsSection}>
              <div className={styles.toolsHeading}>Available Tools ({tools.length})</div>
              <table className={styles.toolsTable}>
                <thead>
                  <tr>
                    <th>Tool Name</th>
                    <th>Description</th>
                    <th>Input Parameters</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleTools.map((tool) => (
                    <tr key={tool.id} className={styles.toolRow}>
                      <td><span className={styles.toolName}>{tool.name}</span></td>
                      <td className={styles.toolDesc}>{tool.description ?? '—'}</td>
                      <td>
                        <div className={styles.paramList}>
                          {tool.params?.map((p) => (
                            <span
                              key={p.name}
                              className={styles.paramPill}
                              style={p.destructive
                                ? { background: '#FEF2F2', color: '#EF4444', borderColor: '#FECACA' }
                                : { background: '#EBF5FF', color: '#1658D6', borderColor: '#BFDBFE' }}
                            >{p.name}</span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {tools.length === 0 && (
                    <tr><td colSpan={3} className={styles.emptyRow}>No tools registered for this server.</td></tr>
                  )}
                  {!toolsExpanded && hiddenCount > 0 && (
                    <tr>
                      <td colSpan={3}>
                        <button className={styles.expandRow} onClick={() => setToolsExpanded(true)}>
                          + {hiddenCount} more tools — click to expand
                        </button>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className={styles.detailActions}>
              <button className={styles.actionSync} onClick={handleSyncTools} disabled={syncing}>
                {syncing ? 'Syncing…' : '↺ Reload Tools'}
              </button>
              <button className={styles.actionTest} onClick={handlePing} disabled={pinging}>
                {pinging ? 'Pinging…' : 'Test Connection'}
              </button>
              <button className={styles.actionEdit} onClick={() => openEdit(selected)}>Edit Config</button>
              <button className={styles.actionDisconnect} onClick={handleDisconnect} disabled={selected.is_locked}>
                {selected.is_locked ? '🔒 Locked' : 'Disconnect'}
              </button>
            </div>
            {syncCountdown && (
              <div className={styles.syncCountdown}>{syncCountdown}</div>
            )}
            {pingMessage && (
              <div className={`${styles.pingResult} ${pingMessage.ok ? styles.pingOk : styles.pingFail}`}>
                {pingMessage.ok ? '✓' : '✗'} {pingMessage.text}
              </div>
            )}
          </div>
        )
      })()}

      {/* ── Register / Edit Modal ── */}
      {modal && (
        <div className={styles.modalOverlay} onClick={() => setModal(null)}>
          <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalTitle}>
              {modal === 'register' ? 'Register MCP Server' : `Edit — ${selected?.name}`}
            </div>

            <div className={styles.modalGrid}>
              <div className={styles.modalField}>
                <label className={styles.modalLabel}>Name <span className={styles.required}>*</span></label>
                <input
                  className={styles.modalInput}
                  placeholder="e.g. filesystem"
                  value={form.name}
                  onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
                  autoFocus
                />
              </div>

              <div className={styles.modalField}>
                <label className={styles.modalLabel}>URL <span className={styles.required}>*</span></label>
                <input
                  className={styles.modalInput}
                  placeholder="e.g. mcp://localhost/filesystem"
                  value={form.url}
                  onChange={(e) => setForm((p) => ({ ...p, url: e.target.value }))}
                />
              </div>

              <div className={styles.modalField}>
                <label className={styles.modalLabel}>Host <span className={styles.optional}>(optional)</span></label>
                <input
                  className={styles.modalInput}
                  placeholder="e.g. localhost"
                  value={form.host}
                  onChange={(e) => setForm((p) => ({ ...p, host: e.target.value }))}
                />
              </div>

              <div className={styles.modalField}>
                <label className={styles.modalLabel}>Port <span className={styles.optional}>(optional)</span></label>
                <input
                  className={styles.modalInput}
                  type="number"
                  placeholder="e.g. 8080"
                  value={form.port}
                  onChange={(e) => setForm((p) => ({ ...p, port: e.target.value }))}
                />
              </div>
            </div>

            {formError && <div className={styles.formError}>{formError}</div>}

            <div className={styles.modalActions}>
              <button className={styles.cancelBtn} onClick={() => setModal(null)}>Cancel</button>
              <button
                className={styles.saveBtn}
                onClick={handleFormSave}
                disabled={formSaving || !form.name.trim() || !form.url.trim()}
              >
                {formSaving ? 'Saving…' : modal === 'register' ? 'Register' : 'Save Changes'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
