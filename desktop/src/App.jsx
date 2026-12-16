import React, { useCallback, useEffect, useState } from "react";
import { api, setPiiKey } from "./api.js";
import { STEPS } from "./steps.js";
import Start from "./screens/Start.jsx";
import Load from "./screens/Load.jsx";
import Mapping from "./screens/Mapping.jsx";
import Readiness from "./screens/Readiness.jsx";
import RunChecks from "./screens/RunChecks.jsx";
import Exceptions from "./screens/Exceptions.jsx";
import Analytics from "./screens/Analytics.jsx";
import Outputs from "./screens/Outputs.jsx";
import Review from "./screens/Review.jsx";
import Home from "./screens/Home.jsx";
import Find from "./screens/Find.jsx";
import Settings from "./screens/Settings.jsx";
import Sql from "./screens/Sql.jsx";
import System from "./screens/System.jsx";

const SCREENS = { home: Home, start: Start, load: Load, mapping: Mapping, readiness: Readiness, find: Find, settings: Settings, run: RunChecks, exceptions: Exceptions, analytics: Analytics, review: Review, outputs: Outputs, sql: Sql, system: System };
const NO_ENG = Object.fromEntries(STEPS.map((s) => [s.id, false]));
// The 11 steps in five stages, shown as pills along the top; a stage's steps as tabs below.
const PHASES = [
  { id: "start", label: "Start", steps: ["start"] },
  { id: "load", label: "Load reports", steps: ["load", "mapping", "readiness", "find"] },
  { id: "run", label: "Run checks", steps: ["settings", "run"] },
  { id: "review", label: "Review exceptions", steps: ["exceptions", "analytics", "review"] },
  { id: "export", label: "Export papers", steps: ["outputs"] },
];
const TOOLS = [
  { id: "sql", label: "SQL workbench", ico: "⌘" },
  { id: "system", label: "System monitor", ico: "◔" },
];

