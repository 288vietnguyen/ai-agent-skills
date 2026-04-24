import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, resolve(__dirname, '../../'), '')

  const authUrl      = env.AUTH_SERVICE_URL       || 'http://localhost:8001'
  const supervisorUrl = env.SUPERVISOR_SERVICE_URL || 'http://localhost:8002'
  const generalUrl   = env.GENERAL_SETTINGS_URL   || 'http://localhost:8003'
  const userUrl      = env.USER_CTRL_URL          || 'http://localhost:8004'
  const mcpUrl       = env.MCP_SERVICE_URL        || 'http://localhost:8005'
  const supervisorWs = env.SUPERVISOR_WS_URL      || 'ws://localhost:8002'
  const genWsUrl     = env.GENERAL_WS_URL         || 'ws://localhost:8003'

  const strip = (prefix: string) => (path: string) => path.replace(new RegExp(`^${prefix}`), '')

  return {
    plugins: [react()],
    resolve: {
      alias: { '@': resolve(__dirname, 'src') },
    },
    server: {
      port: 3000,
      proxy: {
        '/api/auth':            { target: authUrl,        changeOrigin: true, rewrite: strip('/api') },
        '/api/users':           { target: userUrl,        changeOrigin: true, rewrite: strip('/api') },
        '/api/roles':           { target: userUrl,        changeOrigin: true, rewrite: strip('/api') },
        '/api/permissions':     { target: userUrl,        changeOrigin: true, rewrite: strip('/api') },
        '/api/tokens':          { target: userUrl,        changeOrigin: true, rewrite: strip('/api') },
        '/api/tasks':           { target: supervisorUrl,  changeOrigin: true, rewrite: strip('/api') },
        '/api/agents':          { target: supervisorUrl,  changeOrigin: true, rewrite: strip('/api') },
        '/api/process-monitor': { target: supervisorUrl,  changeOrigin: true, rewrite: strip('/api') },
        '/api/mcp-servers':     { target: mcpUrl,         changeOrigin: true, rewrite: strip('/api') },
        '/api/settings':        { target: generalUrl,     changeOrigin: true, rewrite: strip('/api') },
        '/api/dashboard':       { target: generalUrl,     changeOrigin: true, rewrite: strip('/api') },
        '/api/notifications':   { target: generalUrl,     changeOrigin: true, rewrite: strip('/api') },
        '/api/audit-logs':      { target: generalUrl,     changeOrigin: true, rewrite: strip('/api') },
        '/api/jira':            { target: generalUrl,     changeOrigin: true, rewrite: strip('/api') },
        '/ws/tasks':            { target: supervisorWs,   ws: true },
        '/ws/notifications':    { target: genWsUrl,       ws: true },
      },
    },
  }
})
