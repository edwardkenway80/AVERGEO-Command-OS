const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_URL}/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers || {}) },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export type Owner = {id:string;username:string};
export type AuthStatus = {initialized:boolean;bootstrap_enabled:boolean};
export const authApi = {
  status:()=>request<AuthStatus>("/auth/status"),
  me:()=>request<Owner>("/auth/me"),
  login:(username:string,password:string)=>request<Owner>("/auth/login",{method:"POST",body:JSON.stringify({username,password})}),
  bootstrap:(bootstrap_key:string,username:string,password:string)=>request<Owner>("/auth/bootstrap",{method:"POST",body:JSON.stringify({bootstrap_key,username,password})}),
  logout:()=>request<void>("/auth/logout",{method:"POST"}),
};
export type Device = {id:string;name:string;status:string;enrolled_at:string;last_seen_at:string|null;online:boolean;agent_version:string|null;agent_status:string|null;capabilities:string[]};
export type Approval = {approval_id:string;action:string;resource:string;expires_at:string;consumed:boolean;expired:boolean};
export const securityApi = {
  devices:()=>request<Device[]>("/devices"),
  revokeDevice:(id:string)=>request<{device_id:string;status:string}>(`/devices/${encodeURIComponent(id)}/revoke`,{method:"POST"}),
  issueEnrollmentToken:(device_name:string)=>request<{token:string;device_name:string;expires_at:string}>("/devices/enrollment-tokens",{method:"POST",body:JSON.stringify({device_name})}),
  approvals:()=>request<Approval[]>("/approvals"),
  createApproval:(action:string,resource:string,parameters:Record<string,unknown>,ttl_seconds:number)=>request<{approval_id:string;action:string;resource:string;expires_at:string;single_use:boolean}>("/approvals",{method:"POST",body:JSON.stringify({action,resource,parameters,ttl_seconds})}),
  jobs:()=>request<Array<{job_id:string;action:string;resource:string;status:string;created_at:string;attempts:number;result?:Record<string,unknown>|null;leased_device_id?:string|null}>>("/agent/jobs"),
  operations:()=>request<{counts:Record<string,number>;total:number;max_attempts:number}>("/agent/jobs/operations"),
  retryJob:(job_id:string)=>request<{job_id:string;status:string;attempts:number}>(`/agent/jobs/${encodeURIComponent(job_id)}/retry`,{method:"POST"}),
  authorizeJob:(job_id:string,approval_id:string)=>request<{job_id:string;status:string}>(`/agent/jobs/${encodeURIComponent(job_id)}/authorize`,{method:"POST",body:JSON.stringify({approval_id})}),
};
export type Project = {id:string;name:string;slug:string;description:string|null;category:string;status:string;repository_url:string|null;local_path:string|null;created_at:string;updated_at:string};
export type Task = {id:string;project_id:string;title:string;description:string|null;status:string;priority:string;created_at:string};
export type Audit = {id:string;action:string;resource_type:string;resource_id:string|null;outcome:string;created_at:string};
export const api = {
  projects:()=>request<Project[]>("/projects"),
  createProject:(data:{name:string;slug:string;description?:string;category:string;repository_url?:string})=>request<Project>("/projects",{method:"POST",body:JSON.stringify(data)}),
  archiveProject:(id:string)=>request<void>(`/projects/${id}`,{method:"DELETE"}),
  tasks:()=>request<Task[]>("/tasks"),
  createTask:(data:{project_id:string;title:string;priority:string})=>request<Task>("/tasks",{method:"POST",body:JSON.stringify(data)}),
  updateTask:(id:string,status:string)=>request<Task>(`/tasks/${id}`,{method:"PATCH",body:JSON.stringify({status})}),
  audit:()=>request<Audit[]>("/audit"),
};
export type GitHubStatus = {configured:boolean;authenticated:boolean;login?:string;message?:string};
export type GitHubRepository = {full_name:string;private:boolean;html_url:string;description:string|null;default_branch:string;updated_at:string;open_issues_count:number};
export type GitHubBranch = {name:string;protected:boolean;commit_sha:string};
export type GitHubPull = {number:number;title:string;state:string;draft:boolean;html_url:string;updated_at:string;author:string;head:string;base:string};
export type GitHubRun = {id:number;name:string;status:string;conclusion:string|null;html_url:string;head_branch:string;event:string;created_at:string;updated_at:string};
export const githubApi = {
  status:()=>request<GitHubStatus>("/integrations/github/status"),
  repositories:()=>request<{items:GitHubRepository[]}>("/integrations/github/repositories"),
  branches:(owner:string,repo:string)=>request<{items:GitHubBranch[]}>(`/integrations/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/branches`),
  pulls:(owner:string,repo:string)=>request<{items:GitHubPull[]}>(`/integrations/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/pulls`),
  runs:(owner:string,repo:string)=>request<{items:GitHubRun[];total_count:number}>(`/integrations/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/runs`),
};
export type AIAgent = {id:string;name:string;description:string};
export type AIStatus = {configured:boolean;provider:string;model:string|null;tools:string[]};
export type AIMessage = {role:"user"|"assistant";content:string};
export type AIToolActivity = {tool:string;decision:string};
export type AIChatResponse = {agent_id:string;model:string;reply:string;tool_activity:AIToolActivity[]};
export const aiApi = {
  status:()=>request<AIStatus>("/ai/status"),
  agents:()=>request<AIAgent[]>("/ai/agents"),
  chat:(agent_id:string,messages:AIMessage[],use_tools:boolean)=>request<AIChatResponse>("/ai/chat",{method:"POST",body:JSON.stringify({agent_id,messages,use_tools})}),
};

