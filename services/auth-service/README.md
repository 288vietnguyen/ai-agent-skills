# Auth Service

> **Port:** 8001  
> **Stack:** FastAPI · PostgreSQL 15 (via PgBouncer) · Redis · RS256 JWT  
> **DB user:** `svc_auth` — owns `auth.*`, reads `rbac.*`

Handles all authentication for the DSO MCP Controller platform: credential validation, JWT issuance, session management, refresh token rotation, and TOTP-based 2FA.

---

## Quick Start

### 1. Prerequisites

- Python 3.12+
- PostgreSQL + Redis running (via `docker-compose up postgres redis pgbouncer`)
- Root `.env` populated (see `../../.env.example`)

### 2. Generate RSA key pair (once)

```bash
bash generate_keys.sh
```

Keys are written to `keys/private.pem` and `keys/public.pem`. These are gitignored — never commit them.

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run

```bash
# Development (auto-reload)
uvicorn app.main:app --port 8001 --reload

# Production
uvicorn app.main:app --host 0.0.0.0 --port 8001 --workers 2
```

### 5. Verify

```bash
curl http://localhost:8001/health
# {"status":"ok","checks":{"database":"ok","redis":"ok"}}
```

---

## Docker

```bash
# Build and run standalone
docker build -t dso-auth-service .
docker run --rm -p 8001:8001 \
  --env-file ../../.env \
  -v $(pwd)/keys:/app/keys:ro \
  dso-auth-service

# Or via docker-compose (full stack)
docker-compose up postgres redis pgbouncer auth-service
```

> The `docker-compose.yml` service waits for postgres and redis to be healthy before starting.

---

## API Reference

Base path: `http://localhost:8001`  
Interactive docs: `http://localhost:8001/docs`

### POST /auth/login

Validate credentials and issue JWT access token + refresh cookie.

**Request:**
```json
{
  "username": "vnguyen",
  "password": "Admin@DSO2026!",
  "totp_code": "123456"   // required only if 2FA is enabled for the user
}
```

**Response `200`:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "id": "uuid",
    "username": "vnguyen",
    "full_name": "Viet Nguyen",
    "role": "Super Admin",
    "avatar_initials": "VN"
  }
}
```

**Error responses:**

| Status | Meaning |
|--------|---------|
| `401` | Wrong username or password |
| `403` | Account blocked / deactivated / pending |
| `422` | 2FA code required (user has 2FA enabled but no `totp_code` provided) |

A `Set-Cookie: dso_refresh=<token>; HttpOnly; Path=/auth` header is included on success.

---

### POST /auth/logout

Revoke the current session and blacklist the access token.

**Headers:** `Authorization: Bearer <access_token>`  
**Cookie:** `dso_refresh` (sent automatically by browser)

**Response `200`:**
```json
{ "message": "Logged out successfully" }
```

---

### POST /auth/refresh

Issue a new access token using the refresh cookie. Rotates the refresh token on every call.

**Cookie:** `dso_refresh` (sent automatically)

**Response `200`:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer"
}
```

**Error `401`:** Cookie missing, expired, or session revoked.

---

### POST /auth/verify

Validate a JWT. Called by other backend services to authenticate requests.

**Headers:** `Authorization: Bearer <access_token>`

**Response `200`:**
```json
{
  "valid": true,
  "user_id": "uuid",
  "username": "vnguyen",
  "role": "Super Admin"
}
```

**Error `401`:** Token invalid, expired, or blacklisted.

---

### GET /auth/.well-known/jwks.json

Public key in JWK Set format. Other services use this to verify JWTs locally without calling `/auth/verify` on every request.

**Response `200`:**
```json
{
  "keys": [
    {
      "kty": "RSA",
      "use": "sig",
      "alg": "RS256",
      "kid": "dso-auth-key-1",
      "n": "...",
      "e": "AQAB"
    }
  ]
}
```

---

### GET /auth/sessions

List all active sessions for the authenticated user.

**Headers:** `Authorization: Bearer <access_token>`

**Response `200`:**
```json
[
  {
    "id": "uuid",
    "ip_address": "192.168.1.10",
    "user_agent": "Mozilla/5.0 ...",
    "created_at": "2026-04-19T10:00:00Z",
    "expires_at": "2026-04-26T10:00:00Z",
    "is_current": true
  }
]
```

---

### DELETE /auth/sessions/{session_id}

Revoke a specific session by ID.

**Headers:** `Authorization: Bearer <access_token>`

**Response `200`:** `{ "message": "Session revoked" }`  
**Error `404`:** Session not found or belongs to another user.

---

### POST /auth/2fa/setup

Generate a TOTP secret and provisioning URI for the authenticated user. The secret is saved but 2FA is not yet enabled — call `/auth/2fa/verify` with a valid code to activate it.

**Headers:** `Authorization: Bearer <access_token>`

**Response `200`:**
```json
{
  "provisioning_uri": "otpauth://totp/DSO%20MCP%20Controller:vnguyen?secret=JBSWY3DPEHPK3PXP&issuer=DSO+MCP+Controller",
  "secret": "JBSWY3DPEHPK3PXP"
}
```

Scan the `provisioning_uri` with any TOTP app (Google Authenticator, Authy, 1Password).

---

### POST /auth/2fa/verify

Confirm a TOTP code to activate 2FA on the account.

**Headers:** `Authorization: Bearer <access_token>`

**Request:**
```json
{ "totp_code": "123456" }
```

**Response `200`:** `{ "message": "2FA enabled successfully" }`  
**Error `400`:** 2FA setup not initiated (call `/auth/2fa/setup` first).  
**Error `401`:** Invalid TOTP code.

