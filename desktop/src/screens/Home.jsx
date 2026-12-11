import React, { useEffect, useState } from "react";
import { Header, Card, Btn, Badge, Ring, Stat } from "../ui.jsx";
import { STEPS } from "../steps.js";
import { api } from "../api.js";

const CELL = { P: "lime", O: "orange", "N/A": "gray" };

export default function Home({ go, done, overview, state, engagement, runId }) {
  const [closure, setClosure] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    setClosure([]); setErr("");
    if (engagement && runId) api.closure(engagement, runId).then(setClosure).catch((e) => setErr(e.message));
  }, [engagement, runId, overview]);
  const count = STEPS.filter((s) => done[s.id]).length;
  const pct = Math.round((count / STEPS.length) * 100);
  const next = STEPS.find((s) => !done[s.id]);
  const a20 = state?.catalog?.a20;
  const a21 = state?.catalog?.a21;
  return (
    <>
      <Header eyebrow={engagement || "No engagement open"} title="Review pipeline">
        {next && <Btn onClick={() => go(next.id)}>Continue: {next.label}</Btn>}
      </Header>
      <div className="grid3">
        <div className="hero">
          <Ring pct={pct} />
          <div><div className="hero-title">{count} of {STEPS.length} steps done</div><p>Each step's status comes from the engagement's own files. Pick up where you left off.</p></div>
        </div>
        <Stat tone="lime" label="Checks in the catalog" value={a20 ? a20.implemented : "–"} sub={a20 ? `A20 checks that run · A21: ${a21.implemented} of ${a21.total} built` : "Loading…"} />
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
          <h2>A27 closure checklist</h2>
          <p className="muted">From the selected run. Ind AS, TOC &amp; TOD and Sample Docs stay open for the auditor; the Excel working papers have the full sheet.</p>
          {!runId && <p className="muted">Run the checks to fill this in.</p>}
          {err && <p className="err">{err}</p>}
          <div className="stack">
            {closure.filter((r) => r.checks > 0).map((r) => (
              <div key={r.sl} className="check" title={r.basis}>
                <span className="grow">{r.particulars}<br /><span className="muted small">{r.basis}</span></span>
                <Badge tone={CELL[r.data_status]}>Data {r.data_status}</Badge>
                <Badge tone={CELL[r.analytics]}>Analytics {r.analytics}</Badge>
              </div>
            ))}
          </div>
          {closure.some((r) => r.checks === 0) && (
            <details><summary className="muted">{closure.filter((r) => r.checks === 0).length} areas outside loan analytics (the auditor completes them)</summary>
              <p className="small">{closure.filter((r) => r.checks === 0).map((r) => r.particulars).join(" · ")}</p>
            </details>
          )}
        </Card>
      </div>
    </>
  );
}