export type AgentPlanStep = {step_id:string;position:number;title:string;description:string;action:string;resource:string;parameters:Record<string,unknown>;dependencies:number[];estimated_minutes:number;impact:string;risk:string;policy_decision:string;policy_reason:string;status:string;job_id:string|null};
export type AgentPlan = {plan_id:string;goal:string;summary:string;status:string;created_at:string;steps:AgentPlanStep[]};
export const plannerApi = {
  list:()=>request<AgentPlan[]>("/agent/plans"),
  draft:(goal:string)=>request<AgentPlan>("/agent/plans/draft",{method:"POST",body:JSON.stringify({goal})}),
  approve:(id:string)=>request<AgentPlan>(`/agent/plans/${encodeURIComponent(id)}/approve`,{method:"POST"}),
  advance:(id:string)=>request<{plan:AgentPlan;queued_steps:number}>(`/agent/plans/${encodeURIComponent(id)}/advance`,{method:"POST"}),
  cancel:(id:string)=>request<AgentPlan>(`/agent/plans/${encodeURIComponent(id)}/cancel`,{method:"POST"}),
};

export type ExecutionMonitor = {plan_id:string;plan_status:string;total_steps:number;completed_steps:number;failed_steps:number;active_steps:number;progress_percent:number;estimated_total_minutes:number;step_counts:Record<string,number>;health:string;failed:Array<{step_id:string;position:number;title:string;action:string;status:string;job_id:string|null;attempts:number;result:Record<string,unknown>|null}>;active:Array<Record<string,unknown>>};
export type ExecutionAnalysis = {assessment:string;bottlenecks:string[];recommendations:Array<{step_position:number;recommendation:string;next_action:"inspect"|"retry_existing_job"|"revise_plan"|"request_owner_approval";retry_job_id:string|null}>};
export const executionApi = {
  monitor:(id:string)=>request<ExecutionMonitor>("/agent/plans/"+encodeURIComponent(id)+"/monitor"),
  analyze:(id:string)=>request<{plan_id:string;snapshot:ExecutionMonitor;analysis:ExecutionAnalysis;actions_taken:boolean}>("/agent/plans/"+encodeURIComponent(id)+"/analyze",{method:"POST"}),
};

export type WorkflowStage = {role:string;summary:string;findings:string[];recommendation:string};
export type AgentWorkflow = {workflow_id:string;plan_id:string;status:string;rounds:number;max_rounds:number;stages:{coordinator:string;stages:WorkflowStage[];decision:string;actions_taken:boolean;execution_dispatched:boolean};updated_at:string};
export const workflowApi = {
  run:(id:string)=>request<AgentWorkflow>(`/agent/workflows/${encodeURIComponent(id)}/run`,{method:"POST"}),
  get:(id:string)=>request<AgentWorkflow>(`/agent/workflows/${encodeURIComponent(id)}`),
};

export type KnowledgeItem = {id:string;title:string;content:string;kind:string;category:string;source_type:string;source_ref:string|null;tags:string[];project_id:string|null;plan_id:string|null;ai_context:boolean;status:"active"|"archived";created_at:string;updated_at:string};
export const knowledgeApi = {
  list:(q="",status="active")=>request<KnowledgeItem[]>(`/knowledge?q=${encodeURIComponent(q)}&status=${status}&limit=100`),
  create:(data:{title:string;content:string;kind:string;category:string;tags:string[];ai_context:boolean})=>request<KnowledgeItem>("/knowledge",{method:"POST",body:JSON.stringify(data)}),
  update:(id:string,data:Partial<Pick<KnowledgeItem,"title"|"content"|"kind"|"category"|"tags"|"ai_context"|"status">>)=>request<KnowledgeItem>(`/knowledge/${encodeURIComponent(id)}`,{method:"PATCH",body:JSON.stringify(data)}),
};