export default function App() {
  const [screen, setScreen] = useState(() => (SCREENS[window.location.hash.slice(1)] ? window.location.hash.slice(1) : "home"));
  const [state, setState] = useState(null);
  const [engagement, setEngagementRaw] = useState(() => localStorage.getItem("lekha.engagement") || null);
  const [overview, setOverview] = useState(null);
  const [runId, setRunId] = useState(null);
  const [key, setKey] = useState("");
  const [exCheck, setExCheck] = useState(""); // a check picked on Run checks, shown on Exceptions
  const [error, setError] = useState("");

  const refreshState = useCallback(() => api.state().then(setState).catch((e) => setError(e.message)), []);
  const refresh = useCallback(async () => {
    if (!engagement) { setOverview(null); return null; }
    try {
      const o = await api.overview(engagement);
      setOverview(o);
      setRunId((r) => (r && o.runs.some((x) => x.run_id === r) ? r : o.latest_run));
      setError("");
      return o;
    } catch (e) {
      setOverview(null);
      setError(e.message);
      return null;
    }
  }, [engagement, key]);

  useEffect(() => { refreshState(); }, [refreshState]);
  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => {
    const onHash = () => { const h = window.location.hash.slice(1); if (SCREENS[h]) setScreen(h); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  // An engagement that is no longer in the workspace is dropped; with none open, the one
  // worked on last is reopened (the window's address, and so its storage, changes per start).
  useEffect(() => {
    if (!state) return;
    if (engagement && !state.engagements.includes(engagement)) setEngagement(state.recent || null);
    else if (!engagement && state.recent) setEngagement(state.recent);
  }, [state]);

  const setEngagement = (name) => {
    setEngagementRaw(name);
    setRunId(null);
    setKey(""); setPiiKey("");
    if (name) localStorage.setItem("lekha.engagement", name); else localStorage.removeItem("lekha.engagement");
  };
  const changeKey = (k) => { setKey(k); setPiiKey(k); };
  const go = (id) => { setScreen(id); window.location.hash = id; };
  const openExceptions = (ref) => { setExCheck(ref || ""); go("exceptions"); };
  const done = overview ? overview.steps : NO_ENG;
  const ctx = { go, state, refreshState, engagement, setEngagement, overview, refresh, done, runId, setRunId, piiKey: key, changeKey, exCheck, setExCheck, openExceptions };
  const Screen = SCREENS[screen] || Home;
  const open = overview?.open_exceptions || 0;

  const phaseOf = (id) => PHASES.find((p) => p.steps.includes(id));
  const cur = phaseOf(screen);
  const run = overview && runId ? overview.runs.find((r) => r.run_id === runId) : null;
  const icon = (state) => state === "on"
    ? <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M12 3 22 20H2Z" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinejoin="round" /></svg>
    : state === "done"
      ? <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" strokeWidth="2" /><path d="m7.5 12.5 3 3 6-6.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
      : <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="m12 2.8 2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8Z" fill="#22b07d" stroke="#1b1530" strokeWidth="1.8" strokeLinejoin="round" /></svg>;

  return (
    <div className="shell">
      <header className="top">
        <svg className="deco" viewBox="0 0 330 190" aria-hidden="true">
          <path className="s1" d="M70 20 110 92H30Z" fill="#ffc93c" stroke="#1b1530" strokeWidth="3" strokeLinejoin="round" />
          <circle className="s2" cx="215" cy="70" r="70" fill="#3d5afe" stroke="#1b1530" strokeWidth="3" />
          <rect className="s1" x="282" y="96" width="44" height="60" rx="10" transform="rotate(16 304 126)" fill="#22b07d" stroke="#1b1530" strokeWidth="3" />
          <path className="s2" d="M140 160c14-18 28-18 40 0s28 18 40 0" fill="none" stroke="#ff7a3d" strokeWidth="7" strokeLinecap="round" />
        </svg>
        <div className="top-row">
          <button className="plain brand" onClick={() => go("home")} aria-label="Overview"><div className="logo" aria-hidden="true">ल</div><div className="left"><div className="brand-name">Lekhāparīkṣā</div><div className="brand-sub">Loan book analytics</div></div></button>
          {engagement ? <span className="tagx yellow">{engagement}{run ? " · run " + run.created_at.slice(0, 10) : ""}</span> : <span className="tagx dash">No engagement open</span>}
          <span className="tagx"><span className="live" />Runs locally</span>
          <span className="tagx dash">Client data stays on this computer</span>
          <div className="tools">{TOOLS.map((t) => <button key={t.id} className={"btn small " + (screen === t.id ? "primary" : "ghost")} onClick={() => go(t.id)}>{t.label}</button>)}</div>
        </div>
        <nav className="phases" aria-label="Review stages">
          <button className={"phase home" + (screen === "home" ? " on" : "")} onClick={() => go("home")} aria-label="Overview"><span className="pi">◆</span>Overview</button>
          {PHASES.map((p) => {
            const st = cur === p ? "on" : p.steps.every((id) => done[id]) ? "done" : "next";
            const n = p.steps.filter((id) => done[id]).length;
            return (
              <button key={p.id} className={"phase " + st} onClick={() => go(p.steps.find((id) => !done[id]) || p.steps[0])} aria-current={cur === p ? "step" : undefined}>
                <span className="pi">{icon(st)}</span>{p.label}
                {p.id === "review" && done.run && open > 0 ? <span className="pill" style={{ marginLeft: "auto" }}>{open.toLocaleString("en-IN")}</span> : <span className="pn">{n}/{p.steps.length}</span>}
              </button>
            );
          })}
        </nav>
        <div className="substeps" role="tablist">
          {cur ? cur.steps.map((id) => {
            const s = STEPS.find((x) => x.id === id);
            const i = STEPS.indexOf(s);
            return <button key={id} role="tab" aria-selected={screen === id} className={"sub-step" + (screen === id ? " on" : "")} onClick={() => go(id)}>{done[id] ? <span className="ok">✓</span> : <span className="num-r">{String(i + 1).padStart(2, "0")}</span>}{s.label}</button>;
          }) : <span className="muted small" style={{ padding: "7px 2px" }}>Pick a stage to start, or use the tools on the right.</span>}
        </div>
      </header>
      <main className="main">
        {error && <div className="card banner" role="alert"><b>Something went wrong.</b> <span>{error}</span></div>}
        <div className="screen" key={screen + (engagement || "")}><Screen {...ctx} /></div>
      </main>
    </div>
  );
}
