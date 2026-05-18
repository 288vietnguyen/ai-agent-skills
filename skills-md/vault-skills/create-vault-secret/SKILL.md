---
name: create-vault-secret
description: Create a secret in Vault using the Vault MCP Server.
---
## Overview
This skill allows you to create a secret in Vault using the Vault MCP Server. You can specify the KV path, the secret data, and the mount point (if using KV v2).
## API Endpoint
To create a secret, you can use the following API endpoint:
### `POST /tools/call`
**Request**
```json{
  "name": "create_secret",
  "argument": {
    "path": "secret/data/myapp",
    "data": {
      "username": "admin",
      "password": "secret"
    },
    "mount": "kv2"
  }
}```
**Response**
```json{
  "result": {
    "message": "Secret created successfully",
    "secret_path": "secret/data/myapp",
    "keys": ["username", "password"],
    "data": {
      "username": "admin",
      "password": "secret"
    }
  },
  "status": "success"
}```
## Parameters
- `path`: The KV path where the secret will be stored (e.g., `secret/data/myapp`).
- `data`: An object containing the secret data (e.g., `{"username": "admin", "password": "secret"}`).
- `mount`: (Optional) The mount point for KV v2 (e.g., `kv2`). If not specified, it defaults to `kv`.
## Example Usage
To create a secret at the path `secret/data/myapp` with the username `admin` and password `secret`, you can send the following request:
```json{
  "name": "create_secret",
  "argument": {
    "path": "secret/data/myapp",
    "data": {
      "username": "admin",
      "password": "secret"
    },
    "mount": "kv2"
  }
}```
If the secret is created successfully, you will receive the following response:
```json{
  "result": {
    "message": "Secret created successfully",
    "secret_path": "secret/data/myapp",
    "keys": ["username", "password"],
    "data": {
      "username": "admin",
      "password": "secret"
    }
  },
  "status": "success"
}```
## Error Handling
If there is an error while creating the secret, you will receive a response with the error message and a status of "error". For example:
```json{
  "result": {
    "error": "Failed to create secret: permission denied"
  },
  "status": "error"
}```
Make sure to check the error message for details on what went wrong and how to fix it.

## How to Use
1. Validate Authentication, Connection and Permission:
  Ensure you have the necessary permissions to create secrets in Vault.
2. Create Vault Secret:
  Send a POST request to the `/tools/call` endpoint with the appropriate parameters to create a secret.
3. Validate Response:
  Check the response for confirmation that the secret was created successfully or for any error messages if the operation failed.