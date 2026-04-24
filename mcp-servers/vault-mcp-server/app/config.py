import os
from dotenv import load_dotenv

load_dotenv()

HOST      = os.getenv("HOST", "localhost")
PORT      = int(os.getenv("PORT", "8090"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

VAULT_ADDR = os.getenv("VAULT_ADDR", "http://127.0.0.1:8200")
VAULT_TOKEN = os.getenv("VAULT_TOKEN", "dso_vault_token_dev")
