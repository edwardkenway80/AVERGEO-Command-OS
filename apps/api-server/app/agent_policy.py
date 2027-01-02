from typing import Literal

from pydantic import BaseModel, Field


Decision = Literal["automatic", "approval_required", "denied"]


class ActionPolicy(BaseModel):
    action: str
    decision: Decision
    description: str
    reason: str


class PolicyEvaluation(BaseModel):
    action: str = Field(min_length=3, max_length=120)
    resource: str | None = Field(default=None, max_length=300)


POLICIES: dict[str, ActionPolicy] = {
    "project.list": ActionPolicy(action="project.list", decision="automatic", description="List registered projects.", reason="Read-only internal data."),
    "task.list": ActionPolicy(action="task.list", decision="automatic", description="List registered tasks.", reason="Read-only internal data."),
    "audit.list": ActionPolicy(action="audit.list", decision="automatic", description="Read audit events.", reason="Read-only internal data."),
    "system.health": ActionPolicy(action="system.health", decision="automatic", description="Check API health.", reason="Read-only system check."),
    "knowledge.search": ActionPolicy(action="knowledge.search", decision="automatic", description="Search explicitly AI-approved owner knowledge.", reason="Read-only retrieval of active records with per-entry AI-context consent."),
    "agent.health": ActionPolicy(action="agent.health", decision="automatic", description="Inspect local agent health.", reason="Fixed local metadata capability; no host commands are run."),
    "workspace.list": ActionPolicy(action="workspace.list", decision="automatic", description="List metadata beneath a configured workspace root.", reason="Metadata-only listing beneath an explicit local allowlist."),
    "file.read": ActionPolicy(action="file.read", decision="approval_required", description="Read a file through an enrolled local agent.", reason="File content access requires a separately reviewed execution-time approval grant."),
    "file.write": ActionPolicy(action="file.write", decision="approval_required", description="Modify a file through an enrolled local agent.", reason="File changes require explicit approval and an enrolled device."),
    "external.write": ActionPolicy(action="external.write", decision="approval_required", description="Create or modify data in an external service.", reason="External side effects require explicit approval."),
    "deployment.run": ActionPolicy(action="deployment.run", decision="approval_required", description="Start a deployment workflow.", reason="Deployments require approval of the exact target and parameters."),
    "secret.modify": ActionPolicy(action="secret.modify", decision="denied", description="Change or reveal credentials and secrets.", reason="Secret operations are not available to agents."),
    "permission.escalate": ActionPolicy(action="permission.escalate", decision="denied", description="Change access privileges.", reason="Agents cannot grant or expand their own permissions."),
    "shell.execute": ActionPolicy(action="shell.execute", decision="denied", description="Execute arbitrary shell commands.", reason="Unrestricted shell execution is prohibited."),
    "resource.delete": ActionPolicy(action="resource.delete", decision="denied", description="Permanently delete a resource.", reason="Destructive actions are denied by default."),
}


def list_policies() -> list[ActionPolicy]:
    return list(POLICIES.values())


def evaluate_action(action: str) -> ActionPolicy:
    policy = POLICIES.get(action)
    if policy is not None:
        return policy
    return ActionPolicy(action=action, decision="denied", description="Unregistered action.", reason="Unknown actions are denied by default; register and review a policy before use.")
