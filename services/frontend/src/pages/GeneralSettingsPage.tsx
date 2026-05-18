import { useEffect, useState } from 'react'
import { settingsService, GeneralSetting, AdminSettings } from '@/services/settingsService'
import { useAuthStore } from '@/store/authStore'
import SettingsResourceMonitorSection from './SettingsResourceMonitorSection'
import styles from './GeneralSettingsPage.module.css'
import { toast } from 'react-toastify'

const MONITOR_ROLES = ['Super Admin', 'Operator']

const MOCK_GENERAL: GeneralSetting[] = [
  { key: 'banner_enabled', value: false, value_type: 'boolean', category: 'banner', description: 'Show system-wide banner' },
  { key: 'banner_message', value: '',    value_type: 'string',  category: 'banner', description: 'Banner text content' },
  { key: 'banner_type',    value: 'info', value_type: 'string', category: 'banner', description: 'Banner type' },
  { key: 'lock_mcp',       value: false, value_type: 'boolean', category: 'mcp',    description: 'Prevent MCP config changes' },
]

const MOCK_ADMIN: AdminSettings = {
  max_concurrent_tasks: 10, task_timeout_default_min: 30,
  enable_task_retry: true,  max_retry_attempts: 3,
  global_session_timeout: 60, enforce_2fa: false,
  min_password_length: 12, password_complexity: 'standard',
  maintenance_mode: false, maintenance_message: '', maintenance_end_time: null,
}

type Tab = 'general' | 'admin' | 'monitor'

