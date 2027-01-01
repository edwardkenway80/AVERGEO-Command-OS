const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const API_KEY = import.meta.env.VITE_API_KEY || "change-this-local-api-key";
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_URL}/api/v1${path}`, { ...init, headers: { "Content-Type":"application/json", "X-API-Key":API_KEY, ...(init.headers || {}) } });
  if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.detail || `Request failed (${response.status})`); }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export type Project = {id:string;name:string;slug:string;description:string|null;category:string;status:string;repository_url:string|null;local_path:string|null;created_at:string;updated_at:string};
export type Task = {id:string;project_id:string;title:string;description:string|null;status:string;priority:string;created_at:string};
export type Audit = {id:string;action:string;resource_type:string;resource_id:string|null;outcome:string;created_at:string};
export const api = {
  projects:()=>request<Project[]>("/projects"),
  createProject:(data:{name:string;slug:string;description?:string;category:string})=>request<Project>("/projects",{method:"POST",body:JSON.stringify(data)}),
  archiveProject:(id:string)=>request<void>(`/projects/${id}`,{method:"DELETE"}),
  tasks:()=>request<Task[]>("/tasks"),
  createTask:(data:{project_id:string;title:string;priority:string})=>request<Task>("/tasks",{method:"POST",body:JSON.stringify(data)}),
  updateTask:(id:string,status:string)=>request<Task>(`/tasks/${id}`,{method:"PATCH",body:JSON.stringify({status})}),
  audit:()=>request<Audit[]>("/audit"),
};
