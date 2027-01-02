# Command Center UI — V1.0

## Product decisions
- Visual identity: Command Center.
- Navigation: hybrid shell with grouped persistent sidebar and workspace-oriented content.
- Themes: light and dark, user-selectable and persisted in browser preferences.
- Responsive desktop and mobile navigation.

## Delivered
- Reworked application shell, brand treatment, grouped navigation and workspace switcher.
- Command Center overview with API-backed project, task and audit metrics.
- Existing project and task CRUD flows retained.
- Search within project and task views.
- Light/dark theme switch and responsive mobile navigation.
- Navigation entry points for AI Workspace, AI Agents, Automations, Integrations, Approvals, Knowledge and Settings.
- Planned modules are explicitly labeled; no simulated operational data is presented as live.

## Backend boundaries
Only existing projects, tasks and audit endpoints are wired. Agent lifecycle, approvals, integrations, automations and knowledge remain unavailable until their backend milestones are implemented. Local Agent status is informational, not a live health check.

## Security
The existing API client and its browser API-key limitation remain unchanged. This remains a local-only development boundary until the owner session flow is connected. Theme preference is stored in local browser storage. The interface does not claim to execute agent actions.
