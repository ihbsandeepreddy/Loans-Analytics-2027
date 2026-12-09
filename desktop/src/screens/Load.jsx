import React, { useState } from "react";
import { Header, Card, Btn, Field, Badge } from "../ui.jsx";

const OK = /\.(csv|txt|tsv|xlsx)$/i;
export default function Load({ go, complete }) {
  const [files, setFiles] = useState([]);
  const [asOn, setAsOn] = useState("2026-09-30");
  const [key, setKey] = useState("");
  const [over, setOver] = useState(false);
  const add = (list) => setFiles((f) => [...f, ...Array.from(list).map((x) => ({ name: x.name, ok: OK.test(x.name) }))]);
  const good = files.filter((f) => f.ok);
  const load = () => { complete("load"); go("mapping"); };
  return (
    <>
      <Header eyebrow="Step 2" title="Load data" />
      <div className="split">
        <Card className="grow1">
          <h2>Load a tape</h2>
          <label className={"drop" + (over ? " over" : "")} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}>
            <input type="file" multiple hidden onChange={(e) => add(e.target.files)} />
            <b>Drop files or click to choose</b><span className="muted">CSV, TXT, TSV or XLSX. Save .xls as .xlsx first.</span>
          </label>
          <Field id="asof" label="Tape (as-on) date"><input id="asof" type="date" value={asOn} onChange={(e) => setAsOn(e.target.value)} /></Field>
          <Field id="key" label="PII key for this engagement"><input id="key" type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Not saved" /></Field>
          <Btn disabled={!good.length || !key} onClick={load}>Load {good.length || ""} file{good.length === 1 ? "" : "s"}</Btn>
          {!key && <p className="muted">Enter the PII key to enable loading.</p>}
        </Card>
        <Card className="grow2">
          <h2>Files chosen</h2>
          {files.length === 0 && <p className="muted">Nothing yet. One tape date at a time.</p>}
          <div className="stack">
            {files.map((f, i) => (
              <div className="row" key={i}><span className="grow left">{f.name}</span><Badge tone={f.ok ? "lime" : "orange"}>{f.ok ? "Supported" : "Unsupported"}</Badge></div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
