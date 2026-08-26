"use client";
import { useEffect, useState, type FormEvent } from "react";
import { answerClarification, cancelTask, createTask, getActivities, getAgents, getClarifications, getCurrentUser, getExecutionPlan, getSystemStatus, getTask, listTasks, reviewExecutionPlan, signIn, signOut, signUp, uploadTaskDocument, type Activity, type Agent, type AuthUser, type ClarificationQuestion, type ExecutionPlan, type PlanStep, type QueuedTask, type Status, type SystemStatus } from "./lib/api";
import { Logo } from "./components/brand";
import { ThemeControls } from "./components/theme-provider";
type View =
  | "landing"
  | "signin"
  | "signup"
  | "dashboard"
  | "new"
  | "workflow"
  | "result"
  | "agents"
  | "nodes"
  | "history"
  | "task";
const persistentViews = ["dashboard", "new", "agents", "nodes", "history", "task"] as const;
type PersistentView = (typeof persistentViews)[number];
function viewFromHash(hash: string): PersistentView {
  const candidate = hash.startsWith("#app/") ? hash.slice(5) : "";
  if (candidate.startsWith("task/")) return "task";
  return persistentViews.includes(candidate as PersistentView)
    ? (candidate as PersistentView)
    : "dashboard";
}
const demo =
  "Analyze the impact of AI on software development and create a structured report.";
