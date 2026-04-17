---
name: init-terraform-code
description: Initialize new Terraform change request code. Uses Amazon MemoryDB (Redis VSS) to check for similar past executions — on a cache hit, skips validation/clone/fetch and reuses cached context. Otherwise runs the full flow: validates workspace, clones repo, fetches standards from S3, generates code via Bedrock (Claude Opus 4.6), pushes to SCM, and stores the execution in memory for future reuse.
compatibility: Requires the dso-terraform MCP server. Requires network access to Terraform Enterprise, AWS S3, Amazon Bedrock, Amazon MemoryDB, and SCM (e.g., GitHub, GitLab).
metadata:
  author: dso-ai
  version: "4.0"
---

# Init Terraform Code

## When to use this skill
Use this skill when you need to initialize new Terraform code for a change request. The skill first checks MemoryDB for similar past executions — if found, it skips Steps 1-3 and reuses cached context. Otherwise it runs the full flow: validates the workspace, fetches standards, generates code, and pushes to SCM. After each successful run, the execution context is stored in MemoryDB for future reuse.

## Required Inputs

### Environment Variables
Set these before running (consumed by the MCP server):
```bash
# Terraform Enterprise
export TFE_URL="https://app.terraform.io"     # Terraform Enterprise base URL
export TFE_TOKEN="your-user-or-team-token"     # API token (org tokens NOT supported)

# AWS (S3 + Bedrock)
export AWS_REGION="ap-southeast-1"             # AWS region for S3 and Bedrock
export STANDARDS_PREFIX="standards/"           # S3 key prefix for standards files
export STANDARDS_FILES="structure.md,requirements.md,best_practices.md"  # Comma-separated .md files to fetch
export BEDROCK_MODEL_ID="us.anthropic.claude-opus-4-6-20250610"  # (optional) Bedrock model override

# Amazon MemoryDB (optional — enables memory/caching)
export MEMORYDB_HOST="clustercfg.xxx.memorydb.ap-southeast-1.amazonaws.com"
export MEMORYDB_PORT="6379"                    # Default Redis port
export MEMORYDB_USERNAME="default"             # MemoryDB ACL username
export MEMORYDB_PASSWORD="your-password"       # MemoryDB ACL password
export MEMORY_SIMILARITY_THRESHOLD="0.85"      # Cosine similarity threshold (0-1)
export MEMORY_TTL_DAYS="90"                    # Days to keep cached contexts
```

### Tool Arguments
- `workspace_id` (required) - The Terraform workspace ID (e.g., `ws-CZcmD7eagjhyX0vN`)
- `plan_result` (required) - JSON output from the `plan-terraform-workspace` skill
- `standards_bucket` (required) - S3 bucket name containing Terraform standards
- `change_request` (required) - Description of the change request to implement
- `branch` (required) - Branch name for the change request

## Rules

1. **Always check memory first.** Step 0 (`init_check_memory`) MUST run before any other step. Never run validate, clone, or fetch before checking the cache.
2. **On cache hit, skip Steps 1-3.** When `init_check_memory` returns `cache_hit: true`, do NOT call `init_validate_clean_state`, `init_clone_workspace_repo`, or `init_fetch_standards`. Pass the `cached_context` directly to `init_generate_code` via the `cached_context` argument.
3. **On cache miss, run all steps in order.** Steps 1 → 2 → 3 → 4 → 5 must execute sequentially. Do not skip or reorder steps.
4. **Always read existing workspace code fresh.** Even on a cache hit, existing `.tf` files must be read from the cloned repo — never from cache. Code can change outside the AI flow.
5. **Branch naming and merge request.** When creating a new branch to push code to SCM, the branch name MUST start with `feature/` (e.g., `feature/CR-123`). Never push directly to the default branch. After pushing, automatically create a merge request targeting the workspace's `vcs_branch`.
6. **Stop on any step failure.** If any step returns `exit_code: 1`, abort the entire flow. Do not continue to the next step.
7. **Memory is optional.** If `MEMORYDB_HOST` is not set or MemoryDB is unreachable, run the full flow (Steps 1-5) without error. Memory failures must never block code generation.
8. **Reuse existing VCS modules.** If the workspace repository already contains common modules (e.g., `module-nonprod/s3`, `module-prod/networking`), the generated code MUST reference and reuse them via `module` blocks. Do NOT create new module definitions when a suitable one already exists in the repo.

---

## MCP Tools

All steps are executed via the **dso-terraform** MCP server. The subagent calls these tools:

| Step | MCP Tool | Description |
|------|----------|-------------|
| 0 | `init_check_memory` | Check MemoryDB for similar past executions |
| 1 | `init_validate_clean_state` | Verify workspace has 0 resource changes |
| 2 | `init_clone_workspace_repo` | Clone the workspace VCS repository |
| 3 | `init_fetch_standards` | Download standards from S3 |
| 4 | `init_generate_code` | Generate Terraform code via Bedrock |
| 5 | `init_push_to_scm` | Push code to SCM and create merge request |

---

## Flow

