# User Control Service

> **Port:** 8004  
> **Stack:** FastAPI · PostgreSQL 15 (via PgBouncer) · Redis  
> **DB user:** `svc_user` — owns `rbac.*`, reads `auth.*`

Manages users, roles, and the permission matrix for the DSO MCP Controller platform.

---

## Quick Start

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8004 --reload
```

```bash
curl http://localhost:8004/health
# {"status":"ok","checks":{"database":"ok","redis":"ok"}}
```

---

## API Reference

All endpoints require `Authorization: Bearer <access_token>`.

Interactive docs: `http://localhost:8004/docs`

---

### Users

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/users` | List users (filter: `role_id`, `status`, `search`) |
| `POST` | `/users` | Create user (hashes password with bcrypt) |
| `GET` | `/users/{id}` | User detail + policy |
| `PATCH` | `/users/{id}` | Update profile / role / status |
| `DELETE` | `/users/{id}` | Deactivate (sets status=deactivated) |
| `PATCH` | `/users/{id}/policy` | Update password policy / session timeout |

**GET /users response:**
```json
[
  {
    "id": "uuid", "user_code": "USR-20260419-0042",
    "username": "vnguyen", "full_name": "Viet Nguyen",
    "email": "viet@example.com", "email_verified": true,
    "role_id": "uuid", "role_name": "Super Admin", "role_color": "#1658D6",
    "status": "active", "is_2fa_enabled": false,
    "timezone": "UTC", "avatar_initials": "VN",
    "member_since": "2026-01-01", "last_login_at": "2026-04-19T10:00:00Z",
    "created_at": "2026-01-01T00:00:00Z"
  }
]
```

---

### Roles

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/roles` | List all roles with `permission_count` + `user_count` |
| `POST` | `/roles` | Create custom role |
| `GET` | `/roles/{id}` | Role detail + full permission list |
| `PATCH` | `/roles/{id}` | Update name/description/color |
| `DELETE` | `/roles/{id}` | Delete (fails with 409 if `is_system=true`) |

---

### Permissions

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/permissions` | Full permission catalogue (component × type) |
| `PATCH` | `/roles/{id}/permissions/{pid}` | Grant/revoke single permission |
| `PUT` | `/roles/{id}/permissions` | Replace full permission set |

**PATCH /roles/{id}/permissions/{pid}:**
```json
{ "granted": true }
```

---

### GET /health

```json
{ "status": "ok", "checks": { "database": "ok", "redis": "ok" } }
```

---

## Project Structure

```
user-control-service/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── redis_client.py
│   ├── deps.py
│   ├── models/user_control.py    # Role, Permission, RolePermission, UserPolicy, User
│   ├── schemas/user_control.py   # Pydantic models
│   ├── routers/
│   │   ├── users.py              # CRUD + policy
│   │   ├── roles.py              # CRUD + permissions
│   │   └── health.py
│   └── services/jwks_cache.py
├── requirements.txt
├── Dockerfile
└── .env.example
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PGBOUNCER_HOST` | `localhost` | PgBouncer host |
| `DB_USER_USER` | `svc_user` | Service DB user |
| `DB_USER_PASSWORD` | — | Service DB password |
| `REDIS_HOST` | `localhost` | Redis host |
| `AUTH_SERVICE_URL` | `http://localhost:8001` | For JWKS fetching |
| `JWT_ISSUER` | `dso-mcp-controller` | Expected issuer |
