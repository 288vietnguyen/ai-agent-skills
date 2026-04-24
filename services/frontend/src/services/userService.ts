import api from './api'

export interface UserPolicy {
  password_policy: string
  session_timeout_min: number
  force_mfa_reset: boolean
  max_login_attempts: number
  account_expiry_days?: number | null
}

export interface User {
  id: string
  user_code: string
  username: string
  full_name: string
  email: string
  email_verified: boolean
  role_id?: string | null
  role_name?: string | null
  role_color?: string | null
  status: string
  is_2fa_enabled: boolean
  timezone: string
  avatar_initials: string
  member_since?: string | null
  last_login_at?: string | null
  created_at: string
  policy?: UserPolicy | null
}

export interface CreateUserPayload {
  username: string
  full_name: string
  email: string
  password: string
  role_id?: string
  status?: string
  timezone?: string
}

export interface UpdateUserPayload {
  full_name?: string
  email?: string
  role_id?: string | null
  status?: string
  timezone?: string
  is_2fa_enabled?: boolean
}

export const userService = {
  list: (params?: { role_id?: string; status?: string; search?: string }) =>
    api.get<User[]>('/users', { params }).then((r) => r.data),

  getMe: () =>
    api.get<User>('/users/me').then((r) => r.data),

  updateMe: (payload: Pick<UpdateUserPayload, 'full_name' | 'email' | 'timezone' | 'is_2fa_enabled'>) =>
    api.patch<User>('/users/me', payload).then((r) => r.data),

  get: (id: string) =>
    api.get<User>(`/users/${id}`).then((r) => r.data),

  create: (payload: CreateUserPayload) =>
    api.post<User>('/users', payload).then((r) => r.data),

  update: (id: string, payload: UpdateUserPayload) =>
    api.patch<User>(`/users/${id}`, payload).then((r) => r.data),

  delete: (id: string) =>
    api.delete(`/users/${id}`),

  updatePolicy: (id: string, policy: Partial<UserPolicy>) =>
    api.patch<UserPolicy>(`/users/${id}/policy`, policy).then((r) => r.data),

  resetPassword: (id: string, newPassword: string) =>
    api.post(`/users/${id}/reset-password`, { new_password: newPassword }),

  changeMyPassword: (currentPassword: string, newPassword: string) =>
    api.post('/users/me/change-password', { current_password: currentPassword, new_password: newPassword }),
}
