import React, { useEffect, useState } from "react";
import { Header, Card, Btn, Badge, Msg, NeedEngagement } from "../ui.jsx";
import { api } from "../api.js";

export default function Outputs({ go, engagement, runId, overview, refresh }) {
  const [list, setList] = useState([]);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(["", ""]);
  const load = () => api.exports(engagement).then(setList).catch((e) => setMsg(["err", e.message]));
  useEffect(() => { if (engagement) load(); }, [engagement]);
  if (!engagement) return <><Header eyebrow="Step 8" title="Outputs" /><NeedEngagement go={go} /></>;

  const make = async (kind) => {
    setBusy(kind); setMsg(["", ""]);
    try {
      const r = await api.exportRun(engagement, kind, runId);
      setMsg(["ok", `Saved ${r.file} in ${r.folder}`]);
      await load(); refresh();
    } catch (e) { setMsg(["err", e.message]); }
    setBusy("");
  };
  const download = async (f) => {
    try {
      const blob = await api.download(engagement, f.path);
      const url = URL.createObjectURL(blob);
      const a = Object.assign(document.createElement("a"), { href: url, download: f.file });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (e) { setMsg(["err", e.message]); }
  };
  const run = overview?.runs.find((r) => r.run_id === runId);
  return (
    <>
      <Header eyebrow="Step 8" title="Outputs" />
      <div className="split">
        <Card className="grow1">
          <h2>Export</h2>
          {runId ? <p className="muted">For the run of {run?.created_at?.replace("T", " ")}. Files go to the engagement’s exports folder and are never overwritten.</p>
            : <p className="muted">No check run yet: run the checks first.</p>}
          <div className="stack">
            <Btn disabled={!!busy || !runId} onClick={() => make("xlsx")}>{busy === "xlsx" ? "Writing…" : "Excel working papers"}</Btn>
            <Btn kind="ghost" disabled={!!busy || !runId} onClick={() => make("pdf")}>{busy === "pdf" ? "Writing…" : "PDF summary with A27"}</Btn>
          </div>
          <Msg tone={msg[0]}>{msg[1]}</Msg>
        </Card>
        <Card className="grow2">
          <h2>Exports</h2>
          {overview && <p className="muted small">Folder: <code>{overview.root}{overview.root.includes("\\") ? "\\" : "/"}exports</code></p>}
          {list.length === 0 && <p className="muted">Nothing exported yet.</p>}
          <div className="stack">
            {list.map((f) => (
              <div className="row" key={f.path}>
                <span className="grow left"><b>{f.file}</b><br /><span className="muted">{f.kind} · {f.modified.replace("T", " ")} · {f.size_kb.toLocaleString("en-IN")} KB{f.run_id === runId ? " · this run" : ""}</span></span>
                <Badge tone="lime">Saved</Badge>
                <Btn kind="ghost" onClick={() => download(f)}>Download</Btn>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
