import logging

logger = logging.getLogger(__name__)
logging.basicConfig(
  format='%(levelname)-8s %(asctime)s %(message)s',
  level=logging.INFO,
  datefmt='%Y-%m-%d %H:%M:%S'
)

def create_project(GITLAB_CLIENT, project_name: str, namespace_id: int = None) -> dict:
  """Create a new GitLab project."""
  try:
    project_data = {
      'name': project_name,
      'namespace_id': namespace_id
    } if namespace_id else {'name': project_name}
    
    project = GITLAB_CLIENT.projects.create(project_data)
    logger.info(f"Project '{project_name}' created successfully with ID {project.id}")
    return {"id": project.id, "name": project.name, "web_url": project.web_url}
  except Exception as e:
    logger.error(f"Failed to create project '{project_name}': {e}")
    raise

def delete_project(GITLAB_CLIENT, project_id: int) -> dict:
  """Delete a GitLab project by ID."""
  try:
    project = GITLAB_CLIENT.projects.get(project_id)
    project.delete()
    logger.info(f"Project with ID {project_id} deleted successfully")
    return {"id": project_id, "status": "deleted"}
  except Exception as e:
    logger.error(f"Failed to delete project with ID {project_id}: {e}")
    raise

def list_projects(GITLAB_CLIENT, namespace_id: int = None) -> list[dict]:
  """List GitLab projects, optionally filtered by namespace."""
  try:
    if namespace_id:
      projects = GITLAB_CLIENT.projects.list(namespace_id=namespace_id, all=True)
    else:
      projects = GITLAB_CLIENT.projects.list(all=True)
    
    project_list = [{"id": p.id, "name": p.name, "web_url": p.web_url} for p in projects]
    logger.info(f"Retrieved {len(project_list)} projects")
    return project_list
  except Exception as e:
    logger.error(f"Failed to list projects: {e}")
    raise