import os
from dotenv import load_dotenv

load_dotenv()

HOST      = os.getenv("HOST", "localhost")
PORT      = int(os.getenv("PORT", "8090"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

GITLAB_ADDR = os.getenv("GITLAB_ADDR", "http://127.0.0.1:8200")
GITLAB_TOKEN = os.getenv("GITLAB_TOKEN", "dso_gitlab_token_dev")