---

### GET /health

Infrastructure health check.

**Response `200`:**
```json
{
  "status": "ok",
  "checks": {
    "database": "ok",
    "redis": "ok"
  }
}
```

`status` is `"degraded"` if any check fails.

---

## Project Structure

```
auth-service/
├── app/
│   ├── main.py               # FastAPI app, CORS, lifespan (Redis init/close)
│   ├── config.py             # Settings loaded from root ../../.env
│   ├── database.py           # SQLAlchemy async engine → PgBouncer
│   ├── redis_client.py       # Async Redis connection
│   ├── deps.py               # require_auth FastAPI dependency
│   ├── models/
│   │   └── auth.py           # User, Role, Session ORM models
│   ├── schemas/
│   │   └── auth.py           # Pydantic request/response models
│   ├── routers/
│   │   ├── auth.py           # All /auth/* endpoints
│   │   └── health.py         # GET /health
│   └── services/
│       ├── jwt_service.py    # RS256 sign/verify, JWKS builder
│       └── auth_service.py   # bcrypt verify, session CRUD, TOTP helpers
├── keys/
│   ├── private.pem           # RS256 private key (gitignored)
│   └── public.pem            # RS256 public key (gitignored)
├── generate_keys.sh          # One-time key generation script
├── requirements.txt
├── Dockerfile
└── .env.example
```

---

## Authentication Flow

```
Client                    AuthService              PostgreSQL        Redis
  │                           │                        │               │
  │  POST /auth/login         │                        │               │
  │ ─────────────────────────►│                        │               │
  │                           │  SELECT user + role    │               │
  │                           │ ──────────────────────►│               │
  │                           │  bcrypt.checkpw()      │               │
  │                           │  INSERT session        │               │
  │                           │ ──────────────────────►│               │
  │                           │  SETEX session:{token} │               │
  │                           │ ──────────────────────────────────────►│
  │  200 + access_token       │                        │               │
  │  Set-Cookie: dso_refresh  │                        │               │
  │◄─────────────────────────│                        │               │
  │                           │                        │               │
  │  POST /auth/refresh       │                        │               │
  │ (cookie auto-sent)        │                        │               │
  │ ─────────────────────────►│                        │               │
  │                           │  GET session:{token}   │               │
  │                           │ ──────────────────────────────────────►│
  │                           │  rotate refresh token  │               │
  │  200 + new access_token   │                        │               │
  │◄─────────────────────────│                        │               │
  │                           │                        │               │
  │  POST /auth/logout        │                        │               │
  │ ─────────────────────────►│                        │               │
  │                           │  SETEX jwt_blacklist:  │               │
  │                           │  {jti}  (until expiry) │               │
  │                           │ ──────────────────────────────────────►│
  │                           │  UPDATE session        │               │
  │                           │  SET revoked_at=now()  │               │
  │                           │ ──────────────────────►│               │
  │  200 + clear cookie       │                        │               │
  │◄─────────────────────────│                        │               │
```

---

## JWT Payload

```json
{
  "sub": "uuid",
  "username": "vnguyen",
  "role": "Super Admin",
  "jti": "uuid",
  "iat": 1713520800,
  "exp": 1713521700,
  "iss": "dso-mcp-controller"
}
```

- **Algorithm:** RS256
- **Expiry:** 15 minutes (configurable via `JWT_ACCESS_EXPIRY_MINUTES`)
- **Revocation:** `jti` is written to Redis on logout with TTL = remaining lifetime

---

## Redis Key Patterns

| Key | TTL | Value | Purpose |
|-----|-----|-------|---------|
| `session:{refresh_token}` | 7 days | `user_id` | Fast session lookup on refresh |
| `jwt_blacklist:{jti}` | Until token expiry | `"1"` | Revoked access tokens |

---

## Database Access

Connects as `svc_auth` via PgBouncer (transaction pooling mode).

| Schema | Access |
|--------|--------|
| `auth.*` | Full — owns `users`, `sessions`, `access_tokens` |
| `rbac.*` | SELECT only — reads `roles` for role name on login |

> **PgBouncer note:** `statement_cache_size=0` is set on the asyncpg connection to disable prepared statements, which are incompatible with PgBouncer transaction pooling.

---

## Environment Variables

All read from root `../../.env`. Key variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `PGBOUNCER_HOST` | `localhost` | PgBouncer host |
| `PGBOUNCER_PORT` | `6432` | PgBouncer port |
| `POSTGRES_DB` | `dso` | Database name |
| `DB_AUTH_USER` | `svc_auth` | Service DB user |
| `DB_AUTH_PASSWORD` | — | Service DB password |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PASSWORD` | — | Redis password |
| `JWT_PRIVATE_KEY_PATH` | `./keys/private.pem` | RS256 signing key |
| `JWT_PUBLIC_KEY_PATH` | `./keys/public.pem` | RS256 verification key |
| `JWT_ACCESS_EXPIRY_MINUTES` | `15` | Access token lifetime |
| `JWT_REFRESH_EXPIRY_DAYS` | `7` | Refresh token lifetime |
| `JWT_ISSUER` | `dso-mcp-controller` | JWT `iss` claim |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed CORS origins |

---

## Default Seed User

Created by `database/init/03-seed.sql`:

| Field | Value |
|-------|-------|
| Username | `vnguyen` |
| Password | `Admin@DSO2026!` |
| Role | Super Admin |
| 2FA | Disabled |

Change the password immediately after first login via Admin → User Control.
