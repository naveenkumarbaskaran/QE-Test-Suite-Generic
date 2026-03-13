# System Landscape Reference — QE Test Suite

> Replace all placeholder values in this file with your actual system details.
> This file uses generic environment names as a working example.

---

## Environment Overview

| Environment | Purpose | API Base URL |
|-------------|---------|-------------|
| `dev` | Development — daily CI runs, exploratory testing | `https://api.dev.example.com` |
| `staging` | Pre-release integration testing | `https://api.staging.example.com` |
| `uat` | User acceptance testing | `https://api.uat.example.com` |

---

## Bruno Environment Configuration

Each environment has a corresponding `.bru` file in:
`workspace/bruno-collections/<collection-name>/environments/`

### Variables per environment

| Variable | Description | Example |
|----------|-------------|---------|
| `BASE_URL` | API base URL | `https://api.dev.example.com` |
| `API_USER` | API username | `api_test_user` |
| `API_VERSION` | API version prefix | `v1` |

> **Passwords / secrets:** Never store in environment files. Pass via `--env-var API_PASS=<value>` at runtime.

---

## Environment Selection Guide

| Test type | Recommended environment |
|-----------|------------------------|
| Daily regression / smoke test | `dev` |
| Sprint integration testing | `staging` |
| Pre-release sign-off | `uat` |
| Production verification | `prod` (read-only where possible) |

---

## Setting Your Default Environment

Set `preferred_environment` in `.claude/user-profile.local.json`:
```json
{
  "preferred_environment": "dev"
}
```

Skills that ask "which environment?" will pre-fill from this value.

---

## Adding a New Environment

1. Create `<env-name>.bru` in `workspace/bruno-collections/<collection>/environments/`
2. Add the BASE_URL and API_USER variables (no passwords)
3. Add the environment to this table above
4. Run `/run-bruno` and select the new environment to verify

---

## Notes

- All environment URLs and credentials are team-specific — this file is a template only
- For CI/CD, inject `API_PASS` via repository secrets, not hardcoded values
- If your system requires SAML/SSO auth, set up cookie-based auth separately via your MCP auth tool
