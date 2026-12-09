import React, { useState } from "react";
import { STEPS, EXCEPTIONS, CLOSURE } from "./data.js";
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

export default function App() {
  const [screen, setScreen] = useState(() => window.location.hash.slice(1) || "home");
  const [engagement, setEngagement] = useState(null);
  const [done, setDone] = useState({ start: false, load: false, mapping: false, readiness: false, run: false, exceptions: false, analytics: false, outputs: false });
  const [dispositions, setDispositions] = useState({});
  const [closure, setClosure] = useState(CLOSURE.map(() => false));

  const go = (id) => { setScreen(id); window.location.hash = id; };
  const complete = (id) => setDone((d) => ({ ...d, [id]: true }));
  const ctx = { go, engagement, setEngagement, done, complete, dispositions, setDispositions, closure, setClosure };
  const Screen = SCREENS[screen] || Home;
  const open = EXCEPTIONS.filter((_, i) => !dispositions[i]).length;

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
            {s.id === "exceptions" && done.run && open > 0 && <span className="pill">{open}</span>}
          </button>
        ))}
        <div className="grow" />
        <div className="note"><b>Runs locally.</b> Client data stays on this computer.</div>
      </nav>
      <main className="main">
        <Screen {...ctx} />
      </main>
    </div>
  );
}
