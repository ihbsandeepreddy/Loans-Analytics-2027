import React from "react";
import { Header, Card, Btn, Badge, Ring, Stat } from "../ui.jsx";
import { STEPS, EXCEPTIONS, CLOSURE } from "../data.js";

export default function Home({ go, done, dispositions, closure, setClosure, engagement }) {
  const count = STEPS.filter((s) => done[s.id]).length;
  const pct = Math.round((count / STEPS.length) * 100);
  const next = STEPS.find((s) => !done[s.id]);
  const open = EXCEPTIONS.filter((_, i) => !dispositions[i]).length;
  return (
    <>
      <Header eyebrow={engagement ? engagement.name : "No engagement open"} title="Review pipeline">
        {next && <Btn onClick={() => go(next.id)}>Continue: {next.label}</Btn>}
      </Header>
      <div className="grid3">
        <div className="hero">
          <Ring pct={pct} />
          <div><div className="hero-title">{count} of {STEPS.length} steps done</div><p>Each step unlocks the next. Pick up where you left off.</p></div>
        </div>
        <Stat tone="lime" label="Checks in catalog" value="A20" sub="15 procedures · A21 next" />
        <Stat label="Open exceptions" value={done.run ? open : "–"} sub={done.run ? "Awaiting a disposition" : "Run checks first"} />
      </div>
      <div className="split">
        <Card className="grow2">
          <h2>Stages</h2>
          <ol className="timeline">
            {STEPS.map((s, i) => (
              <li key={s.id}>
                <span className={"tl-dot" + (done[s.id] ? " done" : s === next ? " cur" : "")}>{done[s.id] ? "✓" : i + 1}</span>
                <button className="tl-row" onClick={() => go(s.id)}>
                  <span className="grow left"><b>{s.label}</b></span>
                  <Badge tone={done[s.id] ? "lime" : s === next ? "violet" : "gray"}>{done[s.id] ? "Done" : s === next ? "Up next" : "Waiting"}</Badge>
                </button>
              </li>
            ))}
          </ol>
        </Card>
        <Card className="grow1">
          <h2>Closure checklist</h2>
          <p className="muted">A27 items before sign-off</p>
          <div className="stack">
            {CLOSURE.map((l, i) => (
              <button key={l} className="check" aria-pressed={closure[i]} onClick={() => setClosure(closure.map((v, j) => (j === i ? !v : v)))}>
                <span className={"box" + (closure[i] ? " on" : "")}>{closure[i] ? "✓" : ""}</span>{l}
              </button>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
