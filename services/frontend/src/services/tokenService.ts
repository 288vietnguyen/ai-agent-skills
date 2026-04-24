import api from './api'

export interface AccessToken {
  service: string
  label: string
  description: string
  initials: string
  iconBg: string
  iconColor: string
  masked: string
  is_active: boolean
  created_at: string
  rotated_at: string | null
}

export const tokenService = {
  list: () =>
    api.get<AccessToken[]>('/tokens').then((r) => r.data),

  upsert: (service: string, token_value: string) =>
    api.post<AccessToken>('/tokens', { service, token_value }).then((r) => r.data),

  reveal: (service: string) =>
    api.post<{ token_value: string }>(`/tokens/${service}/reveal`).then((r) => r.data.token_value),

  remove: (service: string) =>
    api.delete(`/tokens/${service}`),
}
