import api from "./api";

export interface MCPServer {
  id: string
  name: string
  url: string
  host?: string
  port?: number
  status: string
  is_locked: boolean
  tool_count: number
  created_at: string
  updated_at: string
}

export interface MCPTool {
  id: string
  name: string
  description?: string
  inputSchema?: Record<string, unknown>
  is_enabled: boolean
  created_at: string
}

export interface MCPServerDetail extends MCPServer {
  tools: MCPTool[]
}

export const mcpService = {
  mcpServers: {
    list: () => api.get<MCPServer[]>('/mcp-servers').then((r) => r.data),
    get: (id: string) => api.get<MCPServerDetail>(`/mcp-servers/${id}`).then((r) => r.data),
    create: (body: { name: string; url: string; host?: string; port?: number }) =>
      api.post<MCPServer>('/mcp-servers', body).then((r) => r.data),
    update: (id: string, body: Partial<MCPServer>) =>
      api.patch<MCPServer>(`/mcp-servers/${id}`, body).then((r) => r.data),
    delete: (id: string) => api.delete(`/mcp-servers/${id}`),
    tools: (id: string) => api.get<MCPTool[]>(`/mcp-servers/${id}/tools`).then((r) => r.data),
    ping: (id: string) => api.post<{ status: string; latency_ms: number | null; message: string }>(`/mcp-servers/${id}/ping`).then((r) => r.data),
    syncTools: (id: string) => api.post<MCPTool[]>(`/mcp-servers/${id}/sync-tools`).then((r) => r.data),
  },
}