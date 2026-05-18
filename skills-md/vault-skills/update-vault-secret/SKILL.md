---
name: update-vault-secret
description: Update a secret in vault secret
---
## Overview
This skill allows you to update a secret in Vault using the Vault MCP Server. You can specify the KV path, the secret data, and the mount point (if using KV v2).
## API Endpoint
To update a secret, you can use the following API endpoint:
### `POST /tools/call`
**Request**
```json{
  "name": "update_secret",
  "argument": {
    "path": "secret/data/myapp",
    "data": {
      "username": "admin",
      "password": "newsecret"
    },
    "mount": "kv2"
  }}```
**Response**
```json{
  "result": {
    "message": "Secret updated successfully",
    "secret_path": "secret/data/myapp",
    "keys": ["username", "password"],
    "data": {
      "username": "admin",
      "password": "newsecret"
    }
  },
  "status": "success"
}```
## Parameters
- `path`: The KV path where the secret is stored (e.g., `secret/data/myapp`).
- `data`: An object containing the updated secret data (e.g., `{"username": "admin", "password": "newsecret"}`).
- `mount`: (Optional) The mount point for KV v2 (e.g., `kv2`). If not specified, it defaults to `kv`.
## Example Usage
To update a secret at the path `secret/data/myapp` with the username `admin` and password `newsecret`, you can send the following request:
```json{
  "name": "update_secret",
  "argument": {
    "path": "secret/data/myapp",
    "data": {
      "username": "admin",
      "password": "newsecret"
    },
    "mount": "kv2"
  }}```
If the secret is updated successfully, you will receive the following response:
```json{
  "result": {
    "message": "Secret updated successfully",
    "secret_path": "secret/data/myapp",
    "keys": ["username", "password"],
    "data": {
      "username": "admin",
      "password": "newsecret"
    }
  },
  "status": "success"
}```
## Error Handling
If there is an error while updating the secret, you will receive a response similar to the following:
```json{
  "result": {
    "message": "Failed to update secret",
    "error": "Detailed error message here"
  },
  "status": "error"
}```
Make sure to check the error message for details on what went wrong and how to fix it.
## How to Use
1. Validate Authentication, Connection and Permission:
  Ensure you have the necessary permissions to update secrets in Vault.
2. Update Vault Secret:
  Send a POST request to the `/tools/call` endpoint with the appropriate parameters to update a secret.
3. Validate Response:
  Check the response for confirmation that the secret was updated successfully or for any error messages if the operation failed.