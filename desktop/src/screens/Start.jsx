import React, { useState } from "react";
import { Header, Card, Btn, Field, Badge, Msg } from "../ui.jsx";
import { api, waitJob } from "../api.js";

export default function Start({ go, state, refreshState, engagement, setEngagement, overview, refresh }) {
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const [ws, setWs] = useState("");
  const [demoName, setDemoName] = useState("demo");
  const [loans, setLoans] = useState(1000);
  const [demo, setDemo] = useState(null);
  const [demoErr, setDemoErr] = useState("");
  const valid = /^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}$/;

  const create = async () => {
    if (!valid.test(name.trim())) return setErr("Use letters, digits, spaces, '_', '.' or '-' (up to 80), starting with a letter or digit.");
    try {
      const r = await api.create(name.trim());
      setErr(""); setName("");
      await refreshState();
      setEngagement(r.name);
    } catch (e) { setErr(e.message); }
  };
  const runDemo = async () => {
    if (!valid.test(demoName.trim())) return setDemoErr("Use letters, digits, spaces, '_', '.' or '-'.");
    setDemoErr("");
    try {
      const job = await api.demo(demoName.trim(), Number(loans) || 1000);
      const j = await waitJob(job, setDemo);
      await refreshState();
      setEngagement(j.result.name);
    } catch (e) { setDemoErr(e.message); }
  };
  const moveWs = async () => {
    try { await api.setWorkspace(ws); setWs(""); await refreshState(); setEngagement(null); } catch (e) { setErr(e.message); }
  };
  const running = demo && demo.state === "running";
  return (
    <>
      <Header eyebrow="Step 1" title="Start an engagement" />
      <div className="split">
        <Card className="grow1">
          <h2>New engagement</h2>
          <p className="muted">One folder per client per quarter, in {state ? <code>{state.workspace}</code> : "the workspace"}.</p>
          <Field id="eng" label="Engagement name">
            <input id="eng" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && create()} placeholder="e.g. ltf-q3-fy27" />
          </Field>
          <Msg tone="err">{err}</Msg>
          <Btn onClick={create}>Create engagement</Btn>
          <details>
            <summary className="muted">Change the workspace folder</summary>
            <div className="stack" style={{ marginTop: 10 }}>
              <input aria-label="Workspace folder" value={ws} onChange={(e) => setWs(e.target.value)} placeholder={state?.workspace} />
              <Btn kind="ghost" disabled={!ws.trim()} onClick={moveWs}>Use this folder</Btn>
            </div>
          </details>
        </Card>
        <Card className="grow2">
          <h2>Existing engagements</h2>
          {state && state.engagements.length === 0 && <p className="muted">None yet. Create one, or try the synthetic demo below.</p>}
          <div className="stack">
            {(state?.engagements || []).map((n) => (
              <button key={n} className={"row" + (engagement === n ? " sel" : "")} onClick={() => setEngagement(n)}>
                <span className="grow left"><b>{n}</b></span>
                {engagement === n ? <Badge tone="lime">Open</Badge> : <Badge>Open it</Badge>}
              </button>
            ))}
          </div>
          {engagement && overview && <div className="foot"><Btn onClick={() => go("load")}>Next: Load data</Btn></div>}
        </Card>
      </div>
      <div className="split">
        <Card className="grow1">
          <h2>Try with a synthetic book</h2>
          <p className="muted">Generates made-up loans with planted exceptions (no client data), loads them, runs the A20 checks and writes the Excel and PDF. Takes about a minute.</p>
          <div className="split">
            <Field id="dn" label="Engagement name"><input id="dn" value={demoName} onChange={(e) => setDemoName(e.target.value)} /></Field>
            <Field id="dl" label="Loans (1,000 to 20,000)"><input id="dl" type="number" min="1000" max="20000" step="500" value={loans} onChange={(e) => setLoans(e.target.value)} /></Field>
          </div>
          <Btn kind="ghost" disabled={running} onClick={runDemo}>{running ? "Building the demo…" : "Create demo engagement"}</Btn>
          {demo && <div className="stack small">{demo.messages.map((m, i) => <span key={i} className="muted">{m}</span>)}{demo.state === "done" && <b>Demo ready.</b>}</div>}
          <Msg tone="err">{demoErr}</Msg>
        </Card>
        {overview && (
          <Card className="grow2">
            <h2>Where files go for {overview.name}</h2>
            <div className="stack">
              {overview.folders.map(([what, path]) => <div key={what} className="row"><span className="grow left"><b>{what}</b><br /><code className="small">{path}</code></span></div>)}
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