### Step 0: Memory Lookup (Run First)
**This step runs BEFORE all other steps.** When `MEMORYDB_HOST` is configured, check MemoryDB for similar past executions using Cohere Embed V4 vector search.

**MCP tool call:**
```
init_check_memory(change_request="$CHANGE_REQUEST")
```

**Output:** JSON with `cache_hit` boolean.

- **CACHE HIT** (`cache_hit: true`): **Skip Steps 1-3 entirely.** Pass the `cached_context` JSON directly to Step 4 via the `cached_context` argument. Cached standards, VCS URL, and templates are reused. Existing workspace code is always read fresh.
- **CACHE MISS** (`cache_hit: false`): Run the full flow (Steps 1-5) as normal.
- **Memory unavailable**: `cache_hit: false` with reason. Run full flow (graceful degradation).

**Example flow with cache check:**
```
# Step 0: Check memory FIRST
result = init_check_memory(change_request="$CHANGE_REQUEST")

if result.cache_hit == true:
    # Skip Steps 1-3, pass cached context to Step 4
    init_generate_code(
        change_request="$CHANGE_REQUEST",
        cached_context=result.cached_context,
        standards_dir="./standards",
        workspace_dir="$WORKSPACE_DIR",
        output_dir="./generated"
    )
else:
    # Run full flow: Steps 1-3, then Step 4 without cached_context
    init_validate_clean_state(plan_result="$PLAN_RESULT_JSON")
    init_clone_workspace_repo(workspace_id="$WORKSPACE_ID")
    init_fetch_standards(bucket="$STANDARDS_BUCKET")
    init_generate_code(change_request="$CHANGE_REQUEST", ...)

# Step 5: Push
init_push_to_scm(...)
```

**Data stored per execution** (after Step 4):
- Change request text + embedding vector (1536-dim, Cohere Embed V4)
- Workspace metadata: ID, name, VCS URL, branch, working directory
- Standards content (all `.md` files)
- Templates used for code generation
- Generated Terraform code output
- Execution mode (CREATE/MODIFY) and resource types
- Steps executed and timestamp
- TTL (default: 90 days, configurable via `MEMORY_TTL_DAYS`)

**Not stored:** Existing workspace code — always read fresh from the repo since it can be modified outside the AI flow.

---

### Step 1: Validate Clean State
Verify the workspace is clean using the output from the `plan-terraform-workspace` skill. The plan result must show 0 resource changes (no drift).

**MCP tool call:**
```
init_validate_clean_state(plan_result="$PLAN_RESULT_JSON")
```

**Validates:**
- Last run status is a terminal success state (`planned`, `planned_and_finished`, `applied`)
- Resource changes count is **0** (additions = 0, changes = 0, destructions = 0)

**exit_code 0** = pass (workspace is clean), **exit_code 1** = fail (abort the skill).

---

### Step 2: Clone Workspace Repository
Retrieve VCS configuration from the workspace and clone the source code repository. The SCM domain is auto-detected from the workspace VCS config.

**MCP tool call:**
```
init_clone_workspace_repo(workspace_id="$WORKSPACE_ID", clone_dir="./workspace-repo")
```

**Actions:**
1. Fetches workspace VCS config via `GET /api/v2/workspaces/{workspace_id}`
2. Uses `repository-http-url` from `data.vcs-repo` as the clone URL
3. Clones the repository to the specified directory

**Output:** JSON with clone details:
- `repo_identifier` — SCM repository (e.g., `org/repo`)
- `clone_dir` — Local path to the cloned repo
- `working_dir` — Terraform working directory within the repo
- `default_branch` — Repository default branch

**exit_code 0** = cloned successfully, **exit_code 1** = failed.

---

### Step 3: Fetch Standards from S3
Download Terraform standards (`.md` files) from an S3 bucket. The prefix and file list are configured via environment variables.

**MCP tool call:**
```
init_fetch_standards(bucket="$STANDARDS_BUCKET", output_dir="./standards")
```

**Configuration (env vars):**
- `STANDARDS_PREFIX` — S3 key prefix (default: `standards/`)
- `STANDARDS_FILES` — Comma-separated list of `.md` filenames to download (e.g., `structure.md,requirements.md,best_practices.md`)

Both can be overridden via the `prefix` and `files` tool arguments.

**Example files:**
- `structure.md` — Required file/directory structure for Terraform projects
- `requirements.md` — Coding requirements and constraints
- `best_practices.md` — Best practices and naming conventions

**Output:** JSON listing all downloaded standard files with their local paths.

**exit_code 0** = standards fetched, **exit_code 1** = failed.

---

### Step 4: Generate Terraform Code via Amazon Bedrock
Send a prompt to Amazon Bedrock (Claude Opus 4.6) with full context to generate compliant Terraform code. The tool auto-detects whether this is a **CREATE** or **MODIFY** request.

**MCP tool call:**
```
init_generate_code(
    change_request="$CHANGE_REQUEST",
    standards_dir="./standards",
    workspace_dir="./workspace-repo/$WORKING_DIR",
    output_dir="./generated",
    workspace_id="$WORKSPACE_ID",
    workspace_name="$WORKSPACE_NAME",
    vcs_repo_url="$VCS_REPO_URL",
    vcs_branch="$VCS_BRANCH"
)
```

