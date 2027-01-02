# V1.2 — GitHub Intelligence

## Architecture

The dashboard calls the AVERGEO API. The API server calls GitHub REST using a server-side `GITHUB_TOKEN`; the credential is never sent to the browser or returned by the integration endpoints.

## Configuration

Set these values in the API server environment or its private `.env` file:

```dotenv
GITHUB_TOKEN=github_pat_replace_with_your_own
GITHUB_API_URL=https://api.github.com
```

Use a fine-grained personal access token scoped only to the repositories AVERGEO Command OS should inspect. Grant read-only repository metadata, pull request, and Actions/workflow permissions. Do not grant contents write, administration, or workflow write. Restart the API server after changing environment variables.

The token must never be committed, placed in Vite variables, or entered into the dashboard.

## API endpoints

All routes require the existing local API key:

- `GET /api/v1/integrations/github/status`
- `GET /api/v1/integrations/github/repositories`
- `GET /api/v1/integrations/github/repositories/{owner}/{repo}/branches`
- `GET /api/v1/integrations/github/repositories/{owner}/{repo}/pulls`
- `GET /api/v1/integrations/github/repositories/{owner}/{repo}/runs`

Responses are reduced to an explicit safe field projection. Request size, per-page counts and timeouts are bounded. GitHub 401, 403/rate-limit, 404 and network errors are mapped to controlled API responses.

## Dashboard

The GitHub Intelligence view displays connection state, repositories, branches, pull requests and recent Actions workflow runs. Projects can store an optional GitHub repository URL to link the local project record to its upstream repository.

## Boundaries

- Read-only integration; no push, merge, issue creation, workflow dispatch, secret access or repository administration.
- No webhook receiver or background polling is included.
- The current dashboard API-key limitation remains local/private only.
- Token rotation and secure server-side secret provisioning are operational responsibilities of the API host.
