import api from './api'

export interface Permission {
  id: string
  component: string
  permission_type: string
}

export interface RolePermission {
  permission_id: string
  component: string
  permission_type: string
  granted: boolean
}

export interface Role {
  id: string
  name: string
  description?: string | null
  color?: string | null
  is_system: boolean
  created_at: string
  permission_count: number
  user_count: number
}

export interface RoleDetail extends Role {
  permissions: RolePermission[]
}

export const roleService = {
  list: () =>
    api.get<Role[]>('/roles').then((r) => r.data),

  get: (id: string) =>
    api.get<RoleDetail>(`/roles/${id}`).then((r) => r.data),

  create: (body: { name: string; description?: string; color?: string }) =>
    api.post<Role>('/roles', body).then((r) => r.data),

  update: (id: string, body: Partial<{ name: string; description: string; color: string }>) =>
    api.patch<Role>(`/roles/${id}`, body).then((r) => r.data),

  delete: (id: string) =>
    api.delete(`/roles/${id}`),

  listPermissions: () =>
    api.get<Permission[]>('/permissions').then((r) => r.data),

  patchPermission: (roleId: string, permId: string, granted: boolean) =>
    api.patch<RolePermission>(`/roles/${roleId}/permissions/${permId}`, { granted }).then((r) => r.data),

  replacePermissions: (roleId: string, permissions: { permission_id: string; granted: boolean }[]) =>
    api.put(`/roles/${roleId}/permissions`, permissions).then((r) => r.data),
}
