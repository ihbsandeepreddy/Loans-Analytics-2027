import React, { useState } from "react";
import { Header, Card, Btn, Badge } from "../ui.jsx";
import { EXPORTS } from "../data.js";

export default function Outputs({ complete, done }) {
  const [list, setList] = useState(done.outputs ? EXPORTS : []);
  const [busy, setBusy] = useState("");
  const make = (kind, file) => {
    setBusy(kind);
    setTimeout(() => {
      setList((l) => [{ file, kind, when: new Date().toLocaleString("en-IN") }, ...l]);
      setBusy(""); complete("outputs");
    }, 700);
  };
  return (
    <>
      <Header eyebrow="Step 8" title="Outputs" />
      <div className="split">
        <Card className="grow1">
          <h2>Export</h2>
          <p className="muted">Files go to the engagement’s exports folder and are never overwritten.</p>
          <div className="stack">
            <Btn disabled={!!busy} onClick={() => make("Excel working papers", `working-papers_${Date.now() % 1000}.xlsx`)}>{busy === "Excel working papers" ? "Writing…" : "Excel working papers"}</Btn>
            <Btn kind="ghost" disabled={!!busy} onClick={() => make("PDF summary with A27", `run-summary_${Date.now() % 1000}.pdf`)}>{busy === "PDF summary with A27" ? "Writing…" : "PDF summary with A27"}</Btn>
          </div>
        </Card>
        <Card className="grow2">
          <h2>Exports</h2>
          {list.length === 0 && <p className="muted">Nothing exported yet.</p>}
          <div className="stack">
            {list.map((e) => (
              <div className="row" key={e.file}><span className="grow left"><b>{e.file}</b><br /><span className="muted">{e.kind} · {e.when}</span></span><Badge tone="lime">Saved</Badge></div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
