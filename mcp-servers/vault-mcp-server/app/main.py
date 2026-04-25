import logging
import os
import yaml
import hvac
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

logging.basicConfig(
  format='%(levelname)-8s %(asctime)s %(message)s',
  level=os.getenv("LOG_LEVEL", "INFO").upper(),
  datefmt='%Y-%m-%d %H:%M:%S'
)

from .config import VAULT_ADDR, VAULT_TOKEN, PORT, LOG_LEVEL, HOST
from .tools import secrets

app = FastAPI(title="Vault MCP Server", description="MCP bridge for Hashicorp Vault - secrets management and operations", version="1.0.0")
logger = logging.getLogger(__name__)

class ToolCallRequest(BaseModel):
  name: str
  argument: dict = {}

VAULT_CLIENT = None
VAULT_AUTH_OK = False

def _check_vault_auth() -> bool:
  """Check Vault authentication using requests."""
  try:
    hvac.Client(url=VAULT_ADDR, token=VAULT_TOKEN).auth.token.lookup_self()
    logger.info("Vault authentication successful")
    return True
  except Exception as exc:
    logger.error(f"Vault auth failed: {exc}")
    return False

def _build_tool_registry() -> dict:
  """Build dynamic tool registry from mcp.yaml tools - auto-discover from modules."""
  registry = {}
  available_modules = {"secrets": secrets}

  try:
    with open("app/mcp.yaml", "r") as f:
      mcp_config = yaml.safe_load(f)

    if not mcp_config or "tools" not in mcp_config:
      logger.warning("No tools found in mcp.yaml")
      return registry

    tools_list = mcp_config.get("tools", [])

    for tool_item in tools_list:
      # Extract tool name from mcp.yaml entry
      if isinstance(tool_item, dict) and "name" in tool_item:
        tool_name = tool_item["name"]
      else:
        continue

      # Auto-discover: try each module for the tool function
      tool_fn = None
      for module_name, module in available_modules.items():
        if hasattr(module, tool_name):
          tool_fn = getattr(module, tool_name)
          logger.debug(f"Found tool {tool_name} in {module_name}")
          break

      if tool_fn:
        registry[tool_name] = tool_fn
      else:
        logger.warning(f"Tool {tool_name} (from mcp.yaml) not found in any module")

  except Exception as e:
    logger.error(f"Failed to build tool registry: {e}")

  return registry

def _call_tool(tool_name: str, arguments: dict) -> dict:
  """Dispatch tool calls dynamically based on registry."""
  if not VAULT_CLIENT or not VAULT_AUTH_OK:
    return {"error": "Vault not authenticated", "status": "failed"}

  # Build registry on each call (or cache if needed)
  registry = _build_tool_registry()

  if tool_name not in registry:
    return {"error": f"Unknown tool: {tool_name}", "status": "failed"}

  try:
    tool_fn = registry[tool_name]
    result = tool_fn(VAULT_CLIENT, **arguments)
    return {"result": result, "status": "success"}

  except TypeError as e:
    logger.error(f"Tool call error - missing args: {e}")
    return {"error": f"Invalid arguments: {e}", "status": "failed"}
  except Exception as e:
    logger.error(f"Tool execution error: {e}")
    return {"error": str(e), "status": "failed"}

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
  """Startup event to check Vault connection."""
  global VAULT_AUTH_OK, VAULT_CLIENT
  try:
    VAULT_CLIENT = hvac.Client(url=VAULT_ADDR, token=VAULT_TOKEN, verify=False)
    VAULT_AUTH_OK = _check_vault_auth()
  except Exception as e:
    logger.error(f"Failed to initialize Vault client: {e}")
    VAULT_AUTH_OK = False

  tools = _list_tools()
  tool_names = [t["name"] for t in tools]
  vault_status = "OK" if VAULT_AUTH_OK else "FAILED"

  logger.info("=" * 60)
  logger.info("Vault MCP Server starting")
  logger.info("  Host      : %s:%s", HOST, PORT)
  logger.info("  Vault     : %s [%s]", VAULT_ADDR, vault_status)
  logger.info("  Tools     : %d loaded — %s", len(tool_names), ", ".join(tool_names) or "none")
  logger.info("  LogLevel  : %s", LOG_LEVEL)
  logger.info("=" * 60)  

@app.on_event("shutdown")
def shutdown_event():
  """Shutdown event to clean up resources."""
  global VAULT_AUTH_OK, VAULT_CLIENT
  VAULT_AUTH_OK = False
  VAULT_CLIENT = None
  logger.info("Vault connection closed.") 

@app.get("/health")
def health_check():
  """Health check Vault MCP endpoint."""
  return {
    "status": "healthy",
    "vault_mcp": "running",
    "vault_server": "connected" if VAULT_AUTH_OK else "disconnected"
  }

@app.post("/mcp/tools")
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

@app.post("/tools/call")
def call_tool(request: ToolCallRequest):
  """Execute a Vault tool by name with arguments."""
  logger.info(f"Tool call: {request.name} with args: {request.argument}")

  result = _call_tool(request.name, request.argument)
  return result

if __name__ == "__main__":
  uvicorn.run(app, host=HOST, port=PORT)