export default function GeneralSettingsPage() {
  const [tab, setTab] = useState<Tab>('general')
  const [general, setGeneral] = useState<GeneralSetting[]>(MOCK_GENERAL)
  const [admin, setAdmin] = useState<AdminSettings>(MOCK_ADMIN)
  const [dirty, setDirty] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const role = useAuthStore((s) => s.user?.role)
  const canMonitor = role !== undefined && MONITOR_ROLES.includes(role)

  useEffect(() => {
    settingsService.listGeneral().then(setGeneral).catch(() => {})
    settingsService.getAdmin().then(setAdmin).catch(() => {})
  }, [])

  const handleGeneralChange = (key: string, value: string) => {
    setDirty((prev) => ({ ...prev, [key]: value }))
  }

  const handleSaveGeneral = async () => {
    setSaving(true)
    const updates = Object.entries(dirty).map(([key, value]) => ({ key, value }))
    try {
      await settingsService.updateGeneral(updates)
      await settingsService.listGeneral().then(setGeneral)
      setDirty({})
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
      toast('Settings updated successfully', { type: 'success' })
    } catch {
      toast('Failed to update settings', { type: 'error' })
    } finally {
      setSaving(false)
    }
  }

  const handleAdminChange = (field: string, value: unknown) => {
    setAdmin((prev) => ({ ...prev, [field]: value }))
    setDirty((prev) => ({ ...prev, [field]: String(value) }))
  }

  const handleSaveAdmin = async () => {
    setSaving(true)
    try {
      const updated = await settingsService.updateAdmin(admin)
      setAdmin(updated)
      setDirty({})
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
      toast('Admin settings updated successfully', { type: 'success' })
    } catch {
      toast('Failed to update admin settings', { type: 'error' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <h2 className={styles.title}>Settings</h2>
        {tab !== 'monitor' && (
          <button
            className={styles.saveBtn}
            disabled={Object.keys(dirty).length === 0 || saving}
            onClick={tab === 'general' ? handleSaveGeneral : handleSaveAdmin}
          >
            {saving ? 'Saving…' : saved ? '✓ Saved' : 'Save Changes'}
          </button>
        )}
      </div>

      <div className={styles.tabs}>
        <button className={`${styles.tab} ${tab === 'general' ? styles.tabActive : ''}`} onClick={() => setTab('general')}>General</button>
        <button className={`${styles.tab} ${tab === 'admin' ? styles.tabActive : ''}`}   onClick={() => setTab('admin')}>Admin</button>
        {canMonitor && (
          <button className={`${styles.tab} ${tab === 'monitor' ? styles.tabActive : ''}`} onClick={() => setTab('monitor')}>Resource Monitor</button>
        )}
      </div>

      {tab === 'general' && (
        <div className={styles.settingsList}>
          {Object.entries(groupBy(general, (s) => s.category)).map(([cat, items]) => (
            <div key={cat} className={styles.settingGroup}>
              <div className={styles.groupTitle}>{cat.toUpperCase()}</div>
              {items.map((setting) => (
                <div key={setting.key} className={styles.settingRow}>
                  <div className={styles.settingMeta}>
                    <div className={styles.settingKey}>{setting.key}</div>
                    <div className={styles.settingDesc}>{setting.description}</div>
                  </div>
                  <SettingControl
                    setting={setting}
                    pending={dirty[setting.key]}
                    onChange={(v) => handleGeneralChange(setting.key, v)}
                  />
                </div>
              ))}
            </div>
          ))}
        </div>
      )}

      {tab === 'admin' && (
        <div className={styles.settingsList}>
          <div className={styles.settingGroup}>
            <div className={styles.groupTitle}>TASK LIMITS</div>
            <AdminRow label="Max Concurrent Tasks"    type="number" value={admin.max_concurrent_tasks}    onChange={(v) => handleAdminChange('max_concurrent_tasks', Number(v))} />
            <AdminRow label="Default Timeout (min)"   type="number" value={admin.task_timeout_default_min} onChange={(v) => handleAdminChange('task_timeout_default_min', Number(v))} />
            <AdminRow label="Enable Task Retry"       type="boolean" value={admin.enable_task_retry}      onChange={(v) => handleAdminChange('enable_task_retry', v === 'true')} />
            <AdminRow label="Max Retry Attempts"      type="number" value={admin.max_retry_attempts}      onChange={(v) => handleAdminChange('max_retry_attempts', Number(v))} />
          </div>
          <div className={styles.settingGroup}>
            <div className={styles.groupTitle}>SECURITY</div>
            <AdminRow label="Global Session Timeout"  type="number"  value={admin.global_session_timeout} onChange={(v) => handleAdminChange('global_session_timeout', Number(v))} />
            <AdminRow label="Enforce 2FA"             type="boolean" value={admin.enforce_2fa}            onChange={(v) => handleAdminChange('enforce_2fa', v === 'true')} />
            <AdminRow label="Min Password Length"     type="number"  value={admin.min_password_length}    onChange={(v) => handleAdminChange('min_password_length', Number(v))} />
            <AdminRow label="Password Complexity"     type="select"  value={admin.password_complexity} options={['weak', 'standard', 'strong']} onChange={(v) => handleAdminChange('password_complexity', v)} />
          </div>
          <div className={styles.settingGroup}>
            <div className={styles.groupTitle}>MAINTENANCE</div>
            <AdminRow label="Maintenance Mode" type="boolean" value={admin.maintenance_mode} onChange={(v) => handleAdminChange('maintenance_mode', v === 'true')} />
            <AdminRow label="Maintenance Message" type="string" value={admin.maintenance_message ?? ''} placeholder="System is currently under scheduled maintenance. Please try again later." onChange={(v) => handleAdminChange('maintenance_message', v)} />
            <AdminRow label="Maintenance End Time (UTC)" type="datetime" value={admin.maintenance_end_time ?? ''} onChange={(v) => handleAdminChange('maintenance_end_time', v || null)} />
          </div>
        </div>
      )}

      {tab === 'monitor' && canMonitor && <SettingsResourceMonitorSection />}
    </div>
  )
}

function SettingControl({ setting, pending, onChange }: { setting: GeneralSetting; pending?: string; onChange: (v: string) => void }) {
  const current = pending ?? String(setting.value)
  if (setting.value_type === 'boolean') {
    return (
      <label className={styles.toggle}>
        <input type="checkbox" checked={current === 'true' || (pending === undefined && setting.value === true)} onChange={(e) => onChange(String(e.target.checked))} />
        <span className={styles.toggleSlider} />
      </label>
    )
  }

  if (setting.key === 'banner_type') {
    return (
      <select className={styles.select} value={current} onChange={(e) => onChange(e.target.value)}>
        {['info', 'warning', 'error'].map((o) => (
          <option key={o} value={o}>{o}</option>
        ))}
      </select>
    )
  }

  return (
    <input
      className={styles.textInput}
      value={current}
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

function DateTimeInput({ value, onChange }: { value: string | null; onChange: (v: string) => void }) {
  const toLocal = (iso: string | null) => {
    if (!iso) return { date: '', time: '03:00' }
    const d = new Date(iso)
    return {
      date: d.toISOString().slice(0, 10),
      time: `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`,
    }
  }

  const [parts, setParts] = useState(() => toLocal(value))

  const update = (next: { date: string; time: string }) => {
    setParts(next)
    if (next.date && next.time) {
      onChange(new Date(`${next.date}T${next.time}:00Z`).toISOString())
    } else {
      onChange('')
    }
  }

  const summary = parts.date && parts.time
    ? new Date(`${parts.date}T${parts.time}:00Z`).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) + ' (local)'
    : null

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, minWidth: 260 }}>
      <div className={styles.dtTwoCol}>
        <div className={styles.dtField}>
          <span className={styles.dtLabel}>Time (UTC)</span>
          <input
            className={styles.dtInput}
            type="time"
            value={parts.time}
            onChange={(e) => update({ ...parts, time: e.target.value })}
          />
        </div>
        <div className={styles.dtField}>
          <span className={styles.dtLabel}>Date</span>
          <input
            className={styles.dtInput}
            type="date"
            value={parts.date}
            onChange={(e) => update({ ...parts, date: e.target.value })}
          />
        </div>
      </div>
      {summary && (
        <div className={styles.dtSummary}>
          <svg viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5" /></svg>
          <span>Selected: <b>{summary}</b></span>
        </div>
      )}
    </div>
  )
}

function AdminRow({ label, type, value, options, placeholder, onChange }: {
  label: string; type: 'number' | 'boolean' | 'select' | 'string' | 'datetime'
  value: number | boolean | string | null; options?: string[]; placeholder?: string
  onChange: (v: string) => void
}) {
  return (
    <div className={styles.settingRow}>
      <div className={styles.settingMeta}>
        <div className={styles.settingKey}>{label}</div>
      </div>
      {type === 'boolean' && (
        <label className={styles.toggle}>
          <input type="checkbox" checked={value as boolean} onChange={(e) => onChange(String(e.target.checked))} />
          <span className={styles.toggleSlider} />
        </label>
      )}
      {type === 'number' && (
        <input className={styles.numberInput} type="number" value={value as number} onChange={(e) => onChange(e.target.value)} />
      )}
      {type === 'select' && (
        <select className={styles.select} value={value as string} onChange={(e) => onChange(e.target.value)}>
          {(options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
        </select>
      )}
      {type === 'string' && (
        <input className={styles.textInput} value={(value as string) ?? ''} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      )}
      {type === 'datetime' && (
        <DateTimeInput value={value as string | null} onChange={onChange} />
      )}
    </div>
  )
}

function groupBy<T>(arr: T[], key: (item: T) => string): Record<string, T[]> {
  return arr.reduce((acc, item) => {
    const k = key(item)
    ;(acc[k] ??= []).push(item)
    return acc
  }, {} as Record<string, T[]>)
}