const steps = [
  "Orchestrator received task",
  "Task decomposition completed",
  "Research, Analysis and Planning agents started",
  "Research Agent completed",
  "Analysis and Planning completed",
  "Evaluation passed with a 94% score",
  "Final response generated",
];
const progress = [8, 18, 36, 52, 72, 88, 100];
function OrchestAILoader({
  label = "Loading your workspace…",
  overlay = false,
  compact = false,
}: {
  label?: string;
  overlay?: boolean;
  compact?: boolean;
}) {
  return (
    <div
      className={`orchestLoader ${overlay ? "overlay" : ""} ${compact ? "compact" : ""}`}
      role="status"
      aria-live="polite"
    >
      <div className="rotatingLogo"><Logo /></div>
      <b>OrchestAI</b>
      <small>{label}</small>
    </div>
  );
}
function Badge({ s }: { s: Status }) {
  return (
    <span className={`badge ${s}`}>
      <i />
      {s}
    </span>
  );
}
function AgentCard({
  a,
  s = "available",
  p = 0,
  small = false,
}: {
  a: Agent;
  s?: Status;
  p?: number;
  small?: boolean;
}) {
  return (
    <article className={`agent ${small ? "small" : ""}`}>
      <div className="agentTop">
        <span className="agentIcon">{a.icon}</span>
        <Badge s={s} />
      </div>
      <h3>{a.name}</h3>
      <p>{a.description}</p>
      {small ? (
        <div className="bar">
          <i style={{ width: `${p}%` }} />
        </div>
      ) : (
        <>
          <div className="tags">
            {a.skills.map((x) => (
              <span key={x}>{x}</span>
            ))}
          </div>
          <footer>
            <span>{a.tasks} tasks</span>
            <b>{a.success}% success</b>
          </footer>
        </>
      )}
    </article>
  );
}
function Node({
  tone = "",
  cap,
  title,
  note,
}: {
  tone?: string;
  cap: string;
  title: string;
  note: string;
}) {
  return (
    <article className={`node ${tone}`}>
      <small>{cap}</small>
      <b>{title}</b>
      <span>{note}</span>
    </article>
  );
}
function Landing({
  signIn,
  signUp,
  agents,
}: {
  signIn: () => void;
  signUp: () => void;
  agents: Agent[];
}) {
  return (
    <main className="landing">
      <nav className="landingNav">
        <button className="landingBrand">
          <Logo />
          <b>OrchestAI</b>
        </button>
        <div className="landingLinks">
          <a href="#how">How it works</a>
          <a href="#agents">Agents</a>
          <ThemeControls compact />
          <button className="textButton" onClick={signIn}>
            Sign in
          </button>
          <button className="primary" onClick={signUp}>
            Get started
          </button>
        </div>
      </nav>
      <section className="hero">
        <div className="heroCopy">
          <span className="heroTag">
            <i /> Built for work that refuses to fit in one prompt
          </span>
          <h1>
            Hand over the messy brief.
            <br />
            <em>We&apos;ll organize the work.</em>
          </h1>
          <p>
            Some tasks need a researcher. Others need a planner, an analyst, and
            someone willing to check the final answer. OrchestAI brings that team
            together and lets you see the work as it happens.
          </p>
          <div className="heroActions">
            <button className="primary" onClick={signUp}>
              Try a workflow <span>→</span>
            </button>
            <button className="demoButton" onClick={signIn}>
              <i>▶</i> View the dashboard
            </button>
          </div>
          <div className="trust">
            <span>See who is doing what</span>
            <span>Review every hand-off</span>
            <span>Keep the final say</span>
          </div>
        </div>
        <div className="heroVisual" aria-label="OrchestAI workflow preview">
          <div className="visualTop">
            <span>
              <i /> Workflow running
            </span>
            <small>OA-102842</small>
          </div>
          <div className="visualRequest">
            <small>USER REQUEST</small>
            <b>Research, analyze and create a structured report</b>
          </div>
          <div className="visualLine">↓</div>
          <div className="visualOrchestrator">
            <Logo />
            <span>
              <small>ORCHESTRATOR</small>
              <b>3 tasks assigned in parallel</b>
            </span>
            <i>✓</i>
          </div>
          <div className="visualLine">↓</div>
          <div className="visualAgents">
            <span>
              <i>R</i>
              <b>Research</b>
              <small>Complete</small>
            </span>
            <span>
              <i>A</i>
              <b>Analysis</b>
              <small>Running · 72%</small>
            </span>
            <span>
              <i>P</i>
              <b>Planning</b>
              <small>Running · 54%</small>
            </span>
          </div>
          <div className="visualProgress">
            <span>
              <b>Overall execution</b>
              <small>72%</small>
            </span>
            <div>
              <i />
            </div>
          </div>
        </div>
      </section>
      <section className="landingStats">
        <div>
          <b>01</b>
          <span>Start with a real, imperfect brief</span>
        </div>
        <div>
          <b>02</b>
          <span>Watch specialists divide the work</span>
        </div>
        <div>
          <b>03</b>
          <span>See the checks, not just the answer</span>
        </div>
        <div>
          <b>04</b>
          <span>Take one clear result forward</span>
        </div>
      </section>
      <section className="how" id="how">
        <span className="sectionTag">A SIMPLE WORKING RHYTHM</span>
        <h2>Less magic. More visible teamwork.</h2>
        <div>
          <article>
            <i>01</i>
            <h3>Describe your goal</h3>
            <p>Write it the way you would explain it to a teammate. Rough edges are fine.</p>
          </article>
          <article>
            <i>02</i>
            <h3>Agents collaborate</h3>
            <p>The orchestrator makes a plan, then gives each specialist a focused job.</p>
          </article>
          <article>
            <i>03</i>
            <h3>Receive one result</h3>
            <p>
              You get a checked, structured response—with the path to it still visible.
            </p>
          </article>
        </div>
      </section>
      <section className="landingAgents" id="agents">
        <div className="landingSectionHead"><div><span className="sectionTag">THE AGENT TEAM</span><h2>Specialists for every stage of the work</h2></div><p>Each agent has a focused responsibility. The orchestrator chooses the right combination and coordinates their outputs into one result.</p></div>
        <div className="landingAgentGrid">{agents.map(agent => <article key={agent.id}><span className="publicAgentIcon">{agent.icon}</span><div><h3>{agent.name}</h3><p>{agent.description}</p><div>{agent.skills.map(skill => <span key={skill}>{skill}</span>)}</div></div></article>)}</div>
        <div className="landingAgentCta"><div><b>Ready to put the team to work?</b><span>Create a workspace and orchestrate your first task.</span></div><button className="primary" onClick={signUp}>Get started →</button></div>
      </section>
      <footer className="landingFooter"><div><Logo/><span><b>OrchestAI</b><small>Multi-agent orchestration, made observable.</small></span></div></footer>
    </main>
  );
}
function Auth({
  create,
  back,
  switchMode,
  enter,
}: {
  create: boolean;
  back: () => void;
  switchMode: () => void;
  enter: (user: AuthUser) => void;
}) {
  const [showPassword, setShowPassword] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");
  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthError("");
    const form = new FormData(event.currentTarget);
    const fullName = String(form.get("fullName") ?? "").trim();
    const email = String(form.get("email") ?? "").trim();
    const password = String(form.get("password") ?? "");
    const confirmation = String(form.get("confirmation") ?? "");
    if (create && password !== confirmation) {
      setAuthError("Passwords do not match.");
      return;
    }
    setAuthBusy(true);
    try {
      const user = create
        ? await signUp(fullName, email, password)
        : await signIn(email, password);
      enter(user);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Authentication failed.");
    } finally {
      setAuthBusy(false);
    }
  }
  return (
    <main className="authPage">
      {authBusy && <OrchestAILoader overlay label={create ? "Creating your account…" : "Signing you in…"} />}
      <section className="authAside">
        <button className="authBrand" onClick={back}>
          <Logo />
          <b>OrchestAI</b>
        </button>
        <div>
          <span className="sectionTag">INTELLIGENT ORCHESTRATION</span>
          <h1>Complex work deserves more than one AI.</h1>
          <p>
            Bring research, analysis, planning, reporting, and evaluation agents
            together in one observable workflow.
          </p>
          <div className="authFlow">
            <span>O</span>
            <i />
            <span>R</span>
            <span>A</span>
            <span>P</span>
            <i />
            <span>✓</span>
          </div>
        </div>
        <small>Multi-Agent AI Orchestration Platform</small>
      </section>
      <section className="authPanel">
        <div className="authTools">
          <button className="backButton" onClick={back}>
            ← Back to home
          </button>
          <ThemeControls compact />
        </div>
        <form onSubmit={submitAuth}>
          <span className="mobileAuthBrand">
            <Logo />
            <b>OrchestAI</b>
          </span>
          <h2>{create ? "Create your account" : "Welcome back"}</h2>
          <p>
            {create
              ? "Start building intelligent multi-agent workflows."
              : "Sign in to continue to your orchestration workspace."}
          </p>
          {create && (
            <label>
              Full name
              <input required name="fullName" minLength={2} maxLength={100} autoComplete="name" placeholder="Enter your full name" />
            </label>
          )}
          <label>
            Email address
            <input required name="email" type="email" autoComplete="email" placeholder="you@example.com" />
          </label>
          <label>
            Password
            <input
              required
              name="password"
              type={showPassword ? "text" : "password"}
              minLength={8}
              maxLength={72}
              autoComplete={create ? "new-password" : "current-password"}
              placeholder="At least 8 characters"
            />
          </label>
          {create && (
            <label>
              Confirm password
              <input
                required
                name="confirmation"
                type={showPassword ? "text" : "password"}
                minLength={8}
                maxLength={72}
                autoComplete="new-password"
                placeholder="Repeat your password"
              />
            </label>
          )}
          <button
            className="showPassword"
            type="button"
            onClick={() => setShowPassword((x) => !x)}
          >
            {showPassword ? "Hide password" : "Show password"}
          </button>
          {authError && <div className="authError" role="alert">{authError}</div>}
          <button
            className="primary authSubmit"
            type="submit"
            disabled={authBusy}
          >
            {authBusy
              ? "Please wait…"
              : create
                ? "Create account →"
                : "Sign in →"}
          </button>
          <p className="authSwitch">
            {create ? "Already have an account?" : "New to OrchestAI?"}{" "}
            <button type="button" onClick={switchMode}>
              {create ? "Sign in" : "Create an account"}
            </button>
          </p>
        </form>
      </section>
    </main>
  );
}
export default function Home() {
  const [view, setView] = useState<View>("landing"),
    [prompt, setPrompt] = useState(demo),
    [priority, setPriority] = useState("Medium"),
    [step, setStep] = useState(0),
    [logs, setLogs] = useState<string[]>([]),
    [run, setRun] = useState(false),
    [id, setId] = useState(""),
    [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null),
    [backendReachable, setBackendReachable] = useState<boolean | null>(null),
    [user, setUser] = useState<AuthUser | null>(null),
    [sessionReady, setSessionReady] = useState(false),
    [sidebarCollapsed, setSidebarCollapsed] = useState(false),
    [selectedAgent, setSelectedAgent] = useState<Agent | null>(null),
    [agents, setAgents] = useState<Agent[]>([]),
    [activities, setActivities] = useState<Activity[]>([]),
    [catalogReady, setCatalogReady] = useState(false),
    [catalogError, setCatalogError] = useState(""),
    [selectedTaskId, setSelectedTaskId] = useState("");
  useEffect(() => {
    Promise.all([getAgents(), getActivities()])
      .then(([agentDefinitions, activityDefinitions]) => {
        setAgents(agentDefinitions);
        setActivities(activityDefinitions);
      })
      .catch((error) => setCatalogError(error instanceof Error ? error.message : "Could not load agents and activities."))
      .finally(() => setCatalogReady(true));
  }, []);
  useEffect(() => {
    let active = true;
    getCurrentUser()
      .then((authenticatedUser) => {
        if (!active || !authenticatedUser) return;
        setUser(authenticatedUser);
        setView(viewFromHash(window.location.hash));
        if (window.location.hash.startsWith("#app/task/")) setSelectedTaskId(window.location.hash.slice(10));
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setSessionReady(true);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!sessionReady || !user || !persistentViews.includes(view as PersistentView)) return;
    if (view === "task" && !selectedTaskId) return;
    const nextHash = view === "task" ? `#app/task/${selectedTaskId}` : `#app/${view}`;
    if (window.location.hash !== nextHash) {
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${window.location.search}${nextHash}`,
      );
    }
  }, [sessionReady, user, view, selectedTaskId]);
  useEffect(() => {
    const controller = new AbortController();
    async function refreshSystemStatus() {
      try {
        const status = await getSystemStatus(controller.signal);
        setSystemStatus(status);
        setBackendReachable(true);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setBackendReachable(false);
      }
    }
    refreshSystemStatus();
    const timer = setInterval(refreshSystemStatus, 15000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    if (!run) return;
    if (step === 6) {
      const t = setTimeout(() => {
        setRun(false);
        setView("result");
      }, 800);
      return () => clearTimeout(t);
    }
    const t = setTimeout(() => {
      setStep((x) => x + 1);
      setLogs((x) => [...x, steps[step + 1]]);
    }, 1100);
    return () => clearTimeout(t);
  }, [run, step]);
  async function enqueueTask(activityId: string, agentSelection: "automatic" | "manual", selectedAgents: string[], files: File[]) {
    if (!prompt.trim()) return;
    const t = await createTask(prompt, activityId, priority, agentSelection, selectedAgents);
    try {
      for (const file of files) await uploadTaskDocument(t.id, file);
    } catch (error) {
      await cancelTask(t.id).catch(() => undefined);
      throw error;
    }
    setId(t.id);
    setView("history");
  }
  if (!sessionReady || !catalogReady)
    return (
      <main className="sessionGate" aria-label="Restoring your OrchestAI session">
        <OrchestAILoader label="Restoring your workspace…" />
      </main>
    );
  if (catalogError)
    return (
      <main className="sessionGate" role="alert">
        <div className="emptyState"><b>Could not load Agents & Activities</b><p>{catalogError} Start the backend and refresh this page.</p></div>
      </main>
    );
  if (view === "landing")
    return (
      <Landing
        signIn={() => setView("signin")}
        signUp={() => setView("signup")}
        agents={agents}
      />
    );
  if (view === "signin" || view === "signup")
    return (
      <Auth
        create={view === "signup"}
        back={() => setView("landing")}
        switchMode={() => setView(view === "signup" ? "signin" : "signup")}
        enter={(authenticatedUser) => {
          setUser(authenticatedUser);
          setView("dashboard");
        }}
      />
    );
  const headings = {
    dashboard: [
      "Good morning 👋",
      "Orchestrate complex tasks with intelligent AI agents.",
    ],
    new: ["Create new task", "Describe what you want OrchestAI to accomplish."],
    workflow: [
      "Orchestration in progress",
      "Agents are working in parallel to complete your request.",
    ],
    result: [
      "Task completed ✓",
      "Your agents assembled a validated final response.",
    ],
    agents: ["Agents & Activities", "Choose an outcome and explore the specialist team OrchestAI coordinates."],
    nodes: ["Ollama system", "Connection details for the computer configured to run your models."],
    history: [
      "Task history",
      "Review completed and interrupted orchestration runs.",
    ],
    task: ["Task checkpoint", "Review task details, answer questions, and approve its execution plan."],
  };
  return (
    <main className={`shell ${sidebarCollapsed ? "sidebarCollapsed" : ""}`}>
      <aside className="sidebar">
        <div className="sidebarTop">
          <button className="brand" onClick={() => setView("dashboard")}>
            <Logo />
            <b>OrchestAI</b>
          </button>
          <button
            className="sidebarToggle"
            onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!sidebarCollapsed}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <span />
            <span />
            <span />
          </button>
        </div>
        <nav>
          {[
            ["dashboard", "⌂", "Dashboard"],
            ["new", "＋", "New Task"],
            ["history", "▤", "Task History"],
            ["agents", "◇", "Agents & Activities"],
            ["nodes", "▱", "Ollama System"],
          ].map((x) => (
            <button
              key={x[0]}
              className={view === x[0] ? "active" : ""}
              onClick={() => setView(x[0] as View)}
            >
              <span>{x[1]}</span>
              {x[2]}
            </button>
          ))}
        </nav>
        <div className={`system ${backendReachable === false ? "systemOffline" : systemStatus?.ollama.status === "connected" ? "systemReady" : "systemWaiting"}`}>
          ●{" "}
          <span>
            <b>{backendReachable === null ? "Checking backend" : backendReachable === false ? "Backend offline" : systemStatus?.ollama.status === "connected" ? "Ollama connected" : "Backend online"}</b>
            <small>{backendReachable === false ? "Start FastAPI on port 8000" : systemStatus?.ollama.message ?? "Checking Ollama connection"}</small>
          </span>
        </div>
        <div className="profile">
          <i>{user ? user.full_name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase() : "OA"}</i>
          <span>
            <b>{user?.full_name ?? "OrchestAI user"}</b>
            <small>{user?.email ?? "Project workspace"}</small>
            <em>Workspace member</em>
          </span>
          <strong aria-label="Signed in" title="Signed in" />
        </div>
        <button className="sidebarSignout" onClick={async () => {
          await signOut().catch(() => undefined);
          setUser(null);
          setView("landing");
          window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
        }} title="Sign out" aria-label="Sign out">
          <span>↪</span><b>Sign out</b>
        </button>
      </aside>
      <section className="content">
        <header>
          <div>
            <small>ORCHESTAI CONTROL CENTER</small>
            <h1>{headings[view][0]}</h1>
            <p>{headings[view][1]}</p>
          </div>
          <div className="dashboardTools">
            <ThemeControls />
            {(view === "dashboard" || view === "agents") && (
              <button className="primary" onClick={() => setView("new")}>
                + New task
              </button>
            )}
          </div>
        </header>
        {view === "dashboard" && (
          <Dashboard
            agents={agents}
            go={() => setView("new")}
            live={() => {
              setStep(2);
              setLogs(steps.slice(0, 3));
              setView("workflow");
              setRun(true);
            }}
          />
        )}
        {view === "new" && (
          <NewTask
            activities={activities}
            agents={agents}
            prompt={prompt}
            setPrompt={setPrompt}
            priority={priority}
            setPriority={setPriority}
            start={enqueueTask}
          />
        )}{" "}
        {view === "workflow" && (
          <Workflow
            agents={agents}
            prompt={prompt}
            step={step}
            logs={logs}
            running={run}
            pause={() => setRun((x) => !x)}
            cancel={() => {
              setRun(false);
              setView("new");
            }}
            retry={() => {
              setStep(0);
              setLogs([steps[0]]);
              setRun(true);
            }}
          />
        )}{" "}
        {view === "result" && (
          <Result
            prompt={prompt}
            id={id}
            again={() => setView("new")}
            details={() => {
              setStep(6);
              setView("workflow");
            }}
          />
        )}
        {view === "agents" && (
          <ActivitiesPage
            activities={activities}
            agents={agents}
            inspectAgent={setSelectedAgent}
            startActivity={(activity) => {
              setPrompt(activity.prompt);
              setView("new");
            }}
          />
        )}
        {view === "nodes" && (
          <OllamaSystem systemStatus={systemStatus} backendReachable={backendReachable} />
        )}
        {view === "history" && <TaskHistory activities={activities} openTask={(taskId) => { setSelectedTaskId(taskId); setView("task"); }} />}
        {view === "task" && selectedTaskId && <TaskCheckpoint taskId={selectedTaskId} activities={activities} back={() => setView("history")} />}
        {selectedAgent && (
          <AgentModal
            agent={selectedAgent}
            close={() => setSelectedAgent(null)}
          />
        )}
      </section>
    </main>
  );
}
function Dashboard({ go, live, agents }: { go: () => void; live: () => void; agents: Agent[] }) {
  return (
    <>
      <div className="metrics">
        {[
          ["Total tasks", "128", "+12% this month"],
          ["Completed", "112", "87.5% completion"],
          ["Available agents", String(agents.length), "All systems ready"],
          ["Success rate", "94.2%", "+2.4% this week"],
        ].map((x) => (
          <article key={x[0]}>
            <span>{x[0]}</span>
            <b>{x[1]}</b>
            <small>{x[2]}</small>
          </article>
        ))}
      </div>
      <section className="panel">
        <div className="panelHead">
          <b>
            <i /> LIVE WORKFLOW
          </b>
          <button onClick={live}>View details →</button>
        </div>
        <h2>AI impact on software development</h2>
        <p>
          Research the latest evidence, analyze its impact, and prepare a
          structured report.
        </p>
        <div className="flow">
          <Node
            tone="purple"
            cap="ORCHESTRATOR"
            title="Task decomposed"
            note="4 agents assigned"
          />
          <em>→</em>
          <div className="stack">
            <Node
              tone="green"
              cap="RESEARCH"
              title="Sources collected"
              note="Completed"
            />
            <Node
              tone="purple"
              cap="REPORT"
              title="Generating report"
              note="72% complete"
            />
          </div>
          <em>→</em>
          <Node
            tone="green"
            cap="FINAL RESPONSE"
            title="Preparing result"
            note="Estimated 18 seconds"
          />
        </div>
        <div className="bar">
          <i style={{ width: "72%" }} />
        </div>
        <div className="barLabel">
          <span>Overall progress</span>
          <b>72%</b>
        </div>
      </section>
      <div className="cta">
        <div>
          <small>START A WORKFLOW</small>
          <h2>Turn one complex request into coordinated action.</h2>
        </div>
        <button onClick={go}>Describe a task →</button>
      </div>
    </>
  );
}
function OllamaSystem({ systemStatus, backendReachable }: { systemStatus: SystemStatus | null; backendReachable: boolean | null }) {
  const ollama = systemStatus?.ollama;
  const connected = backendReachable === true && ollama?.status === "connected";
  const checking = backendReachable === null;
  return (
    <div className="ollamaPage">
      <section className={`ollamaConnection ${connected ? "connected" : "offline"}`}>
        <div className="ollamaConnectionHead"><span className="deviceGlyph">▰</span><div><small>CONFIGURED OLLAMA COMPUTER</small><h2>Current model system</h2></div><span className={`nodeStatus ${connected ? "available" : "offline"}`}><i />{checking ? "checking" : connected ? "connected" : "offline"}</span></div>
        <p>{checking ? "Checking the FastAPI and Ollama connection…" : backendReachable === false ? "The FastAPI backend is not running. Start it to check the Ollama computer." : ollama?.message ?? "Ollama has not been configured yet."}</p>
        <div className="ollamaFacts">
          <span><small>OLLAMA ADDRESS</small><b>{ollama?.base_url ?? "Not available"}</b></span>
          <span><small>VERSION</small><b>{ollama?.version ?? "—"}</b></span>
          <span><small>RESPONSE LATENCY</small><b>{ollama?.latency_ms != null ? `${ollama.latency_ms} ms` : "—"}</b></span>
        </div>
      </section>
      <section className="ollamaModels">
        <div><span className="sectionTag">INSTALLED MODELS</span><h2>Models reported by this computer</h2><p>This list is read directly from the configured Ollama connection.</p></div>
        {ollama?.models.length ? <div className="liveModelList">{ollama.models.map((model) => <article key={model.name}><span>{model.loaded ? "●" : "○"}</span><div><b>{model.name}</b><small>{model.loaded ? "Loaded and ready" : "Installed"}</small></div></article>)}</div> : <div className="ollamaEmpty"><b>No models reported</b><span>{connected ? "Install a model on the Ollama computer to see it here." : "Models will appear after the Ollama computer is connected."}</span></div>}
      </section>
      <div className="ollamaNotice"><b>Stage 1 setup</b><span>OrchestAI uses this single configured Ollama computer. Adding or pairing additional nodes is reserved for the future Stage 2 advancement.</span></div>
    </div>
  );
}
function NewTask({
  activities,
  agents,
  prompt,
  setPrompt,
  priority,
  setPriority,
  start,
}: {
  activities: Activity[];
  agents: Agent[];
  prompt: string;
  setPrompt: (x: string) => void;
  priority: string;
  setPriority: (x: string) => void;
  start: (activityId: string, mode: "automatic" | "manual", agents: string[], files: File[]) => Promise<void>;
}) {
  const [mode, setMode] = useState<"automatic" | "manual">("automatic");
  const [activityId, setActivityId] = useState(
    activities.find((activity) => activity.prompt === prompt)?.id ?? activities[0]?.id ?? "",
  );
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const currentActivity = activities.find((activity) => activity.id === activityId) ?? activities[0]!;
  const availableAgents = currentActivity.default_agents
    .map((agentId) => agents.find((agent) => agent.id === agentId))
    .filter((agent): agent is Agent => Boolean(agent));
  async function submit() {
    if (prompt.trim().length < 20)
      return setError("Please describe the task in at least 20 characters.");
    if (mode === "manual" && chosen.length === 0)
      return setError("Select at least one specialized agent.");
    if (files.length > 5)
      return setError("Attach no more than five documents to one task.");
    if (files.some((file) => file.size > 10 * 1024 * 1024))
      return setError("Each document must be 10 MB or smaller.");
    setError("");
    setSubmitting(true);
    try {
      await start(activityId, mode, chosen, files);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not add the task to the queue.");
    } finally {
      setSubmitting(false);
    }
  }
  return (
    <section className="form">
      {submitting && <OrchestAILoader overlay label="Adding your task to the queue…" />}
      <span className="formLabel">CHOOSE AN ACTIVITY</span>
      <div className="taskActivities">
        {activities.map((activity) => (
          <button
            type="button"
            key={activity.id}
            className={activityId === activity.id ? "selected" : ""}
            onClick={() => {
              setActivityId(activity.id);
              setPrompt(activity.prompt);
              setChosen([]);
              setFiles([]);
              setError("");
            }}
          >
            <span>{activity.marker}</span>
            <b>{activity.name}</b>
            <small>{activity.description}</small>
          </button>
        ))}
      </div>
      {(activityId === "research-report" || activityId === "planning-strategy") && (
        <label className="documentUpload" htmlFor="task-documents">
          <span>↥</span>
          <div>
            <b>{files.length ? `${files.length} document${files.length === 1 ? "" : "s"} selected` : "Add supporting documents"}</b>
            <small>PDF, DOCX, TXT, or CSV · maximum 10 MB each</small>
          </div>
          <em>CHOOSE FILES</em>
          <input id="task-documents" type="file" accept=".pdf,.docx,.txt,.csv" multiple onChange={(event) => setFiles(Array.from(event.target.files ?? []))} />
        </label>
      )}
      <label htmlFor="task-request">YOUR REQUEST</label>
      <textarea
        id="task-request"
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        placeholder="Describe a complex task..."
      />
      {error && (
        <p className="formError" role="alert">
          {error}
        </p>
      )}
      <div className="options">
        <div>
          <span className="formLabel">PRIORITY</span>
          <div className="segments">
            {["Low", "Medium", "High"].map((x) => (
              <button
                type="button"
                key={x}
                className={priority === x ? "selected" : ""}
                onClick={() => setPriority(x)}
              >
                {x}
              </button>
            ))}
          </div>
        </div>
        <div className="mode">
          <span className="formLabel">AGENT SELECTION</span>
          <div className="modeButtons">
            <button
              type="button"
              className={mode === "automatic" ? "selected" : ""}
              onClick={() => setMode("automatic")}
            >
              Automatic
            </button>
            <button
              type="button"
              className={mode === "manual" ? "selected" : ""}
              onClick={() => setMode("manual")}
            >
              Manual
            </button>
          </div>
        </div>
        <button type="button" className="primary" disabled={!prompt.trim() || submitting} onClick={submit}>
          {submitting ? "Adding to queue…" : "Add to queue →"}
        </button>
      </div>
      {mode === "manual" && (
        <div className="agentSelector">
          <span className="formLabel">SELECT SPECIALISTS</span>
          <p>{currentActivity.name} uses these specialists. Select the ones needed for this task. <b>{chosen.length} selected</b></p>
          <div>
            {availableAgents.map((agent) => (
              <button
                type="button"
                key={agent.id}
                className={chosen.includes(agent.id) ? "selected" : ""}
                aria-pressed={chosen.includes(agent.id)}
                onClick={() =>
                  setChosen((items) =>
                    items.includes(agent.id)
                      ? items.filter((x) => x !== agent.id)
                      : [...items, agent.id],
                  )
                }
              >
                <span>{agent.icon}</span>
                {agent.name.replace(" Agent", "")}
              </button>
            ))}
          </div>
        </div>
      )}
      <aside>
        <b>What happens next?</b> OrchestAI decomposes your request, selects
        agents, runs tasks in parallel, evaluates their work, and assembles one
        response.
      </aside>
    </section>
  );
}

function ActivitiesPage({
  activities,
  agents,
  inspectAgent,
  startActivity,
}: {
  activities: Activity[];
  agents: Agent[];
  inspectAgent: (agent: Agent) => void;
  startActivity: (activity: Activity) => void;
}) {
  return (
    <div className="activityCatalog">
      <div className="activityIntro">
        <p>Start with the work you want completed. OrchestAI assembles the specialist team behind the scenes.</p>
        <span>Every activity is coordinated by the Orchestrator</span>
      </div>
      <div className="activityList">
        {activities.map((activity, index) => {
          const specialists = activity.default_agents
            .map((agentId) => agents.find((agent) => agent.id === agentId))
            .filter((agent): agent is Agent => Boolean(agent));
          return (
            <details className="activityCard" key={activity.id} open={index === 0}>
              <summary>
                <span className="activityNumber">{activity.marker}</span>
                <span><b>{activity.name}</b><small>{activity.description}</small></span>
                <i aria-hidden="true">＋</i>
              </summary>
              <div className="activityBody">
                <small className="activityLabel">AGENT WORKFLOW</small>
                <div className="activityAgents">
                  {specialists.map((agent, agentIndex) => (
                    <div className="activityAgentStep" key={agent.id}>
                      <button onClick={() => inspectAgent(agent)}>
                        <span>{agent.icon}</span>
                        <b>{agent.name.replace(" Agent", "")}</b>
                        <small>{agent.description}</small>
                      </button>
                      {agentIndex < specialists.length - 1 && <i>→</i>}
                    </div>
                  ))}
                </div>
                <footer>
                  <span><Logo /> Orchestrator plans and coordinates this workflow automatically.</span>
                  <button className="primary" onClick={() => startActivity(activity)}>Start activity →</button>
                </footer>
              </div>
            </details>
          );
        })}
      </div>
      <p className="advancedNote">Need more control? Choose Manual under Agent Selection when creating the task.</p>
    </div>
  );
}

function Workflow({
  agents,
  prompt,
  step,
  logs,
  running,
  pause,
  cancel,
  retry,
}: {
  agents: Agent[];
  prompt: string;
  step: number;
  logs: string[];
  running: boolean;
  pause: () => void;
  cancel: () => void;
  retry: () => void;
}) {
  const states = (i: number): Status =>
    step < 2
      ? "waiting"
      : step >= 4 || (i === 0 && step >= 3)
        ? "completed"
        : "running";
  return (
    <>
      <div className="workflowActions">
        <button onClick={pause}>
          {running ? "Pause execution" : "Resume execution"}
        </button>
        <button onClick={retry}>Retry workflow</button>
        <button className="danger" onClick={cancel}>
          Cancel
        </button>
      </div>
      <div className="workflow">
        <section>
          <div className="request">
            <small>ORIGINAL REQUEST</small>
            <p>{prompt}</p>
          </div>
          <div className="graph">
            <Node
              tone="purple"
              cap="ORCHESTRATOR"
              title={
                step < 1 ? "Analyzing request" : "Task decomposition complete"
              }
              note="Specialized tasks assigned"
            />
            <strong>↓</strong>
            <div className="parallel">
              {agents.slice(1, 4).map((a, i) => (
                <AgentCard
                  key={a.id}
                  a={a}
                  s={states(i)}
                  p={states(i) === "completed" ? 100 : progress[step]}
                  small
                />
              ))}
            </div>
            <strong>↓</strong>
            <AgentCard
              a={agents[4]}
              s={step < 4 ? "waiting" : step < 6 ? "reviewing" : "completed"}
              p={step < 4 ? 0 : progress[step]}
              small
            />
            <strong>↓</strong>
            <Node
              tone="green"
              cap="RESULT AGGREGATOR"
              title={
                step === 6
                  ? "Final response ready"
                  : "Waiting for validated output"
              }
              note="All agent outputs combined"
            />
            <div className="overall">
              <span>
                Overall execution <b>{progress[step]}%</b>
              </span>
              <div className="bar">
                <i style={{ width: `${progress[step]}%` }} />
              </div>
            </div>
          </div>
        </section>
        <aside className="activity">
          <div>
            <b>
              <i /> Live activity
            </b>
            <small>REAL TIME</small>
          </div>
          {logs.map((x, i) => (
            <article key={x}>
              <time>{`09:42:${String(i * 2 + 1).padStart(2, "0")}`}</time>
              <i />
              <p>{x}</p>
            </article>
          ))}
          <footer>
            {running ? "◌ Agents are coordinating" : "Ⅱ Execution paused"}
          </footer>
        </aside>
      </div>
    </>
  );
}
function Result({
  prompt,
  id,
  again,
  details,
}: {
  prompt: string;
  id: string;
  again: () => void;
  details: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const responseText =
    "AI is reshaping software development through augmentation. AI-assisted development moves routine implementation toward supervised automation while developers retain responsibility for architecture, validation, security, and product decisions.";
  function copyResult() {
    navigator.clipboard?.writeText(responseText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1400);
  }
  function downloadResult() {
    const blob = new Blob(
      [`OrchestAI Result\n\nRequest: ${prompt}\n\n${responseText}`],
      { type: "text/plain" },
    );
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${id || "orchestai-result"}.txt`;
    link.click();
    URL.revokeObjectURL(url);
  }
  return (
    <div className="result">
      <div className="summary">
        {[
          ["Execution time", "8.1 seconds"],
          ["Agents used", "5 specialists"],
          ["Tasks completed", "6 of 6"],
          ["Evaluation score", "94%"],
        ].map((x) => (
          <article key={x[0]}>
            <span>{x[0]}</span>
            <b>{x[1]}</b>
          </article>
        ))}
      </div>
      <section className="answer">
        <header>
          <b>
            FINAL RESPONSE <small>{id || "TASK-DEMO"}</small>
          </b>
          <div>
            <button onClick={copyResult}>{copied ? "Copied ✓" : "Copy"}</button>
            <button onClick={downloadResult}>Download</button>
            <button
              onClick={() => {
                setRegenerating(true);
                setTimeout(() => setRegenerating(false), 900);
              }}
            >
              {regenerating ? "Regenerating…" : "Regenerate"}
            </button>
            <button onClick={again}>Run again</button>
          </div>
        </header>
        <div>
          <h2>AI is reshaping software development through augmentation</h2>
          <p>
            AI-assisted development is shifting routine work—such as boilerplate
            generation, test creation, documentation, and initial debugging—from
            manual execution toward supervised automation. The strongest gains
            appear when developers retain responsibility for architecture,
            validation, security, and product decisions.
          </p>
          <h3>Key findings</h3>
          <ul>
            <li>
              <b>Higher delivery speed:</b> strongest for well-scoped,
              repetitive implementation tasks.
            </li>
            <li>
              <b>Changing developer roles:</b> engineers spend more time
              reviewing and guiding generated work.
            </li>
            <li>
              <b>Quality needs governance:</b> human review, testing, and secure
              coding checks remain essential.
            </li>
          </ul>
          <h3>Recommendation</h3>
          <p>
            Adopt AI as a collaborative layer. Begin with low-risk tasks,
            measure outcomes, and expand only where quality controls
            consistently pass.
          </p>
        </div>
      </section>
      <div className="original">
        <div>
          <small>ORIGINAL REQUEST</small>
          <p>{prompt}</p>
        </div>
        <button onClick={details}>View execution details →</button>
      </div>
    </div>
  );
}

function TaskHistory({ activities, openTask }: { activities: Activity[]; openTask: (taskId: string) => void }) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All");
  const [tasks, setTasks] = useState<QueuedTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  async function refresh() {
    setLoading(true);
    try {
      setTasks(await listTasks());
      setLoadError("");
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Could not load the task queue.");
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    let active = true;
    listTasks()
      .then((queuedTasks) => {
        if (!active) return;
        setTasks(queuedTasks);
        setLoadError("");
      })
      .catch((error: unknown) => {
        if (!active) return;
        setLoadError(error instanceof Error ? error.message : "Could not load the task queue.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  const rows = tasks.filter(
    (task) => task.title.toLowerCase().includes(query.toLowerCase()) &&
      (status === "All" || task.status === status.toLowerCase()),
  );
  return (
    <section className="historyPanel">
      <div className="historyFilters">
        <input
          aria-label="Search task history"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search tasks…"
        />
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option>All</option>
          <option>Queued</option>
          <option value="waiting_for_input">Waiting for input</option>
          <option value="waiting_for_approval">Waiting for approval</option>
          <option>Running</option>
          <option>Completed</option>
          <option>Cancelled</option>
          <option>Failed</option>
        </select>
      </div>
      {loadError ? <div className="emptyState"><b>Queue unavailable</b><p>{loadError}</p><button className="primary" onClick={refresh}>Try again</button></div> : loading ? <OrchestAILoader compact label="Loading your tasks…" /> : rows.length ? (
        <div className="historyTable">
          <div className="historyRow head">
            <span>Task</span>
            <span>Activity</span>
            <span>Priority</span>
            <span>Status</span>
            <span>Queue</span>
            <span>Selection</span>
            <span>Submitted</span>
          </div>
          {rows.map((task) => (
            <div
              className="historyRow"
              key={task.id}
              role="button"
              tabIndex={0}
              onClick={() => openTask(task.id)}
              onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") openTask(task.id); }}
            >
              <span data-label="Task"><b>{task.title}</b></span>
              <span data-label="Activity">{activities.find((activity) => activity.id === task.activity_id)?.name ?? "Legacy task"}</span>
              <span data-label="Priority" className={`taskPriority ${task.priority}`}>{task.priority}</span>
              <span data-label="Status"><b className={`historyStatus ${task.status}`}>{task.status}</b></span>
              <span data-label="Queue">{task.queue_position ? `#${task.queue_position}` : "—"}</span>
              <span data-label="Selection">{task.agent_selection}</span>
              <span data-label="Submitted">{new Date(task.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}{task.status === "queued" && <button className="cancelQueued" onClick={async (event) => { event.stopPropagation(); await cancelTask(task.id); await refresh(); }}>Cancel</button>}</span>
            </div>
          ))}
        </div>
      ) : (
        <div className="emptyState">
          <b>No tasks found</b>
          <p>Add a new task or try a different search and status filter.</p>
        </div>
      )}
    </section>
  );
}

function TaskCheckpoint({ taskId, activities, back }: { taskId: string; activities: Activity[]; back: () => void }) {
  const [task, setTask] = useState<QueuedTask | null>(null);
  const [questions, setQuestions] = useState<ClarificationQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [plan, setPlan] = useState<ExecutionPlan | null>(null);
  const [steps, setSteps] = useState<PlanStep[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [taskData, questionData, planData] = await Promise.all([
        getTask(taskId), getClarifications(taskId), getExecutionPlan(taskId),
      ]);
      setTask(taskData);
      setQuestions(questionData);
      setAnswers(Object.fromEntries(questionData.map((question) => [question.id, question.answer ?? ""])));
      setPlan(planData);
      setSteps(planData?.steps ?? []);
      setError("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load this task.");
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    let active = true;
    Promise.all([getTask(taskId), getClarifications(taskId), getExecutionPlan(taskId)])
      .then(([taskData, questionData, planData]) => {
        if (!active) return;
        setTask(taskData);
        setQuestions(questionData);
        setAnswers(Object.fromEntries(questionData.map((question) => [question.id, question.answer ?? ""])));
        setPlan(planData);
        setSteps(planData?.steps ?? []);
        setError("");
      })
      .catch((failure: unknown) => {
        if (active) setError(failure instanceof Error ? failure.message : "Could not load this task.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [taskId]);

  async function submitAnswers() {
    const pending = questions.filter((question) => !question.answer);
    if (pending.some((question) => !answers[question.id]?.trim())) return setError("Answer every pending question before continuing.");
    setBusy(true);
    try {
      for (const question of pending) await answerClarification(taskId, question.id, answers[question.id].trim());
      await load();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not save the answers.");
    } finally { setBusy(false); }
  }

  async function review(approved: boolean) {
    setBusy(true);
    try {
      const updated = await reviewExecutionPlan(taskId, approved, steps);
      setPlan(updated);
      setTask(await getTask(taskId));
      setError("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not review the plan.");
    } finally { setBusy(false); }
  }

  if (loading) return <OrchestAILoader compact label="Loading task checkpoint…" />;
  if (!task) return <div className="emptyState"><b>Task unavailable</b><p>{error}</p><button className="primary" onClick={back}>Back to history</button></div>;
  const activity = activities.find((item) => item.id === task.activity_id)?.name ?? "Legacy task";
  const pendingQuestions = questions.filter((question) => !question.answer);
  return (
    <div className="checkpointPage">
      <button className="checkpointBack" onClick={back}>← Task history</button>
      {error && <p className="formError" role="alert">{error}</p>}
      <section className="checkpointSummary">
        <div><small>{activity}</small><h2>{task.title}</h2><p>{task.prompt}</p></div>
        <span className={`historyStatus ${task.status}`}>{task.status.replaceAll("_", " ")}</span>
      </section>
      <section className="checkpointCard">
        <header><span>01</span><div><h3>Clarification</h3><p>Answer only the questions needed before execution can continue.</p></div></header>
        {questions.length ? <div className="questionList">{questions.map((question, index) => (
          <label key={question.id}><b>{index + 1}. {question.question}</b><textarea value={answers[question.id] ?? ""} disabled={Boolean(question.answer) || busy} onChange={(event) => setAnswers((current) => ({ ...current, [question.id]: event.target.value }))} /><small>{question.answer ? "Answered" : "Required before continuing"}</small></label>
        ))}</div> : <div className="checkpointEmpty">No clarification questions have been requested. The future Clarification Agent will add them here when information is missing.</div>}
        {pendingQuestions.length > 0 && <footer><button className="primary" disabled={busy} onClick={submitAnswers}>{busy ? "Saving…" : "Save answers and continue"}</button></footer>}
      </section>
      <section className="checkpointCard">
        <header><span>02</span><div><h3>Execution plan</h3><p>Review and edit the proposed steps before agents begin.</p></div></header>
        {plan ? <><div className="planSteps">{steps.map((planStep, index) => (
          <article key={`${planStep.agent_id}-${index}`}><i>{index + 1}</i><div><label>STEP TITLE<input value={planStep.title} disabled={busy || plan.status === "approved"} onChange={(event) => setSteps((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, title: event.target.value } : item))} /></label><label>DESCRIPTION<textarea value={planStep.description} disabled={busy || plan.status === "approved"} onChange={(event) => setSteps((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, description: event.target.value } : item))} /></label><small>{planStep.agent_id.replaceAll("-", " ")}</small></div></article>
        ))}</div>{plan.status === "approved" ? <div className="planApproved">✓ Plan approved. The task is ready to return to the queue.</div> : <footer className="planActions"><button disabled={busy} onClick={() => review(false)}>Request changes</button><button className="primary" disabled={busy || pendingQuestions.length > 0} onClick={() => review(true)}>Approve and continue</button></footer>}</> : <div className="checkpointEmpty">No execution plan is available yet. The future Orchestrator will create it here after clarification is complete.</div>}
      </section>
    </div>
  );
}
function AgentModal({ agent, close }: { agent: Agent; close: () => void }) {
  return (
    <div className="modalBackdrop">
      <section
        className="agentModal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="agent-title"
      >
        <button
          className="modalClose"
          onClick={close}
          aria-label="Close agent details"
        >
          ×
        </button>
        <div className="modalAgentTitle">
          <span className="agentIcon">{agent.icon}</span>
          <div>
            <h2 id="agent-title">{agent.name}</h2>
            <Badge s={agent.status} />
          </div>
        </div>
        <p>{agent.description}</p>
        <div className="modalStats">
          <article>
            <span>Tasks completed</span>
            <b>{agent.tasks}</b>
          </article>
          <article>
            <span>Success rate</span>
            <b>{agent.success}%</b>
          </article>
          <article>
            <span>Average time</span>
            <b>8.4s</b>
          </article>
        </div>
        <h3>Capabilities</h3>
        <div className="tags">
          {agent.skills.map((skill) => (
            <span key={skill}>{skill}</span>
          ))}
        </div>
        <h3>Recent executions</h3>
        <ul className="recentRuns">
          <li>
            <span>Structured research report</span>
            <b>Completed</b>
          </li>
          <li>
            <span>Workflow quality review</span>
            <b>Completed</b>
          </li>
          <li>
            <span>Product analysis</span>
            <b>Completed</b>
          </li>
        </ul>
      </section>
    </div>
  );
}
