import logging

logger = logging.getLogger(__name__)

def list_secrets(VAULT_CLIENT: any, path: str = "", mount: str = "kv2") -> list:
  """List secrets at a given path in Vault."""
  try:
    secrets = VAULT_CLIENT.secrets.kv.v2.list_secrets(
      path=path,
      mount=mount
    )
    logger.info(f"Secrets listed successfully at path: {path}")
    return secrets.get("data", {}).get("keys", [])
  except Exception as e:
    logger.error(f"Error listing secrets: {e}")
    return []

def update_secret(VAULT_CLIENT: any, path: str, data: dict, mount: str = "kv2") -> bool:
  """Update an existing secret in Vault."""
  try:
    secret = VAULT_CLIENT.secrets.kv.v2.path(
      path=path,
      mount=mount
    ).read()
    logger.info(f"Existing secret read successfully at path: {path}")
    return secret.get("data", {}).get("data", {})
  except Exception as e:
    logger.error(f"Error reading existing secret for update: {e}")
    return False
  
def read_secret(VAULT_CLIENT: any, path: str, mount: str = "kv2") -> dict:
  """Read a secret from Vault."""
  try:
    secret = VAULT_CLIENT.secrets.kv.v2.read_secret_version(
      path=path,
      mount=mount
    )
    logger.info(f"Secret read successfully at path: {path}")
    return secret.get("data", {}).get("data", {})
  except Exception as e:
    logger.error(f"Error reading secret: {e}")
    return {}
  
def write_secret(VAULT_CLIENT: any, path: str, data: dict, mount: str = "kv2") -> bool:
  """Create or update a secret in Vault."""
  try:
    VAULT_CLIENT.secrets.kv.v2.create_or_update_secret(
      path=path,
      secret=data,
      mount=mount
    )
    logger.info(f"Secret created/updated successfully at path: {path}")
    return True
  except Exception as e:
    logger.error(f"Error creating/updating secret: {e}")
    return False

def delete_secret(VAULT_CLIENT: any, path: str, mount: str = "kv2") -> bool:
  """Delete a secret from Vault."""
  try:
    VAULT_CLIENT.secrets.kv.v2.delete_secret(
      path=path,
      mount=mount
    )
    logger.info(f"Secret deleted successfully at path: {path}")
    return True
  except Exception as e:
    logger.error(f"Error deleting secret: {e}")
    return False
