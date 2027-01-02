# V1.3 — AI Orchestrator

## Provider setup

The API server uses an OpenAI-compatible chat completions endpoint. Credentials and model configuration stay server-side; the dashboard sends only conversation messages and the selected agent profile.

### Local-first example with Ollama

Install and start Ollama separately, then pull a model suitable for the available machine resources. Configure the API server environment:

```dotenv
AI_PROVIDER=openai-compatible
AI_BASE_URL=http://127.0.0.1:11434/v1
AI_MODEL=<your-installed-model-name>
AI_API_KEY=
AI_TIMEOUT_SECONDS=60
```

The default model is intentionally blank, so the orchestrator remains disabled until a model is explicitly configured. Local loopback HTTP is permitted for a local model server. Remote providers must use HTTPS.

For a remote OpenAI-compatible provider, set its HTTPS base URL, model name and API key in the private API server environment. Never put `AI_API_KEY` in Vite variables, source control, or the browser.

## Agent profiles

- `command_assistant`: general command-center assistance.
- `project_analyst`: analysis of registered project and task data.
- `developer_assistant`: engineering planning and project context.

## Governed tools

The model may request only the registered read-only tools:

- `project.list`
- `task.list`
- `audit.list`
- `system.health`

Every tool call is evaluated through the existing action-policy registry. Only `automatic` decisions execute. Unknown and denied actions are not executed. The tool-call loop is bounded to four model turns and four tool calls per turn. Results are reduced to safe fields and limited record counts.

## API

- `GET /api/v1/ai/status`
- `GET /api/v1/ai/agents`
- `POST /api/v1/ai/chat`

All routes require the existing API key.

## Boundaries

- No model is bundled, installed or started by AVERGEO.
- Conversation history is held by the dashboard client and sent with each request; this milestone does not persist chat history in the database.
- No file access, shell, code execution, GitHub writes, deployment, external writes or approval-required actions are exposed to the model.
- AI output is advisory and may be incorrect; retrieved tool data is distinguished from generated analysis.
- Existing browser API-key limitations remain local/private only.
