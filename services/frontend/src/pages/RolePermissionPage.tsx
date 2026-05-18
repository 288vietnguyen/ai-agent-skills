import { useEffect, useState } from 'react'
import { roleService, Role, RoleDetail, Permission } from '@/services/roleService'
import styles from './RolePermissionPage.module.css'

const COMPONENTS = [
  'dashboard','task_queue','resource_monitor','agents',
  'mcp_servers','general_settings','admin_settings',
  'user_control','role_permission','analytics',
]
const PERM_TYPES = ['view','create','update','delete','execute','admin','grant']

export default function RolePermissionPage() {
  const [roles, setRoles] = useState<Role[]>([])
  const [permissions, setPermissions] = useState<Permission[]>([])
  const [selected, setSelected] = useState<RoleDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [grantMap, setGrantMap] = useState<Record<string, boolean>>({})

  useEffect(() => {
    setLoading(true)
    Promise.all([roleService.list(), roleService.listPermissions()])
      .then(([r, p]) => { setRoles(r); setPermissions(p) })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const selectRole = async (role: Role) => {
    const detail = await roleService.get(role.id)
    setSelected(detail)
    const map: Record<string, boolean> = {}
    detail.permissions.forEach((rp) => { map[rp.permission_id] = rp.granted })
    setGrantMap(map)
  }

  const togglePerm = (permId: string) => {
    if (selected?.is_system) return
    setGrantMap((prev) => ({ ...prev, [permId]: !prev[permId] }))
  }

  const handleSave = async () => {
    if (!selected) return
    setSaving(true)
    try {
      const payload = permissions.map((p) => ({ permission_id: p.id, granted: !!grantMap[p.id] }))
      await roleService.replacePermissions(selected.id, payload)
      const updated = await roleService.get(selected.id)
      setSelected(updated)
      const map: Record<string, boolean> = {}
      updated.permissions.forEach((rp) => { map[rp.permission_id] = rp.granted })
      setGrantMap(map)
    } catch { alert('Failed to save permissions.') }
    finally { setSaving(false) }
  }

  return (
    <div className={styles.root}>
      <div className={styles.sidebar}>
        <div className={styles.sidebarTitle}>Roles</div>
        {loading && <div className={styles.loading}>Loading…</div>}
        {roles.map((role) => (
          <button
            key={role.id}
            className={`${styles.roleBtn} ${selected?.id === role.id ? styles.roleBtnActive : ''}`}
            onClick={() => selectRole(role)}
          >
            <span className={styles.roleDot} style={{ background: role.color ?? '#6366F1' }} />
            <span className={styles.roleName}>{role.name}</span>
            {role.is_system && <span className={styles.systemTag}>SYS</span>}
            <span className={styles.permCount}>{role.permission_count}</span>
          </button>
        ))}
      </div>

      <div className={styles.matrix}>
        {!selected ? (
          <div className={styles.empty}>Select a role to view and edit its permissions.</div>
        ) : (
          <>
            <div className={styles.matrixHeader}>
              <div>
                <div className={styles.matrixTitle}>{selected.name}</div>
                <div className={styles.matrixSub}>{selected.description ?? 'No description'}</div>
              </div>
              {!selected.is_system && (
                <button className={styles.saveBtn} onClick={handleSave} disabled={saving}>
                  {saving ? 'Saving…' : 'Save Permissions'}
                </button>
              )}
              {selected.is_system && <span className={styles.systemNote}>System role — read only</span>}
            </div>

            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Component</th>
                    {PERM_TYPES.map((t) => <th key={t}>{t.toUpperCase()}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {COMPONENTS.map((comp) => (
                    <tr key={comp} className={styles.row}>
                      <td className={styles.compCell}>{comp.replace(/_/g, ' ')}</td>
                      {PERM_TYPES.map((pt) => {
                        const perm = permissions.find((p) => p.component === comp && p.permission_type === pt)
                        if (!perm) return <td key={pt} className={styles.naCell}>—</td>
                        const granted = !!grantMap[perm.id]
                        return (
                          <td key={pt} className={styles.permCell}>
                            <button
                              className={`${styles.permToggle} ${granted ? styles.granted : styles.denied}`}
                              onClick={() => togglePerm(perm.id)}
                              disabled={selected.is_system}
                              title={granted ? 'Granted — click to revoke' : 'Denied — click to grant'}
                            >
                              {granted ? '✓' : '✕'}
                            </button>
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
