import logging

logger = logging.getLogger(__name__)
logging.basicConfig(
  format='%(levelname)-8s %(asctime)s %(message)s',
  level=logging.INFO,
  datefmt='%Y-%m-%d %H:%M:%S'
)

def add_user_to_project(GITLAB_CLIENT, project_id: int, user_id: int, access_level: int) -> dict:
  """Add a member to a GitLab project with a specific access level."""
  try:
    project = GITLAB_CLIENT.projects.get(project_id)
    member = project.members.create({'user_id': user_id, 'access_level': access_level})
    logger.info(f"User {user_id} added to project {project_id} with access level {access_level}")
    return {"project_id": project_id, "user_id": user_id, "access_level": access_level}
  except Exception as e:
    logger.error(f"Failed to add user {user_id} to project {project_id}: {e}")
    raise

def update_member_access_level(GITLAB_CLIENT, project_id: int, user_id: int, new_access_level: int) -> dict:
  """Update a member's access level in a GitLab project."""
  try:
    project = GITLAB_CLIENT.projects.get(project_id)
    member = project.members.get(user_id)
    member.access_level = new_access_level
    member.save()
    logger.info(f"User {user_id} access level updated to {new_access_level} in project {project_id}")
    return {"project_id": project_id, "user_id": user_id, "new_access_level": new_access_level}
  except Exception as e:
    logger.error(f"Failed to update access level for user {user_id} in project {project_id}: {e}")
    raise

def remove_user_from_project(GITLAB_CLIENT, project_id: int, user_id: int) -> dict:
  """Remove a member from a GitLab project."""
  try:
    project = GITLAB_CLIENT.projects.get(project_id)
    member = project.members.get(user_id)
    member.delete()
    logger.info(f"User {user_id} removed from project {project_id}")
    return {"project_id": project_id, "user_id": user_id, "status": "removed"}
  except Exception as e:
    logger.error(f"Failed to remove user {user_id} from project {project_id}: {e}")
    raise