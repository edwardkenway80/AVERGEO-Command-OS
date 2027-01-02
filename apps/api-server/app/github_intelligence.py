from __future__ import annotations

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import settings
from app.identity import owner_required

router = APIRouter(prefix="/api/v1/integrations/github", tags=["GitHub Intelligence"], dependencies=[Depends(owner_required)])
REPO_PART = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
MAX_RESPONSE_BYTES = 1_000_000


class GitHubClient:
    def __init__(self, token: str, api_url: str = "https://api.github.com"):
        self.token = token
        self.api_url = api_url.rstrip("/")

    def get(self, path: str) -> Any:
        request = Request(self.api_url + path, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "AVERGEO-Command-OS",
        })
        try:
            with urlopen(request, timeout=12) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise HTTPException(502, "GitHub response exceeded the configured limit")
                return json.loads(raw)
        except HTTPError as exc:
            if exc.code == 401:
                raise HTTPException(503, "GitHub credential was rejected; check the server-side token.") from exc
            if exc.code == 403:
                raise HTTPException(503, "GitHub denied the request or the API rate limit was reached.") from exc
            if exc.code == 404:
                raise HTTPException(404, "GitHub repository or resource was not found or is not accessible.") from exc
            raise HTTPException(502, f"GitHub API request failed with status {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise HTTPException(502, "GitHub API is temporarily unreachable.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(502, "GitHub returned invalid JSON.") from exc


def client() -> GitHubClient:
    token = settings.github_token.strip()
    if not token:
        raise HTTPException(503, "GitHub integration is not configured. Set GITHUB_TOKEN on the API server.")
    return GitHubClient(token, settings.github_api_url)


def validate_repo(owner: str, repo: str) -> tuple[str, str]:
    if owner in {".", ".."} or repo in {".", ".."} or not REPO_PART.fullmatch(owner) or not REPO_PART.fullmatch(repo):
        raise HTTPException(422, "Invalid GitHub owner or repository name.")
    return quote(owner, safe=""), quote(repo, safe="")


@router.get("/status")
def github_status() -> dict[str, Any]:
    token = settings.github_token.strip()
    if not token:
        return {"configured": False, "authenticated": False, "message": "Set GITHUB_TOKEN on the API server."}
    data = client().get("/user")
    if not isinstance(data, dict) or not isinstance(data.get("login"), str):
        raise HTTPException(502, "GitHub returned an invalid user profile.")
    return {"configured": True, "authenticated": True, "login": data["login"]}


@router.get("/repositories")
def repositories(per_page: int = Query(default=50, ge=1, le=100)) -> dict[str, Any]:
    data = client().get(f"/user/repos?sort=updated&per_page={per_page}&affiliation=owner,collaborator,organization_member")
    if not isinstance(data, list):
        raise HTTPException(502, "GitHub repository response is invalid.")
    items = []
    for item in data:
        if not isinstance(item, dict):
            continue
        items.append({
            "full_name": item.get("full_name"), "private": bool(item.get("private")),
            "html_url": item.get("html_url"), "description": item.get("description"),
            "default_branch": item.get("default_branch"), "updated_at": item.get("updated_at"),
            "open_issues_count": item.get("open_issues_count", 0),
        })
    return {"items": items}


@router.get("/repositories/{owner}/{repo}/branches")
def branches(owner: str, repo: str, per_page: int = Query(default=50, ge=1, le=100)) -> dict[str, Any]:
    owner, repo = validate_repo(owner, repo)
    data = client().get(f"/repos/{owner}/{repo}/branches?per_page={per_page}")
    if not isinstance(data, list):
        raise HTTPException(502, "GitHub branch response is invalid.")
    return {"items": [{"name": x.get("name"), "protected": bool(x.get("protected")),
                       "commit_sha": (x.get("commit") or {}).get("sha")} for x in data if isinstance(x, dict)]}


@router.get("/repositories/{owner}/{repo}/pulls")
def pull_requests(owner: str, repo: str, state: str = Query(default="open", pattern="^(open|closed|all)$"),
                  per_page: int = Query(default=30, ge=1, le=100)) -> dict[str, Any]:
    owner, repo = validate_repo(owner, repo)
    data = client().get(f"/repos/{owner}/{repo}/pulls?state={state}&sort=updated&direction=desc&per_page={per_page}")
    if not isinstance(data, list):
        raise HTTPException(502, "GitHub pull request response is invalid.")
    return {"items": [{
        "number": x.get("number"), "title": x.get("title"), "state": x.get("state"),
        "draft": bool(x.get("draft")), "html_url": x.get("html_url"), "updated_at": x.get("updated_at"),
        "author": (x.get("user") or {}).get("login"),
        "head": (x.get("head") or {}).get("ref"), "base": (x.get("base") or {}).get("ref"),
    } for x in data if isinstance(x, dict)]}


@router.get("/repositories/{owner}/{repo}/runs")
def workflow_runs(owner: str, repo: str, per_page: int = Query(default=30, ge=1, le=100)) -> dict[str, Any]:
    owner, repo = validate_repo(owner, repo)
    data = client().get(f"/repos/{owner}/{repo}/actions/runs?per_page={per_page}")
    if not isinstance(data, dict) or not isinstance(data.get("workflow_runs"), list):
        raise HTTPException(502, "GitHub workflow run response is invalid.")
    items = []
    for x in data["workflow_runs"]:
        if not isinstance(x, dict):
            continue
        items.append({
            "id": x.get("id"), "name": x.get("name"), "status": x.get("status"),
            "conclusion": x.get("conclusion"), "html_url": x.get("html_url"),
            "head_branch": x.get("head_branch"), "event": x.get("event"),
            "created_at": x.get("created_at"), "updated_at": x.get("updated_at"),
        })
    return {"total_count": data.get("total_count", len(items)), "items": items}
