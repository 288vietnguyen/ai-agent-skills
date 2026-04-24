import logging
import yaml
import gitlab
import uvicorn
from fastapi import FastAPI

from .config import (
  HOST,
  PORT,
  LOG_LEVEL,
  GITLAB_TOKEN,
  GITLAB_ADDR,
)

app = FastAPI(title="GitLab MCP Server", description="MCP bridge for GitLab - project and group management")
logger = logging.getLogger(__name__)
logging.basicConfig(
  format='%(levelname)-8s %(asctime)s %(message)s',
  level=LOG_LEVEL,
  datefmt='%Y-%m-%d %H:%M:%S'
)

def _check_gitlab_auth() -> bool:
  """Check GitLab authentication using python-gitlab."""
  try:
    gl = gitlab.Gitlab(GITLAB_ADDR, private_token=GITLAB_TOKEN)
    gl.auth()
    logger.info("GitLab authentication successful")
    return True
  except Exception as exc:
    logger.error(f"GitLab auth failed: {exc}")
    return False
  
def _list_tools() -> list[dict]:
  """List all available tools in the MCP server, supporting different mcp.yaml formats."""
  try:
    with open("app/mcp.yaml", "r") as f:
      mcp_config = yaml.safe_load(f)
    if not mcp_config or "tools" not in mcp_config:
      logger.warning("No tools found in mcp.yaml")
      return []
    
    tools_list = mcp_config["tools"]
    tools = []
    
    # Handle both list of dicts (new structured format) and list of dict(name: desc) (old format)
    for item in tools_list:
      if isinstance(item, dict) and "name" in item:
        # Structured format - return as-is
        tools.append(item)
      elif isinstance(item, dict):
        # Old format: {name: desc}
        name, desc = next(iter(item.items()))
        tools.append({"name": name, "description": desc})
      else:
        logger.warning(f"Skipping invalid tool format: {item}")
    
    return tools
  except Exception as e:
    logger.error(f"Failed to load mcp.yaml: {e}")
    return []
  
@app.on_event("startup")
def startup_event():
  """Startup event to check GitLab authentication and load tools."""
  if not _check_gitlab_auth():
    logger.error("GitLab authentication failed. Exiting.")
    raise RuntimeError("GitLab authentication failed")
  tools = _list_tools()
  logger.info(f"Loaded {len(tools)} tools from mcp.yaml") 

@app.on_event("shutdown")
def shutdown_event():
  """Shutdown event to perform any cleanup if necessary."""
  logger.info("GitLab MCP Server is shutting down.")

@app.get("/health")
def health_check():
  """Health check endpoint to verify server is running."""
  return {
    "status": "healthy",
    "gitlab_mcp": "running",
    "gitlab_server": "connected" if _check_gitlab_auth() else "disconnected"
  }

@app.get("/mcp/tools")
def list_mcp_tools():
  """List all MCP tools."""
  return {"tools": _list_tools()}

@app.post("/inspect")
def inspect_mcp(request: dict):
  """MCP inspect endpoint for JSON-RPC tools/list."""
  try:
    if request.get("jsonrpc") != "2.0" or request.get("method") != "tools/list":
      return {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": -32600, "message": "Invalid Request"}}
    
    tools = _list_tools()
    result = {
      "tools": tools,
      "nextCursor": "next-page-cursor"  # Stub for pagination
    }
    
    response = {
      "jsonrpc": "2.0",
      "id": request.get("id", 1),
      "result": result
    }
    return response
  except Exception as e:
    logger.error(f"Inspect error: {e}")
    return {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": -32603, "message": str(e)}}
  
if __name__ == "__main__":
  uvicorn.run(app, host=HOST, port=PORT)