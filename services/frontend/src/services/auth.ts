import api from './api'

export interface LoginPayload {
  username: string
  password: string
  totp_code?: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: {
    id: string
    username: string
    full_name: string
    role: string
    avatar_initials: string
  }
}

export const authService = {
  login: (payload: LoginPayload): Promise<AuthResponse> =>
    api.post<AuthResponse>('/auth/login', payload).then((r) => r.data),

  logout: () => api.post('/auth/logout').catch(() => {}),

  refresh: () => api.post<{ access_token: string }>('/auth/refresh').then((r) => r.data),

  verify: () => api.post('/auth/verify').then((r) => r.data),

  requestPasswordReset: (usernameOrEmail: string) =>
    api.post<{ message: string }>('/auth/request-password-reset', {
      username_or_email: usernameOrEmail,
    }).then((r) => r.data),
}
