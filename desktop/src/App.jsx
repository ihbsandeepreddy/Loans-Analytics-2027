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
import Home from "./screens/Home.jsx";

const SCREENS = { home: Home, start: Start, load: Load, mapping: Mapping, readiness: Readiness, run: RunChecks, exceptions: Exceptions, analytics: Analytics, outputs: Outputs };
const NO_ENG = { start: false, load: false, mapping: false, readiness: false, run: false, exceptions: false, analytics: false, outputs: false };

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

  return (
    <div className="shell">
      <nav className="rail" aria-label="Review steps">
        <div className="brand"><div className="logo">ल</div><div className="brand-name">Lekhāparīkṣā</div></div>
        <button className={"nav" + (screen === "home" ? " on" : "")} onClick={() => go("home")}><span className="dot" />Pipeline</button>
        <div className="rail-label">Review steps</div>
        {STEPS.map((s, i) => (
          <button key={s.id} className={"nav" + (screen === s.id ? " on" : "")} onClick={() => go(s.id)}>
            <span className={"num" + (done[s.id] ? " done" : "")}>{done[s.id] ? "✓" : i + 1}</span>
            <span className="grow">{s.label}</span>
            {s.id === "exceptions" && done.run && open > 0 && <span className="pill">{open.toLocaleString("en-IN")}</span>}
          </button>
        ))}
        <div className="grow" />
        <div className="note">
          {engagement ? <><b>{engagement}</b><br /></> : <><b>No engagement open.</b><br /></>}
          {overview && runId && <>Run {overview.runs.find((r) => r.run_id === runId)?.created_at?.replace("T", " ")}<br /></>}
          <b>Runs locally.</b> Client data stays on this computer.
        </div>
      </nav>
      <main className="main">
        {error && <div className="card banner" role="alert"><b>Something went wrong.</b> <span>{error}</span></div>}
        <Screen {...ctx} />
      </main>
    </div>
  );
}
