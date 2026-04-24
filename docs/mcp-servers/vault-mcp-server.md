# DSO Vault MCP Server

Native Python MCP server for HashiCorp Vault. Provides direct secret management + mount operations via tools defined in `mcp.yaml`.

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│        dso-vault-mcp  (FastAPI :8090)           │
│                                                  │
│  ┌──────────────────────────────────────────┐   │
│  │  Dynamic Tool Dispatcher                 │   │
│  │  - Reads tools from mcp.yaml             │   │
│  │  - Auto-discovers functions in modules   │   │
│  │  - Calls VAULT_CLIENT with arguments     │   │
│  └──────────────────────────────────────────┘   │
│                 │                                │
│  ┌──────────────▼───────────────────────────┐   │
│  │  Vault Client (hvac)                     │   │
│  │  ├── read_secret / write_secret          │   │
│  │  ├── delete_secret / list_secrets        │   │
│  │  ├── create_mount / delete_mount         │   │
│  │  └── list_mounts                         │   │
│  └──────────────────────────────────────────┘   │
│                 │                                │
│  ┌──────────────▼───────────────────────────┐   │
│  │  HashiCorp Vault  (:8200)                │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
         ▲
         │ HTTP REST
    Supervisor (8002) / MCP Clients
```

### How it works

1. **Startup**: Initializes hvac Vault client, authenticates with `VAULT_TOKEN`
2. **Tool Discovery**: Reads `mcp.yaml` to get tool definitions
3. **Dynamic Registry**: For each tool in mcp.yaml, auto-discovers matching function in `app/tools/{secrets|mount}.py`
4. **Tool Calls**: `/tools/call` endpoint dispatches requests → function → Vault → response
5. **Tool Listing**: `/mcp/tools` + `/inspect` return tool definitions for clients

---

## API Endpoints

### `GET /health`
Server + Vault connection status.

**Response**
```json
{
  "status": "healthy",
  "vault_mcp": "running",
  "vault_server": "connected"
}
```

### `GET /mcp/tools`
List all available tools from `mcp.yaml`.

**Response**
```json
{
  "tools": [
    {
      "name": "read_secret",
      "title": "Read Secret",
      "description": "Read a secret from a KV path",
      "inputSchema": {
        "type": "object",
        "properties": {
          "path": { "type": "string", "description": "Vault KV path" }
        },
        "required": ["path"]
      }
    }
  ]
}
```

### `POST /tools/call`
Execute a Vault tool dynamically.

**Request**
```json
{
  "name": "read_secret",
  "argument": {
    "path": "secret/data/myapp",
    "mount": "kv2"
  }
}
```

**Response**
```json
{
  "result": { "username": "admin", "password": "secret" },
  "status": "success"
}
```

Or on error:
```json
{
  "error": "Invalid arguments: missing required parameter 'path'",
  "status": "failed"
}
```

### `POST /inspect`
MCP JSON-RPC endpoint for tool discovery (compatible with mcp-service).

**Request**
```json
{
  "jsonrpc": "2.0",
  "method": "tools/list",
  "id": 1
}
```

**Response**
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "tools": [
      {
        "name": "read_secret",
        "description": "Read a secret from a KV path",
        "inputSchema": { ... }
      }
    ],
    "nextCursor": "next-page-cursor"
  }
}
```

---

## Available Tools

| Tool | Args | Description |
|------|------|-------------|
| `list_secrets` | `path`, `mount` | List secrets at KV path |
| `read_secret` | `path`, `mount` | Read secret data from path |
| `write_secret` | `path`, `data`, `mount` | Create/update secret |
| `delete_secret` | `path`, `mount` | Delete secret |
| `list_mounts` | _(none)_ | List all mounted secret engines |
| `create_mount` | `path`, `type`, `options` | Create new mount point |
| `delete_mount` | `path` | Delete mount point |

---

## Adding New Tools

1. **Implement function** in `app/tools/secrets.py` or `app/tools/mount.py`:
   ```python
   def my_new_tool(VAULT_CLIENT: any, path: str, option: str = "default") -> dict:
       try:
           result = VAULT_CLIENT.secrets.kv.v2.some_operation(...)
           return result
       except Exception as e:
           logger.error(f"Error: {e}")
           return {}
   ```

2. **Add to `mcp.yaml`**:
   ```yaml
   - name: my_new_tool
     title: My New Tool
     description: What this tool does
     inputSchema:
       type: object
       properties:
         path:
           type: string
           description: Vault path
         option:
           type: string
           description: Optional parameter
       required:
         - path
   ```

3. **Done** — tool auto-discovered on next `/tools/call` or `/mcp/tools` request.

---

## Environment Variables

| Variable     | Default | Description |
|--------------|---------|-------------|
| `VAULT_ADDR` | `http://host.containers.internal:8200` | Vault server address |
| `VAULT_TOKEN` | _(required)_ | Vault authentication token |
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8090` | Server port |
| `LOG_LEVEL` | `INFO` | Log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

---

## Running

### Docker Compose (recommended)

```yaml
# docker-compose.yml
vault-mcp:
  build:
    context: ./mcp-servers/vault-mcp-server
  container_name: vault-mcp
  environment:
    VAULT_ADDR: http://host.containers.internal:8200
    VAULT_TOKEN: hvs.xxxxx
  ports:
    - "8090:8090"
  extra_hosts:
    - "host.containers.internal:host-gateway"
```

```bash
docker compose up -d --build vault-mcp
docker logs -f vault-mcp
```

### Local Development

```bash
cd mcp-servers/vault-mcp-server
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

export VAULT_ADDR=http://localhost:8200
export VAULT_TOKEN=<your-token>

python -m app.main
```

---

## Integration with Supervisor

Supervisor (8002) calls vault-mcp tools via `/tools/call`:

```python
import requests

response = requests.post(
    "http://vault-mcp:8090/tools/call",
    json={
        "name": "read_secret",
        "argument": {"path": "secret/data/db", "mount": "kv2"}
    }
)

if response.json()["status"] == "success":
    secret = response.json()["result"]
```

---

## Troubleshooting

**"Vault not authenticated"**
- Check `VAULT_TOKEN` is valid
- Verify `VAULT_ADDR` is reachable
- Run `curl -H "X-Vault-Token: $VAULT_TOKEN" $VAULT_ADDR/v1/auth/token/lookup-self`

**"Tool not found in any module"**
- Function name in `mcp.yaml` doesn't match code (check spelling)
- Function not defined in `app/tools/*.py`
- Restart server after adding new tools

**"Invalid arguments"**
- Missing required parameters in request
- Check `mcp.yaml` schema for required fields
- Review function signature in `app/tools/*.py`

---

## References

- [hvac (Vault Python client)](https://hvac.readthedocs.io/)
- [Vault API Docs](https://www.vaultproject.io/api-docs)
- [MCP Specification](https://modelcontextprotocol.io/)
