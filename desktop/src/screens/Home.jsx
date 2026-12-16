import React from "react";
import { Header, Card, Btn, Badge, Ring, Stat } from "../ui.jsx";
import { STEPS } from "../steps.js";

export default function Home({ go, done, overview, state, engagement, runId }) {
  const count = STEPS.filter((s) => done[s.id]).length;
  const pct = Math.round((count / STEPS.length) * 100);
  const next = STEPS.find((s) => !done[s.id]);
  const a20 = state?.catalog?.a20;
  const a21 = state?.catalog?.a21;
  return (
    <>
      <Header eyebrow={engagement || "No engagement open"} title="Overview">
        {next && <Btn onClick={() => go(next.id)}>Continue: {next.label}</Btn>}
      </Header>
      <div className="grid3">
        <div className="hero">
          <Ring pct={pct} />
          <div><div className="hero-title">{count} of {STEPS.length} steps done</div><p>Each step's status comes from the engagement's own files. Pick up where you left off.</p></div>
        </div>
        <Stat tone="lime" label="Analytics in the library" value={a20 ? a20.implemented + a21.implemented : "–"} sub={a20 ? (a21.total - a21.implemented ? `Run in audit-process order · ${a21.total - a21.implemented} more planned` : `${a20.implemented} core and ${a21.implemented} advanced, run in audit-process order`) : "Loading…"} />
        <Stat label="Open exceptions" value={done.run ? (overview?.open_exceptions ?? 0).toLocaleString("en-IN") : "–"} sub={done.run ? "In the latest run, awaiting a disposition" : "Run checks first"} />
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
          {overview && overview.needs_mapping.length > 0 && <p className="err">Key columns not mapped for: {overview.needs_mapping.join(", ")}. Open Column mapping.</p>}
        </Card>
        <Card className="grow1">
          <h2>Tools</h2>
          <p className="sub">Look into the data at any step.</p>
          <div className="stack">
            {[["find", "Find records", "Any LAN, customer or value across every file loaded"], ["settings", "Analytics settings", "Cut-off date, limits, tolerances, periods and sample size"], ["sql", "SQL workbench", "Your own queries on the loaded data, read-only"], ["system", "System monitor", "Memory and processor use, engine limits"]].map(([id, t, sub]) => (
              <button key={id} className="tl-row" onClick={() => go(id)}><span className="grow left"><b>{t}</b><br /><span className="muted small">{sub}</span></span><span className="muted">→</span></button>
            ))}
          </div>
          {runId && <>
            <hr className="sep" />
            <h3>Outputs of the latest run</h3>
            <p className="muted small" style={{ margin: 0 }}>One Excel workbook (lead sheet in process order, exception register, LAN-wise view, customer risk profile, TOC/TOD sample, trends, control totals, data profile) and a folder of CSVs with every exception.</p>
            <div><Btn kind="ghost" onClick={() => go("outputs")}>Go to Outputs</Btn></div>
          </>}
        </Card>
      </div>
    </>
  );
}
