export type Status="waiting"|"running"|"completed"|"reviewing"|"available";
export interface Agent{id:string;name:string;icon:string;description:string;skills:string[];execution_type:"sequential_agent"|"pipeline_hook"|"quality_gate";status:Status;tasks:number;success:number}
export interface Activity{id:string;name:string;marker:string;description:string;default_agents:string[];prompt:string}
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function requestTimeout(milliseconds = 6000): AbortSignal {
  return AbortSignal.timeout(milliseconds);
}

export async function getAgents():Promise<Agent[]> {
  const response=await fetch(`${API_BASE_URL}/api/agents`,{headers:{Accept:"application/json"},signal:requestTimeout()});
  if(!response.ok) throw new Error(await apiError(response));
  const definitions=await response.json() as Omit<Agent,"status"|"tasks"|"success">[];
  return definitions.map(agent=>({...agent,status:"available",tasks:0,success:100}));
}

export async function getActivities():Promise<Activity[]> {
  const response=await fetch(`${API_BASE_URL}/api/activities`,{headers:{Accept:"application/json"},signal:requestTimeout()});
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
    signal: requestTimeout(),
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
  activity_id: "research-report" | "software-development" | "planning-strategy" | "data-analysis" | "code-migration" | "custom-workflow" | null;
  priority: "low" | "medium" | "high";
  agent_selection: "automatic" | "manual";
  selected_agents: string[] | null;
  status: "queued" | "planning" | "waiting_for_input" | "waiting_for_approval" | "running" | "revising" | "completed" | "cancelled" | "failed" | "stopped";
  queue_position: number | null;
  created_at: string;
  updated_at: string;
}

export async function createTask(prompt: string, activityId: string, priority: string, agentSelection: "automatic" | "manual", selectedAgents: string[], workflowId?: string): Promise<QueuedTask> {
  const response = await fetch(`${API_BASE_URL}/api/tasks`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ prompt, activity_id: activityId, priority: priority.toLowerCase(), agent_selection: agentSelection, selected_agents: agentSelection === "manual" ? selectedAgents : null, workflow_id: workflowId ?? null }),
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

