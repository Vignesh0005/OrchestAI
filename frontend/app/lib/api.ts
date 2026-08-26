export type Status="waiting"|"running"|"completed"|"reviewing"|"available";
export interface Agent{id:string;name:string;icon:string;description:string;skills:string[];execution_type:"sequential_agent"|"pipeline_hook"|"quality_gate";status:Status;tasks:number;success:number}
export interface Activity{id:string;name:string;marker:string;description:string;default_agents:string[];prompt:string}
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function getAgents():Promise<Agent[]> {
  const response=await fetch(`${API_BASE_URL}/api/agents`,{headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  const definitions=await response.json() as Omit<Agent,"status"|"tasks"|"success">[];
  return definitions.map(agent=>({...agent,status:"available",tasks:0,success:100}));
}

export async function getActivities():Promise<Activity[]> {
  const response=await fetch(`${API_BASE_URL}/api/activities`,{headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<Activity[]>;
}

export type OllamaConnectionStatus = "connected" | "degraded" | "unreachable";
export interface SystemStatus {
  api: { status: "ok"; service: string; version: string; environment: string };
  ollama: {
    status: OllamaConnectionStatus;
    base_url: string;
    version: string | null;
    latency_ms: number | null;
    recommended_model: string;
    recommended_model_installed: boolean;
    message: string;
    models: Array<{ name: string; loaded: boolean }>;
  };
}

export async function getSystemStatus(signal?: AbortSignal): Promise<SystemStatus> {
  const response = await fetch(`${API_BASE_URL}/api/system/status`, {
    signal,
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error(`Backend returned ${response.status}`);
  return response.json() as Promise<SystemStatus>;
}

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  created_at: string;
}

type AuthResponse = { user: AuthUser };

async function authRequest(path: string, body: object): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/auth/${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(await apiError(response));
  return ((await response.json()) as AuthResponse).user;
}

export function signUp(fullName: string, email: string, password: string) {
  return authRequest("signup", { full_name: fullName, email, password });
}

export function signIn(email: string, password: string) {
  return authRequest("signin", { email, password });
}

export async function getCurrentUser(): Promise<AuthUser | null> {
  const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
    credentials: "include",
    headers: { Accept: "application/json" },
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<AuthUser>;
}

export async function signOut(): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/auth/logout`, {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok && response.status !== 204) throw new Error(await apiError(response));
}

async function apiError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string | Array<{ msg?: string }> };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail[0]?.msg ?? "Please check the submitted information.";
  } catch {
    // Use the stable fallback below when the backend did not return JSON.
  }
  return "Could not complete the request. Please try again.";
}

export interface QueuedTask {
  id: string;
  title: string;
  prompt: string;
  activity_id: "research-report" | "software-development" | "planning-strategy" | null;
  priority: "low" | "medium" | "high";
  agent_selection: "automatic" | "manual";
  selected_agents: string[] | null;
  status: "queued" | "planning" | "waiting_for_input" | "waiting_for_approval" | "running" | "revising" | "completed" | "cancelled" | "failed";
  queue_position: number | null;
  created_at: string;
  updated_at: string;
}

export async function createTask(prompt: string, activityId: string, priority: string, agentSelection: "automatic" | "manual", selectedAgents: string[]): Promise<QueuedTask> {
  const response = await fetch(`${API_BASE_URL}/api/tasks`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ prompt, activity_id: activityId, priority: priority.toLowerCase(), agent_selection: agentSelection, selected_agents: agentSelection === "manual" ? selectedAgents : null }),
  });
  if (!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask>;
}

export interface TaskDocument { id:string;task_id:string;filename:string;content_type:string;size_bytes:number;sha256:string;created_at:string }
export async function uploadTaskDocument(taskId:string,file:File):Promise<TaskDocument>{
  const body=new FormData();body.append("file",file);
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/documents`,{method:"POST",credentials:"include",body});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<TaskDocument>;
}

export async function listTasks(): Promise<QueuedTask[]> {
  const response = await fetch(`${API_BASE_URL}/api/tasks`, { credentials: "include", headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask[]>;
}

export async function getTask(taskId:string):Promise<QueuedTask>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}`,{credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask>;
}

export interface ClarificationQuestion{id:string;task_id:string;question:string;answer:string|null;created_at:string;answered_at:string|null}
export async function getClarifications(taskId:string):Promise<ClarificationQuestion[]>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/clarifications`,{credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<ClarificationQuestion[]>;
}
export async function answerClarification(taskId:string,questionId:string,answer:string):Promise<ClarificationQuestion>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/clarifications/${questionId}/answer`,{method:"POST",credentials:"include",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify({answer})});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<ClarificationQuestion>;
}

export interface PlanStep{agent_id:string;title:string;description:string}
export interface ExecutionPlan{id:string;task_id:string;steps:PlanStep[];status:"draft"|"approved"|"rejected";approved_at:string|null;created_at:string;updated_at:string}
export async function getExecutionPlan(taskId:string):Promise<ExecutionPlan|null>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/plan`,{credentials:"include",headers:{Accept:"application/json"}});
  if(response.status===404)return null;
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<ExecutionPlan>;
}
export async function reviewExecutionPlan(taskId:string,approved:boolean,editedSteps:PlanStep[]):Promise<ExecutionPlan>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/plan/approve`,{method:"POST",credentials:"include",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify({approved,edited_steps:editedSteps})});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<ExecutionPlan>;
}

export async function cancelTask(taskId: string): Promise<QueuedTask> {
  const response = await fetch(`${API_BASE_URL}/api/tasks/${taskId}/cancel`, { method: "POST", credentials: "include", headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask>;
}
