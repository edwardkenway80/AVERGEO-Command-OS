# Windows 11 Development Setup

The project is designed to run without Docker in the initial development phase.

## Prerequisites

- Git for Windows (Git Bash)
- Python 3.12
- Node.js LTS and npm
- PostgreSQL
- VS Code (optional)

Verify:

```bash
python --version
node --version
npm --version
git --version
psql --version
```

## Create the workspace

```bash
cd /d
mkdir -p AVERGEO-Command-OS
cd AVERGEO-Command-OS
git clone https://github.com/edwardkenway80/AVERGEO-Command-OS.git .
```

If the repository already contains files, clone into a new empty folder instead of running clone inside it.

## Backend environment

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
```

Backend dependencies will be installed from `apps/api-server/pyproject.toml` once the V0.1 implementation is added.

## Frontend

```bash
cd apps/dashboard
npm install
npm run dev
```

## Database

Create a PostgreSQL database named `avergeo_command_os`. Configure the connection string in a local `.env` file. Never commit real credentials.

## Development rules

- Work on feature branches.
- Keep commits small and descriptive.
- Add or update tests with each feature.
- Run migrations against a disposable development database first.
- Do not add real provider tokens, personal documents, or production database dumps to Git.
