"use client";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { answerClarification, cancelRunningTask, cancelTask, createTask, createWorkflow, deleteWorkflow, downloadGeneratedArtifactsZip, downloadTaskResult, getActivities, getAgents, getClarifications, getCurrentUser, getExecutionPlan, getSystemStatus, getTask, getTaskResult, getTaskRun, listTasks, listWorkflows, prepareTask, retryFailedTask, reviewExecutionPlan, signIn, signOut, signUp, subscribeTaskEvents, updateExecutionPlan, updateWorkflow, uploadTaskDocument, type Activity, type Agent, type AuthUser, type ClarificationQuestion, type ExecutionPlan, type PlanStep, type QueuedTask, type ResultDataset, type ResultTimeline, type Status, type SystemStatus, type TaskResult, type TaskRun, type WorkflowDefinition, type WorkflowNode } from "./lib/api";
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
  | "builder"
  | "nodes"
  | "history"
  | "profile"
  | "task";
const persistentViews = ["dashboard", "new", "agents", "builder", "nodes", "history", "task"] as const;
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
function ResultCharts({ datasets }: { datasets: ResultDataset[] }) {
  const colors = ["#5b50dc", "#16946a", "#c26b1d", "#3f78c5", "#a24d8d"];
  return <div className="resultCharts">{datasets.map((dataset) => {
    const labels = Array.from(new Set(dataset.series.flatMap((series) => series.points.map((point) => point.label))));
    const maximum = Math.max(1, ...dataset.series.flatMap((series) => series.points.map((point) => point.value)));
    const chartWidth = 720, chartHeight = 300, left = 58, top = 25, plotWidth = 620, plotHeight = 215;
    const x = (index: number) => left + (labels.length <= 1 ? plotWidth / 2 : index * plotWidth / (labels.length - 1));
    const y = (value: number) => top + plotHeight - value / maximum * plotHeight;
    return <figure key={dataset.title} className="resultChart">
      <figcaption><b>{dataset.title}</b><small>{dataset.y_label}{dataset.unit ? ` (${dataset.unit})` : ""}</small></figcaption>
      <svg viewBox={`0 0 ${chartWidth} ${chartHeight}`} role="img" aria-label={dataset.title}>
        <line x1={left} y1={top} x2={left} y2={top + plotHeight} className="chartAxis" />
        <line x1={left} y1={top + plotHeight} x2={left + plotWidth} y2={top + plotHeight} className="chartAxis" />
        {labels.map((label, index) => <text key={label} x={x(index)} y={top + plotHeight + 25} textAnchor="middle" className="chartLabel">{label.slice(0, 18)}</text>)}
        {dataset.series.map((series, seriesIndex) => {
          const points = labels.map((label, index) => ({ index, value: series.points.find((point) => point.label === label)?.value })).filter((point): point is {index:number;value:number} => point.value !== undefined);
          if (dataset.chart_type === "bar") {
            const groupWidth = Math.min(70, plotWidth / Math.max(labels.length, 1) * .72);
            const barWidth = groupWidth / Math.max(dataset.series.length, 1);
            return <g key={series.name}>{points.map((point) => <rect key={point.index} x={x(point.index) - groupWidth / 2 + seriesIndex * barWidth} y={y(point.value)} width={Math.max(4, barWidth - 2)} height={top + plotHeight - y(point.value)} fill={colors[seriesIndex % colors.length]} rx="3" />)}</g>;
          }
          const path = points.map((point, index) => `${index ? "L" : "M"}${x(point.index)},${y(point.value)}`).join(" ");
          return <g key={series.name}><path d={path} fill="none" stroke={colors[seriesIndex % colors.length]} strokeWidth="4" />{points.map((point) => <circle key={point.index} cx={x(point.index)} cy={y(point.value)} r="5" fill={colors[seriesIndex % colors.length]} />)}</g>;
        })}
      </svg>
      <div className="chartLegend">{dataset.series.map((series, index) => <span key={series.name}><i style={{background:colors[index % colors.length]}} />{series.name}</span>)}</div>
    </figure>;
  })}</div>;
}
function ResultTimelines({ timelines }: { timelines: ResultTimeline[] }) {
  return <div className="resultTimelines">{timelines.map((timeline) => <figure key={timeline.request_id} className="resultTimeline">
    <figcaption>{timeline.title}</figcaption>
    <div className="timelineTrack">{timeline.events.map((event) => <div key={`${event.date}-${event.label}`} className="timelineEvent"><i /><b>{event.label}</b><small>{event.date}</small></div>)}</div>
  </figure>)}</div>;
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
  async function enqueueTask(activityId: string, agentSelection: "automatic" | "manual", selectedAgents: string[], files: File[], workflowId?: string) {
    if (!prompt.trim()) return;
    const t = await createTask(prompt, activityId, priority, agentSelection, selectedAgents, workflowId);
    try {
      for (const file of files) await uploadTaskDocument(t.id, file);
    } catch (error) {
      await cancelTask(t.id).catch(() => undefined);
      throw error;
    }
    if (activityId !== "custom-workflow") await prepareTask(t.id);
    setId(t.id);
    setSelectedTaskId(t.id);
    setView("task");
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
      `Happy Day ${user?.full_name ?? "OrchestAI user"}`,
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
    builder: ["Workflow Builder", "Create and save a validated sequence of specialist agents."],
    nodes: ["Ollama system", "Connection details for the computer configured to run your models."],
    history: [
      "Task history",
      "Review completed and interrupted orchestration runs.",
    ],
    task: ["Task checkpoint", "Review task details, answer questions, and approve its execution plan."],
    profile: ["Your profile", "Account details, workspace access, and session controls."],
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
            ["builder", "⌁", "Workflow Builder"],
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
        <button className={`profile ${view === "profile" ? "active" : ""}`} onClick={() => setView("profile")} title="Open profile">
          <i>{user ? user.full_name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase() : "OA"}</i>
          <span>
            <b>{user?.full_name ?? "OrchestAI user"}</b>
            <small>{user?.email ?? "Project workspace"}</small>
            <em>Workspace member</em>
          </span>
          <strong aria-label="Signed in" title="Signed in" />
        </button>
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
            activities={activities}
            go={() => setView("new")}
            live={(taskId) => {
              setSelectedTaskId(taskId);
              setView("task");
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
        {view === "builder" && <WorkflowBuilder agents={agents} />}
        {view === "nodes" && (
          <OllamaSystem systemStatus={systemStatus} backendReachable={backendReachable} />
        )}
        {view === "history" && <TaskHistory activities={activities} openTask={(taskId) => { setSelectedTaskId(taskId); setView("task"); }} />}
        {view === "profile" && user && <ProfilePage user={user} signout={async () => { await signOut().catch(() => undefined); setUser(null); setView("landing"); window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`); }} />}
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
function WorkflowBuilder({ agents }: { agents: Agent[] }) {
  const selectableAgents = useMemo(() => agents.filter((agent) => agent.id !== "orchestrator"), [agents]);
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([]),
    [activeId, setActiveId] = useState(""),
    [name, setName] = useState("My agent workflow"),
    [description, setDescription] = useState(""),
    [status, setStatus] = useState<"draft" | "published">("draft"),
    [nodes, setNodes] = useState<WorkflowNode[]>([]),
    [selection, setSelection] = useState("clarification"),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");

  async function refresh() {
    try { setWorkflows(await listWorkflows()); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Could not load workflows."); }
  }
  useEffect(() => {
    void listWorkflows()
      .then(setWorkflows)
      .catch((error: unknown) => setMessage(error instanceof Error ? error.message : "Could not load workflows."));
  }, []);

  function reset() {
    setActiveId(""); setName("My agent workflow"); setDescription(""); setStatus("draft"); setNodes([]); setMessage("");
  }
  function edit(workflow: WorkflowDefinition) {
    setActiveId(workflow.id); setName(workflow.name); setDescription(workflow.description); setStatus(workflow.status);
    setNodes(workflow.nodes.filter((node) => node.type === "agent" || node.type === "approval")); setMessage("");
  }
  function addNode() {
    const agent = selectableAgents.find((item) => item.id === selection);
    const approval = selection === "approval";
    setNodes((current) => [...current, {
      id: `${approval ? "approval" : selection}-${crypto.randomUUID().slice(0, 8)}`,
      type: approval ? "approval" : "agent", agent_id: approval ? null : selection,
      label: approval ? "User approval" : agent?.name ?? selection,
      config: { instructions: "" },
    }]);
  }
  function move(index: number, direction: -1 | 1) {
    setNodes((current) => { const target = index + direction; if (target < 0 || target >= current.length) return current; const copy = [...current]; [copy[index], copy[target]] = [copy[target], copy[index]]; return copy; });
  }
  async function save() {
    setBusy(true); setMessage("");
    try {
      const allNodes: WorkflowNode[] = [
        { id: "start", type: "start", agent_id: null, label: "Start", config: {} },
        ...nodes,
        { id: "end", type: "end", agent_id: null, label: "End", config: {} },
      ];
      const payload = { name, description, status, nodes: allNodes, edges: allNodes.slice(0, -1).map((node, index) => ({ source: node.id, target: allNodes[index + 1].id })) };
      const saved = activeId ? await updateWorkflow(activeId, payload) : await createWorkflow(payload);
      setActiveId(saved.id); setMessage(`${saved.status === "published" ? "Published" : "Saved"} version ${saved.version}.`); await refresh();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not save workflow."); }
    finally { setBusy(false); }
  }
  async function remove() {
    if (!activeId) return;
    setBusy(true);
    try { await deleteWorkflow(activeId); reset(); await refresh(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Could not delete workflow."); }
    finally { setBusy(false); }
  }
  return <div className="workflowBuilderPage">
    <aside className="workflowLibrary"><header><b>Saved workflows</b><button onClick={reset}>+ New</button></header>{workflows.length ? workflows.map((workflow) => <button key={workflow.id} className={activeId === workflow.id ? "active" : ""} onClick={() => edit(workflow)}><b>{workflow.name}</b><small>{workflow.status} · v{workflow.version} · {workflow.nodes.length} nodes</small></button>) : <p>No saved workflows yet.</p>}</aside>
    <section className="workflowEditor">
      <div className="workflowMeta"><label>Name<input value={name} maxLength={120} onChange={(event) => setName(event.target.value)} /></label><label>Status<select value={status} onChange={(event) => setStatus(event.target.value as "draft" | "published")}><option value="draft">Draft</option><option value="published">Published</option></select></label><label className="workflowDescription">Description<textarea value={description} maxLength={2000} onChange={(event) => setDescription(event.target.value)} placeholder="What should this workflow accomplish?" /></label></div>
      <div className="workflowAdd"><select value={selection} onChange={(event) => setSelection(event.target.value)}>{selectableAgents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}<option value="approval">User approval checkpoint</option></select><button onClick={addNode}>Add node</button></div>
      <div className="workflowGraph">
        <article className="workflowFixedNode"><i>▶</i><div><b>Start</b><small>Receives task input</small></div></article>
        {nodes.map((node, index) => <div className="workflowNodeWrap" key={node.id}><span>↓</span><article className={`workflowAgentNode ${node.type}`}><i>{node.type === "approval" ? "✓" : agents.find((agent) => agent.id === node.agent_id)?.icon ?? "A"}</i><div><b>{node.label}</b><small>{node.type === "approval" ? "Pauses so the user can review completed outputs, comment, approve, or stop" : node.agent_id}</small><textarea value={String(node.config.instructions ?? "")} onChange={(event) => setNodes((current) => current.map((item) => item.id === node.id ? { ...item, config: { ...item.config, instructions: event.target.value } } : item))} placeholder={node.type === "approval" ? "What should the user review or decide at this checkpoint?" : "Optional instructions for this node"} /></div><nav><button disabled={index === 0} onClick={() => move(index, -1)}>↑</button><button disabled={index === nodes.length - 1} onClick={() => move(index, 1)}>↓</button><button onClick={() => setNodes((current) => current.filter((item) => item.id !== node.id))}>×</button></nav></article></div>)}
        <span className="workflowArrow">↓</span><article className="workflowFixedNode end"><i>■</i><div><b>End</b><small>Produces the workflow result</small></div></article>
      </div>
      {message && <p className="workflowMessage">{message}</p>}
      <footer className="workflowBuilderActions"><span>Sequential MVP · graph validation is enforced by the backend.</span>{activeId && <button className="dangerButton" disabled={busy} onClick={() => void remove()}>Delete</button>}<button className="primary" disabled={busy || nodes.length === 0 || name.trim().length < 3} onClick={() => void save()}>{busy ? "Saving…" : activeId ? "Save new version" : "Save workflow"}</button></footer>
    </section>
  </div>;
}
function ProfilePage({ user, signout }: { user: AuthUser; signout: () => Promise<void> }) {
  const initials = user.full_name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
  return <div className="profilePage">
    <section className="profileHero">
      <i>{initials}</i><div><span>ACTIVE WORKSPACE MEMBER</span><h2>{user.full_name}</h2><p>{user.email}</p></div><strong><b>●</b> Signed in</strong>
    </section>
    <div className="profileColumns">
      <section className="profileCard"><header><span>Account details</span><small>Managed by authentication</small></header><dl><div><dt>Full name</dt><dd>{user.full_name}</dd></div><div><dt>Email address</dt><dd>{user.email}</dd></div><div><dt>Member since</dt><dd>{new Date(user.created_at).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" })}</dd></div></dl></section>
      <section className="profileCard sessionCard"><header><span>Current session</span><small>Private workspace access</small></header><p>Your account uses an encrypted HttpOnly session cookie. Signing out ends access in this browser.</p><div><b>Session status</b><span>Active</span></div><button onClick={() => void signout()}>Sign out of OrchestAI</button></section>
    </div>
  </div>;
}
function Dashboard({ go, live, agents, activities }: { go: () => void; live: (taskId: string) => void; agents: Agent[]; activities: Activity[] }) {
  const [activeTask, setActiveTask] = useState<QueuedTask | null>(null);
  const [activeRun, setActiveRun] = useState<TaskRun | null>(null);
  const [tasks, setTasks] = useState<QueuedTask[] | null>(null);
  useEffect(() => {
    let mounted = true;
    async function refresh() {
      try {
        const tasks = await listTasks();
        const current = tasks.find((task) => ["planning", "waiting_for_input", "waiting_for_approval", "running"].includes(task.status)) ?? null;
        if (!mounted) return;
        setTasks(tasks);
        setActiveTask(current);
        setActiveRun(current?.status === "running" ? await getTaskRun(current.id) : null);
      } catch {
        if (mounted) { setTasks([]); setActiveTask(null); setActiveRun(null); }
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { mounted = false; window.clearInterval(timer); };
  }, []);
  const activity = activities.find((item) => item.id === activeTask?.activity_id);
  const totalSteps = activity?.default_agents.length ?? 1;
  const completed = activeRun?.steps.filter((item) => item.status === "completed").length ?? 0;
  const percent = activeTask?.status === "running" ? Math.round((completed / totalSteps) * 100) : activeTask ? 5 : 0;
  const completedTasks = tasks?.filter((task) => task.status === "completed").length ?? 0;
  const failedTasks = tasks?.filter((task) => task.status === "failed").length ?? 0;
  const terminalTasks = completedTasks + failedTasks;
  const completionRate = tasks?.length ? Math.round((completedTasks / tasks.length) * 100) : 0;
  const successRate = terminalTasks ? Math.round((completedTasks / terminalTasks) * 100) : 0;
  const availableAgents = agents.filter((agent) => agent.status === "available").length;
  const metricValue = (value: string | number) => tasks === null ? "—" : String(value);
  return (
    <>
      <div className="metrics">
        {[
          ["Total tasks", metricValue(tasks?.length ?? 0), "All tasks in your workspace"],
          ["Completed", metricValue(completedTasks), `${completionRate}% of all tasks`],
          ["Available agents", String(availableAgents), `${agents.length} configured`],
          ["Success rate", metricValue(`${successRate}%`), terminalTasks ? "Across completed and failed tasks" : "No finished runs yet"],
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
          {activeTask && <button onClick={() => live(activeTask.id)}>View details →</button>}
        </div>
        <h2>{activeTask?.title ?? "No active workflow"}</h2>
        <p>{activeTask ? `${activity?.name ?? "Task"} · ${activeTask.status.replaceAll("_", " ")}` : "Create a task to see its real agent execution here."}</p>
        {activeTask && <div className="flow liveAgentFlow">{activity?.default_agents.map((agentId, index) => {
          const recorded = activeRun?.steps.find((item) => item.agent_id === agentId);
          const state = recorded?.status ?? (activeRun?.current_step === index + 1 ? "running" : "waiting");
          return <Node key={agentId} tone={state === "completed" ? "green" : "purple"} cap={agentId.replaceAll("-", " ").toUpperCase()} title={state === "running" ? "Working now" : state === "completed" ? "Completed" : "Waiting"} note={recorded?.output?.model ?? "Local Ollama"} />;
        })}</div>}
        <div className="bar">
          <i style={{ width: `${percent}%` }} />
        </div>
        <div className="barLabel">
          <span>Overall progress</span>
          <b>{percent}%</b>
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
  start: (activityId: string, mode: "automatic" | "manual", agents: string[], files: File[], workflowId?: string) => Promise<void>;
}) {
  const [mode, setMode] = useState<"automatic" | "manual">("automatic");
  const [activityId, setActivityId] = useState(
    activities.find((activity) => activity.prompt === prompt)?.id ?? activities[0]?.id ?? "",
  );
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([]);
  const [workflowId, setWorkflowId] = useState("");
  useEffect(() => { void listWorkflows().then((items) => { const published=items.filter((item)=>item.status==="published"); setWorkflows(published); setWorkflowId((current)=>current || published[0]?.id || ""); }).catch(()=>setWorkflows([])); }, []);
  const currentActivity = activities.find((activity) => activity.id === activityId) ?? activities[0]!;
  const availableAgents = currentActivity.default_agents
    .map((agentId) => agents.find((agent) => agent.id === agentId))
    .filter((agent): agent is Agent => Boolean(agent));
  async function submit() {
    if (prompt.trim().length < 20)
      return setError("Please describe the task in at least 20 characters.");
    if (activityId === "custom-workflow" && !workflowId)
      return setError("Publish and select a workflow before creating this task.");
    if (mode === "manual" && chosen.length === 0)
      return setError("Select at least one specialized agent.");
    if (activityId === "data-analysis" && files.length !== 1)
      return setError("Attach exactly one CSV or XLSX dataset for Data Analysis & Insights.");
    if (activityId === "code-migration" && files.length !== 1)
      return setError("Attach exactly one source-code file for Code Migration Assistant.");
    if (activityId === "software-development" && files.length > 3)
      return setError("Attach no more than three related source-code files for Software Design & Code Advisory.");
    if (files.length > 5)
      return setError("Attach no more than five documents to one task.");
    if (files.some((file) => file.size > 10 * 1024 * 1024))
      return setError("Each document must be 10 MB or smaller.");
    setError("");
    setSubmitting(true);
    try {
      await start(activityId, mode, chosen, files, workflowId || undefined);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not add the task to the queue.");
    } finally {
      setSubmitting(false);
    }
  }
  return (
    <section className="form">
      {submitting && <OrchestAILoader overlay label="Creating and preparing your task…" />}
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
      {activityId === "custom-workflow" && <label className="workflowPicker">PUBLISHED WORKFLOW<select value={workflowId} onChange={(event)=>setWorkflowId(event.target.value)}><option value="">Select a workflow</option>{workflows.map((workflow)=><option key={workflow.id} value={workflow.id}>{workflow.name} · v{workflow.version}</option>)}</select><small>The selected version is snapshotted when the task is submitted.</small></label>}
      {(activityId === "research-report" || activityId === "software-development" || activityId === "planning-strategy" || activityId === "data-analysis" || activityId === "code-migration") && (
        <label className="documentUpload" htmlFor="task-documents">
          <span>↥</span>
          <div>
            <b>{files.length ? `${files.length} file${files.length === 1 ? "" : "s"} selected` : activityId === "data-analysis" ? "Add a dataset" : activityId === "code-migration" ? "Add the source file to migrate" : activityId === "software-development" ? "Add related source files (optional)" : "Add supporting documents"}</b>
            <small>{activityId === "data-analysis" ? "CSV or XLSX · maximum 10 MB" : activityId === "code-migration" ? "PY, JS, TS, Java, C#, Go, PHP, Ruby, Kotlin, Swift, or Rust · maximum 10 MB" : activityId === "software-development" ? "Up to 3 source files · maximum 10 MB each" : "PDF, DOCX, TXT, CSV, or OCR image · maximum 10 MB each"}</small>
            {files.length > 0 && <small className="selectedFileNames">{files.map((file) => file.name).join(" · ")}</small>}
          </div>
          <em>CHOOSE FILES</em>
          <input id="task-documents" type="file" accept={activityId === "data-analysis" ? ".csv,.xlsx" : ["code-migration", "software-development"].includes(activityId) ? ".py,.js,.jsx,.ts,.tsx,.java,.cs,.go,.php,.rb,.kt,.swift,.rs" : ".pdf,.docx,.txt,.csv,.png,.jpg,.jpeg,.webp,.tif,.tiff,.bmp"} multiple={!(["data-analysis", "code-migration"].includes(activityId))} onChange={(event) => {
            const selected = Array.from(event.target.files ?? []);
            const limit = activityId === "software-development" ? 3 : 5;
            setFiles((current) => {
              if (["data-analysis", "code-migration"].includes(activityId)) return selected.slice(0, 1);
              const merged = [...current];
              for (const file of selected) {
                const duplicate = merged.some((item) => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified);
                if (!duplicate && merged.length < limit) merged.push(file);
              }
              return merged;
            });
            event.currentTarget.value = "";
          }} />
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
          {submitting ? "Preparing task…" : "Create task →"}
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
  const [run, setRun] = useState<TaskRun | null>(null);
  const [result, setResult] = useState<TaskResult | null>(null);
  const [showExecutionDetails, setShowExecutionDetails] = useState(false);
  const [showEvidence, setShowEvidence] = useState(false);

  async function load(showLoader = false) {
    if (showLoader) setLoading(true);
    try {
      const [taskData, questionData, planData, runData, resultData] = await Promise.all([
        getTask(taskId), getClarifications(taskId), getExecutionPlan(taskId), getTaskRun(taskId), getTaskResult(taskId),
      ]);
      setTask(taskData);
      setQuestions(questionData);
      setAnswers(Object.fromEntries(questionData.map((question) => [question.id, question.answer ?? ""])));
      setPlan(planData);
      setSteps(planData?.steps ?? []);
      setRun(runData);
      setResult(resultData);
      setError("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load this task.");
    } finally { if (showLoader) setLoading(false); }
  }
  useEffect(() => {
    let active = true;
    Promise.all([getTask(taskId), getClarifications(taskId), getExecutionPlan(taskId), getTaskRun(taskId), getTaskResult(taskId)])
      .then(([taskData, questionData, planData, runData, resultData]) => {
        if (!active) return;
        setTask(taskData);
        setQuestions(questionData);
        setAnswers(Object.fromEntries(questionData.map((question) => [question.id, question.answer ?? ""])));
        setPlan(planData);
        setSteps(planData?.steps ?? []);
        setRun(runData);
        setResult(resultData);
        setError("");
      })
      .catch((failure: unknown) => {
        if (active) setError(failure instanceof Error ? failure.message : "Could not load this task.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [taskId]);
  useEffect(() => {
    if (!task || !(["planning", "running", "revising"].includes(task.status) || (task.status === "queued" && plan?.status === "approved"))) return;
    let fallback: number | undefined;
    const stop = subscribeTaskEvents(taskId, () => { void load(); }, () => {
      if (!fallback) fallback = window.setInterval(() => { void load(); }, 10000);
    });
    return () => { stop(); if (fallback) window.clearInterval(fallback); };
  }, [task?.status, plan?.status]);

  async function submitAnswers() {
    const pending = questions.filter((question) => !question.answer && question.kind !== "user_approval");
    if (pending.some((question) => !answers[question.id]?.trim())) return setError("Answer every pending question before continuing.");
    setBusy(true);
    try {
      for (const question of pending) await answerClarification(taskId, question.id, answers[question.id].trim());
      await load();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not save the answers.");
    } finally { setBusy(false); }
  }

  async function decideCheckpoint(question: ClarificationQuestion, decision: "approve" | "reject") {
    setBusy(true);
    try {
      await answerClarification(taskId, question.id, answers[question.id]?.trim() || (decision === "approve" ? "Approved; continue." : "Rejected; stop here."), decision);
      await load();
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not review the checkpoint."); }
    finally { setBusy(false); }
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

  async function editPlan() {
    setBusy(true);
    try {
      const updated = await updateExecutionPlan(taskId, steps);
      setPlan(updated);
      setTask(await getTask(taskId));
      setError("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not reopen the plan for editing.");
    } finally { setBusy(false); }
  }

  async function prepare() {
    setBusy(true);
    try { setTask(await prepareTask(taskId)); setError(""); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not prepare this task."); }
    finally { setBusy(false); }
  }

  async function retryFailed() {
    setBusy(true);
    try { setRun(await retryFailedTask(taskId)); setTask(await getTask(taskId)); setError(""); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not retry the failed agent step."); }
    finally { setBusy(false); }
  }

  async function cancelActive() {
    setBusy(true);
    try { setTask(await cancelRunningTask(taskId)); setError(""); await load(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not cancel the active workflow."); }
    finally { setBusy(false); }
  }

  async function downloadResult(format: "pdf" | "docx") {
    setBusy(true);
    try { await downloadTaskResult(taskId, format); setError(""); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not download this result."); }
    finally { setBusy(false); }
  }

  async function downloadCodeZip() {
    setBusy(true);
    try { await downloadGeneratedArtifactsZip(taskId); setError(""); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not download the generated files."); }
    finally { setBusy(false); }
  }

  if (loading) return <OrchestAILoader compact label="Loading task checkpoint…" />;
  if (!task) return <div className="emptyState"><b>Task unavailable</b><p>{error}</p><button className="primary" onClick={back}>Back to history</button></div>;
  const activity = activities.find((item) => item.id === task.activity_id)?.name ?? "Legacy task";
  const pendingQuestions = questions.filter((question) => !question.answer);
  const pendingClarifications = pendingQuestions.filter((question) => question.kind !== "user_approval");
  return (
    <div className="checkpointPage">
      <button className="checkpointBack" onClick={back}>← Task history</button>
      {error && <p className="formError" role="alert">{error}</p>}
      <section className="checkpointSummary">
        <div><small>{activity}</small><h2>{task.title}</h2><p>{task.prompt}</p></div>
        <span className={`historyStatus ${task.status}`}>{task.status.replaceAll("_", " ")}</span>
      </section>
      {task.status === "queued" && !plan && <section className="checkpointCard checkpointAction"><div><h3>Prepare with Ollama</h3><p>The Clarification Agent will inspect the request and the Orchestrator will create a reviewable plan.</p></div><button className="primary" disabled={busy} onClick={prepare}>{busy ? "Starting…" : "Prepare task"}</button></section>}
      {task.status === "planning" && <OrchestAILoader compact label="Clarification Agent is reviewing the request… The first local-model response can take one or two minutes." />}
      <section className="checkpointCard">
        <header><span>01</span><div><h3>Clarification</h3><p>Answer only the questions needed before execution can continue.</p></div></header>
        {questions.length ? <div className="questionList">{questions.map((question, index) => (
          <label key={question.id}><b>{index + 1}. {question.question}</b>{question.kind === "user_approval" && <div className="checkpointReview"><strong>Completed work for review</strong>{run?.steps.filter((stepItem)=>stepItem.status==="completed" && stepItem.position < (question.step_position ?? Number.MAX_SAFE_INTEGER) && stepItem.output?.content).map((stepItem)=><article key={stepItem.id}><header><b>{stepItem.position}. {stepItem.agent_id.replaceAll("-", " ")}</b><span className="historyStatus completed">Completed</span></header><div className="agentMarkdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{stepItem.output?.content ?? ""}</ReactMarkdown></div></article>)}{!run?.steps.some((stepItem)=>stepItem.status==="completed" && stepItem.position < (question.step_position ?? Number.MAX_SAFE_INTEGER) && stepItem.output?.content) && <p>No completed specialist output is available before this checkpoint.</p>}</div>}<textarea value={answers[question.id] ?? ""} placeholder={question.kind === "user_approval" ? "Add corrections, constraints, or direction for the remaining agents (optional)" : undefined} disabled={Boolean(question.answer) || busy} onChange={(event) => setAnswers((current) => ({ ...current, [question.id]: event.target.value }))} /><small>{question.answer ? (question.decision ? `Checkpoint ${question.decision}d` : "Answered") : question.kind === "user_approval" ? "Your guidance will be injected into every remaining agent. Approve to resume, or reject to preserve these partial results and stop." : "Required before continuing"}</small>{!question.answer && question.kind === "user_approval" && <span className="planActions"><button type="button" disabled={busy} onClick={()=>void decideCheckpoint(question,"reject")}>Reject and stop</button><button type="button" className="primary" disabled={busy} onClick={()=>void decideCheckpoint(question,"approve")}>Approve and continue</button></span>}</label>
        ))}</div> : <div className="checkpointEmpty">No clarification questions have been requested. The future Clarification Agent will add them here when information is missing.</div>}
        {pendingClarifications.length > 0 && <footer><button className="primary" disabled={busy} onClick={submitAnswers}>{busy ? "Saving…" : "Save answers and continue"}</button></footer>}
      </section>
      <section className="checkpointCard">
        <header><span>02</span><div><h3>Execution plan</h3><p>Review and edit the proposed steps before agents begin.</p></div></header>
        {plan ? <><div className="planSteps">{steps.map((planStep, index) => (
          <article key={`${planStep.agent_id}-${index}`}><i>{index + 1}</i><div><label>STEP TITLE<input value={planStep.title} disabled={busy || plan.status === "approved"} onChange={(event) => setSteps((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, title: event.target.value } : item))} /></label><label>DESCRIPTION<textarea value={planStep.description} disabled={busy || plan.status === "approved"} onChange={(event) => setSteps((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, description: event.target.value } : item))} /></label><small>{planStep.agent_id.replaceAll("-", " ")}</small></div></article>
        ))}</div>{plan.status === "approved" ? <div className="planApproved"><span>✓ Plan approved. Ready for agent execution.</span>{task.activity_id !== "custom-workflow" && !run && !["running", "completed"].includes(task.status) && <button disabled={busy} onClick={editPlan}>Edit plan</button>}</div> : <footer className="planActions"><button disabled={busy} onClick={() => review(false)}>Request changes</button><button className="primary" disabled={busy || pendingQuestions.length > 0} onClick={() => review(true)}>Approve and continue</button></footer>}</> : <div className="checkpointEmpty">Prepare the task to generate its execution plan.</div>}
      </section>
      {plan?.status === "approved" && task.status === "queued" && <section className="checkpointCard checkpointAction"><div><h3>Queued for automatic execution</h3><p>OrchestAI will start this approved task automatically according to priority. Only one workflow runs at a time.</p></div><span className="historyStatus queued">Queue {task.queue_position ?? "—"}</span></section>}
      {plan?.status === "approved" && task.status === "failed" && <section className="checkpointCard checkpointAction"><div><h3>Resume failed workflow</h3><p>Completed outputs will be preserved and execution will restart from the failed step.</p></div><button className="primary" disabled={busy} onClick={retryFailed}>{busy ? "Retrying…" : "Retry failed step"}</button></section>}
      {task.status === "running" && <section className="checkpointCard checkpointAction runningControl"><div><h3>Workflow is running</h3><p>Live agent events update this page automatically. Cancellation takes effect after the current model request finishes.</p></div><button disabled={busy} onClick={cancelActive}>{busy ? "Cancelling…" : "Cancel workflow"}</button></section>}
      {run && <section className="checkpointCard"><header><span>03</span><div><h3>Execution</h3><p>{run.status === "running" ? `Agent step ${run.current_step} is running.` : `Run ${run.status}.`}</p></div></header><div className="agentProgressGrid">{steps.map((planStep, index) => {
        const recorded = run.steps.find((item) => item.agent_id === planStep.agent_id && item.position === index + 1);
        const status = recorded?.status ?? (run.status === "running" && run.current_step === index + 1 ? "running" : "waiting");
        return <article key={`${planStep.agent_id}-${index}`} className={`agentProgressTile ${status}`}><i>{status === "completed" ? "✓" : status === "failed" ? "!" : index + 1}</i><div><b>{planStep.title}</b><span>{status}</span></div></article>;
      })}</div>{run.steps.some((item) => item.output?.content) && <div className="executionDisclosure"><button onClick={() => setShowExecutionDetails((visible) => !visible)} aria-expanded={showExecutionDetails}>{showExecutionDetails ? "Hide execution details" : "View execution details"}</button>{showExecutionDetails && <div className="runSteps executionDetails">{run.steps.filter((item) => item.output?.content).map((item) => <article key={item.id}><b>{item.position}. {item.agent_id.replaceAll("-", " ")}</b><span className={`historyStatus ${item.status}`}>{item.status}</span><div className="agentMarkdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{item.output?.content ?? ""}</ReactMarkdown></div></article>)}</div>}</div>}</section>}
      {result && <section className="checkpointCard"><header className="resultHeader"><span>04</span><div><h3>Final result</h3><p>Generated by the approved OrchestAI pipeline.</p></div><div className="resultActions"><button disabled={busy} onClick={() => downloadResult("pdf")}>Download PDF</button><button disabled={busy} onClick={() => downloadResult("docx")}>Download Word</button></div><span className="verificationBadge">{result.structured_output?.claims?.filter((claim) => claim.status === "verified").length ?? 0} verified claims</span></header>{Boolean(result.structured_output?.datasets?.length) && <ResultCharts datasets={result.structured_output?.datasets ?? []} />}{Boolean(result.structured_output?.timelines?.length) && <ResultTimelines timelines={result.structured_output?.timelines ?? []} />}{Boolean(result.structured_output?.sandbox_artifacts?.length) && <div className="resultCharts">{result.structured_output?.sandbox_artifacts?.filter((artifact) => artifact.content_type.startsWith("image/")).map((artifact) => <figure key={artifact.filename}><img src={`data:${artifact.content_type};base64,${artifact.base64}`} alt={artifact.filename} /><figcaption>{artifact.filename}</figcaption></figure>)}</div>}<div className="taskResult markdownResult"><ReactMarkdown remarkPlugins={[remarkGfm]}>{result.content}</ReactMarkdown></div>{Boolean(result.structured_output?.claims?.length || result.structured_output?.sources?.length) && <div className="evidenceDisclosure"><button onClick={() => setShowEvidence((visible) => !visible)} aria-expanded={showEvidence}>{showEvidence ? "Hide verification and sources" : "View verification and sources"}</button>{showEvidence && <div className="evidencePanel"><section><h4>Verified claims</h4>{result.structured_output?.claims?.length ? result.structured_output.claims.map((claim) => { const claimSources=(result.structured_output?.sources ?? []).filter((source) => claim.source_refs.includes(source.id)); return <article key={claim.id}><span className={`claimState ${claim.status}`}>{claim.status === "unsupported" && !claim.source_refs.length ? "unsupported — no relevant source found" : claim.status}</span><p>{claim.text}</p>{claim.verification_reason && <small className="verificationReason">{claim.verification_reason}</small>}{claimSources.length ? <div className="claimSources"><small>Supporting sources</small>{claimSources.map((source) => source.url ? <a key={source.id} href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : <span key={source.id}>{source.title}</span>)}</div> : <small>No registered supporting source.</small>}</article>; }) : <p>No claims were registered for this task.</p>}</section><section><h4>All sources</h4>{result.structured_output?.sources?.length ? result.structured_output.sources.map((source) => <article key={source.id}><b>{source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : source.title}</b><small>{source.provider === "upload" ? "Uploaded document" : source.provider}</small></article>) : <p>No real sources were registered for this task.</p>}</section></div>}</div>}</section>}
      {result && Boolean(result.structured_output?.generated_artifacts?.length) && <section className="checkpointCard checkpointAction"><div><h3>Generated code files</h3><p>Download the final source files, proposed tests, and OrchestAI artifact manifest.</p></div><button className="primary" disabled={busy} onClick={downloadCodeZip}>{busy ? "Preparing…" : "Download Code ZIP"}</button></section>}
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