export interface ClarificationQuestion{id:string;task_id:string;question:string;answer:string|null;kind:string;run_id:string|null;step_position:number|null;node_id:string|null;decision:string|null;created_at:string;answered_at:string|null}
export async function getClarifications(taskId:string):Promise<ClarificationQuestion[]>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/clarifications`,{credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<ClarificationQuestion[]>;
}
export async function answerClarification(taskId:string,questionId:string,answer:string,decision?:"approve"|"reject"):Promise<ClarificationQuestion>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/clarifications/${questionId}/answer`,{method:"POST",credentials:"include",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify({answer,decision})});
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
export async function updateExecutionPlan(taskId:string,steps:PlanStep[]):Promise<ExecutionPlan>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/plan`,{method:"PUT",credentials:"include",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify({steps})});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<ExecutionPlan>;
}

export interface AgentStepRun{id:string;agent_id:string;position:number;status:string;attempt:number;output:{content?:string;model?:string}|null;error:string|null;started_at:string|null;completed_at:string|null}
export interface TaskRun{id:string;task_id:string;status:string;current_step:number;started_at:string|null;completed_at:string|null;error:string|null;created_at:string;steps:AgentStepRun[]}
export interface ResultSource{id:string;title:string;url:string|null;provider:string}
export interface ResultClaim{id:string;text:string;status:"unverified"|"verified"|"contradicted"|"unsupported";confidence:number;verification_reason?:string|null;source_refs:string[]}
export interface ResultDatasetPoint{label:string;value:number;source_id:string}
export interface ResultDatasetSeries{name:string;points:ResultDatasetPoint[]}
export interface ResultDataset{title:string;chart_type:"line"|"bar";x_label:string;y_label:string;unit:string;series:ResultDatasetSeries[]}
export interface ResultTimelineEvent{date:string;label:string;source_id:string}
export interface ResultTimeline{request_id:string;title:string;events:ResultTimelineEvent[]}
export interface GeneratedArtifact{id:string;path:string;artifact_type:"source"|"test";source_run_id?:string;language:string;sha256:string;parse_status:string;execution_status:string;test_summary?:{counts?:{passed:number;failed:number;error:number;skipped:number}}}
export interface TaskResult{id:string;task_id:string;content:string;structured_output:{model?:string;steps?:Array<{agent_id:string;content:string;model:string}>;sources?:ResultSource[];claims?:ResultClaim[];datasets?:ResultDataset[];timelines?:ResultTimeline[];generated_artifacts?:GeneratedArtifact[];sandbox_artifacts?:Array<{filename:string;content_type:string;base64:string}>;sandbox_execution?:{stdout?:string;stderr?:string;exit_code?:number;timed_out?:boolean;error?:string|null};visual_requirement?:{visual_requested:boolean;visual_type:string|null;visual_requests?:Array<{request_id:string;title:string;visual_type:string}>};visual_notes?:Array<{request_id:string;title:string;status:"rendered"|"omitted";reason:string}>}|null;created_at:string;updated_at:string}
export async function prepareTask(taskId:string):Promise<QueuedTask>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/prepare`,{method:"POST",credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask>;
}
export async function executeTask(taskId:string):Promise<TaskRun>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/execute`,{method:"POST",credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<TaskRun>;
}
export async function retryFailedTask(taskId:string):Promise<TaskRun>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/retry`,{method:"POST",credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<TaskRun>;
}
export async function getTaskRun(taskId:string):Promise<TaskRun|null>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/run`,{credentials:"include",headers:{Accept:"application/json"}});
  if(response.status===404)return null;
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<TaskRun>;
}
export async function getTaskResult(taskId:string):Promise<TaskResult|null>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/result`,{credentials:"include",headers:{Accept:"application/json"}});
  if(response.status===404)return null;
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<TaskResult>;
}
export function subscribeTaskEvents(taskId:string,onEvent:()=>void,onError:()=>void):()=>void{
  const source=new EventSource(`${API_BASE_URL}/api/tasks/${taskId}/events/stream`,{withCredentials:true});
  source.addEventListener("workflow",onEvent);
  source.addEventListener("terminal",onEvent);
  source.onerror=onError;
  return ()=>source.close();
}
export async function cancelRunningTask(taskId:string):Promise<QueuedTask>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/run/cancel`,{method:"POST",credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask>;
}
export async function downloadTaskResult(taskId:string,format:"pdf"|"docx"):Promise<void>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/result.${format}`,{credentials:"include",headers:{Accept:format==="pdf"?"application/pdf":"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}});
  if(!response.ok) throw new Error(await apiError(response));
  const disposition=response.headers.get("Content-Disposition") ?? "";
  const filename=disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? `orchestai-result.${format}`;
  const url=URL.createObjectURL(await response.blob());
  const anchor=document.createElement("a");
  anchor.href=url;
  anchor.download=filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
export async function downloadGeneratedArtifact(taskId:string,artifactId:string,path:string):Promise<void>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/artifacts/${artifactId}/download`,{credentials:"include"});
  if(!response.ok) throw new Error(await apiError(response));
  const url=URL.createObjectURL(await response.blob());
  const anchor=document.createElement("a");anchor.href=url;anchor.download=path.split(/[\\/]/).pop()??"artifact.txt";document.body.appendChild(anchor);anchor.click();anchor.remove();URL.revokeObjectURL(url);
}

export async function downloadGeneratedArtifactsZip(taskId:string):Promise<void>{
  const response=await fetch(`${API_BASE_URL}/api/tasks/${taskId}/artifacts.zip`,{credentials:"include",headers:{Accept:"application/zip"}});
  if(!response.ok) throw new Error(await apiError(response));
  const disposition=response.headers.get("Content-Disposition")??"";
  const filename=disposition.match(/filename="?([^";]+)"?/i)?.[1]??"orchestai-code.zip";
  const url=URL.createObjectURL(await response.blob());
  const anchor=document.createElement("a");anchor.href=url;anchor.download=filename;document.body.appendChild(anchor);anchor.click();anchor.remove();URL.revokeObjectURL(url);
}

export async function cancelTask(taskId: string): Promise<QueuedTask> {
  const response = await fetch(`${API_BASE_URL}/api/tasks/${taskId}/cancel`, { method: "POST", credentials: "include", headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(await apiError(response));
  return response.json() as Promise<QueuedTask>;
}

export interface WorkflowNode { id:string;type:"start"|"agent"|"approval"|"end";agent_id:string|null;label:string;config:Record<string,unknown> }
export interface WorkflowEdge { source:string;target:string }
export interface WorkflowDefinition { id:string;user_id:string;name:string;description:string;nodes:WorkflowNode[];edges:WorkflowEdge[];status:"draft"|"published";version:number;created_at:string;updated_at:string }
export type WorkflowPayload = Pick<WorkflowDefinition,"name"|"description"|"nodes"|"edges"|"status">;
export async function listWorkflows():Promise<WorkflowDefinition[]>{
  const response=await fetch(`${API_BASE_URL}/api/workflows`,{credentials:"include",headers:{Accept:"application/json"}});
  if(!response.ok)throw new Error(await apiError(response));
  return response.json() as Promise<WorkflowDefinition[]>;
}
export async function createWorkflow(payload:WorkflowPayload):Promise<WorkflowDefinition>{
  const response=await fetch(`${API_BASE_URL}/api/workflows`,{method:"POST",credentials:"include",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify(payload)});
  if(!response.ok)throw new Error(await apiError(response));
  return response.json() as Promise<WorkflowDefinition>;
}
export async function updateWorkflow(workflowId:string,payload:WorkflowPayload):Promise<WorkflowDefinition>{
  const response=await fetch(`${API_BASE_URL}/api/workflows/${workflowId}`,{method:"PUT",credentials:"include",headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify(payload)});
  if(!response.ok)throw new Error(await apiError(response));
  return response.json() as Promise<WorkflowDefinition>;
}
export async function deleteWorkflow(workflowId:string):Promise<void>{
  const response=await fetch(`${API_BASE_URL}/api/workflows/${workflowId}`,{method:"DELETE",credentials:"include"});
  if(!response.ok)throw new Error(await apiError(response));
}
