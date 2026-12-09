import React, { useEffect, useRef, useState } from "react";
import { Header, Card, Btn, Badge } from "../ui.jsx";
import { CHECKS } from "../data.js";

export default function RunChecks({ go, complete, done }) {
  const [n, setN] = useState(done.run ? CHECKS.length : 0);
  const [running, setRunning] = useState(false);
  const t = useRef();
  useEffect(() => {
    if (!running) return;
    t.current = setInterval(() => setN((v) => {
      if (v + 1 >= CHECKS.length) { clearInterval(t.current); setRunning(false); complete("run"); }
      return v + 1;
    }), 220);
    return () => clearInterval(t.current);
  }, [running]);
  const start = () => { setN(0); setRunning(true); };
  const pct = Math.round((n / CHECKS.length) * 100);
  return (
    <>
      <Header eyebrow="Step 5" title="Run checks">
        {n >= CHECKS.length ? <Btn onClick={() => go("exceptions")}>Review exceptions</Btn> : <Btn disabled={running} onClick={start}>{running ? "Running…" : "Run A20"}</Btn>}
      </Header>
      <Card>
        <div className="between"><h2>A20 procedures</h2><span className="muted">{n} of {CHECKS.length}</span></div>
        <div className="bar" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><div style={{ width: pct + "%" }} /></div>
        <div className="grid3 tight">
          {CHECKS.map((c, i) => (
            <div className="row" key={c.id}>
              <span className="grow left"><span className="muted small">{c.id}</span><br /><b>{c.name}</b></span>
              <Badge tone={i < n ? "lime" : running && i === n ? "violet" : "gray"}>{i < n ? "Done" : running && i === n ? "Running" : "Waiting"}</Badge>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}