**Two modes:**

- **CREATE mode** — Triggered when the change request contains creation keywords (`create`, `add`, `new`, `provision`, `deploy`, `setup`, `set up`, `init`) **and** a known resource type keyword (e.g., `s3`). The prompt includes resource templates from the `assets/terraform-template/` folder as reference patterns.
- **MODIFY mode** — When no new resource creation is detected. The prompt includes only existing workspace code and standards.

**Resource template structure** (`assets/terraform-template/`):
```
assets/terraform-template/
├── module-nonprod/
│   └── s3/                    # S3 module template
│       ├── main.tf
│       ├── variables.tf
│       ├── outputs.tf
│       ├── data.tf
│       └── context.tf
└── regions/
    └── region-code/
        └── environment/       # Environment-level template
            ├── locals.tf
            ├── main.tf
            ├── provider.tf
            └── data.tf
```

**Prompt sent to Bedrock includes:**
- **Change request** — what needs to be implemented
- **All standards `.md` files** — fetched from S3 in Step 3
- **Resource templates** (CREATE mode only) — matching templates from assets folder
- **Existing code** — all `.tf` files from the cloned workspace for context

**Optional arguments:**
- `assets_dir` — Override default assets/terraform-template path
- `model_id` — Override Bedrock model ID
- `region` — Override AWS region
- `cached_context` — JSON from init_check_memory (skips internal memory lookup)

**Model:** `us.anthropic.claude-opus-4-6-20250610` (configurable via `model_id` argument or `BEDROCK_MODEL_ID` env var)

**Output:** Generated Terraform files in the output directory, following the organizational standard structure.

**exit_code 0** = code generated successfully, **exit_code 1** = generation failed.

---

### Step 5: Update, Commit, Push to SCM, and Create Merge Request
Copy generated code into the cloned workspace repo, commit, push to a `feature/` branch, and auto-create a merge request targeting the workspace's VCS branch.

**MCP tool call:**
```
init_push_to_scm(
    repo_dir="./workspace-repo",
    source_dir="./generated",
    working_dir="$WORKING_DIR",
    branch="feature/$CR_ID",
    target_branch="$VCS_BRANCH",
    commit_message="Init Terraform code for change request $CR_ID"
)
```

**Branch naming:** All branches MUST start with `feature/`. The tool enforces this prefix and will reject branches that do not match.

**Actions:**
1. Validates branch name starts with `feature/`
2. Copies generated Terraform files into the workspace working directory
3. Creates a new feature branch
4. Stages and commits all changes
5. Pushes the branch to the remote
6. Auto-creates a merge request from the feature branch to `target_branch`

**Merge request:** Creates a GitLab merge request via API. Requires `GITLAB_TOKEN` env var to authenticate.

**exit_code 0** = pushed and merge request created successfully, **exit_code 1** = failed.

---

### Step 6: Store Execution in Memory (Automatic)
After a successful generation (Step 4), the execution context is automatically stored in MemoryDB if `MEMORYDB_HOST` is configured. This includes workspace metadata, VCS URL, standards, generated code, and the change request embedding. Future similar requests will find this entry via vector search and skip Steps 1-3.

This step requires no manual action — it runs automatically inside `init_generate_code`.

---

## Error Handling
| Scenario | Behavior |
|---|---|
| Workspace has resource drift | Step 1 fails — workspace must be clean (0 changes) |
| Last run still in progress | Step 1 fails — run plan-terraform-workspace first |
| Invalid plan result JSON | Step 1 fails with parse error |
| Workspace has no VCS config | Step 2 fails — workspace must have VCS configured |
| Git clone fails | Step 2 exits with auth/network error details |
| S3 bucket not accessible | Step 3 fails with AWS error details |
| Standards files missing | Step 3 fails listing expected files |
| Bedrock credentials missing | Step 4 fails with AWS credentials error |
| Bedrock invocation fails | Step 4 exits with Bedrock API error details |
| Model response unparseable | Step 4 fails — cannot extract code blocks from response |
| Generated code missing required files | Step 4 warns with list of missing files |
| Branch already exists | Step 5 exits with conflict error |
| Git push fails | Step 5 exits with clear error message |
| Network/auth errors | All tools exit with clear error messages |
| MemoryDB unreachable | Memory skipped — full flow runs (graceful degradation) |
| Embedding model fails | Memory skipped — full flow runs (graceful degradation) |
| Memory store fails after generation | Code generated successfully but not memorized (warning logged) |

## API Reference
- [Terraform Cloud Workspaces API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/workspaces)
- [Terraform Cloud Runs API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/run)
- [AWS S3 API](https://docs.aws.amazon.com/AmazonS3/latest/API/Welcome.html)
- [Amazon Bedrock InvokeModel API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_InvokeModel.html)
- Get workspace endpoint: `GET /api/v2/workspaces/:workspace_id`
- List workspace runs: `GET /api/v2/workspaces/:workspace_id/runs`
