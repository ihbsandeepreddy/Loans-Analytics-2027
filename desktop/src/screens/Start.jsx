import React, { useState } from "react";
import { Header, Card, Btn, Field, Badge } from "../ui.jsx";
import { ENGAGEMENTS } from "../data.js";

export default function Start({ go, engagement, setEngagement, complete }) {
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const valid = /^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}$/;
  const open = (e) => { setEngagement(e); complete("start"); };
  const create = () => {
    if (!valid.test(name.trim())) return setErr("Use letters, digits, spaces, '_', '.' or '-' (up to 80), starting with a letter or digit.");
    setErr(""); open({ name: name.trim(), tape: "" }); setName("");
  };
  return (
    <>
      <Header eyebrow="Step 1" title="Start an engagement">
        <Btn kind="ghost" onClick={() => open(ENGAGEMENTS[0])}>Create demo engagement</Btn>
      </Header>
      <div className="split">
        <Card className="grow1">
          <h2>New engagement</h2>
          <p className="muted">One folder per client per quarter.</p>
          <Field id="eng" label="Engagement name">
            <input id="eng" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Client Q2 FY27" />
          </Field>
          {err && <p className="err" role="alert">{err}</p>}
          <Btn onClick={create}>Create engagement</Btn>
        </Card>
        <Card className="grow2">
          <h2>Existing engagements</h2>
          <div className="stack">
            {ENGAGEMENTS.map((e) => (
              <button key={e.name} className={"row" + (engagement?.name === e.name ? " sel" : "")} onClick={() => open(e)}>
                <span className="grow left"><b>{e.name}</b><br /><span className="muted">{e.note}</span></span>
                {engagement?.name === e.name ? <Badge tone="lime">Open</Badge> : <Badge>Open</Badge>}
              </button>
            ))}
          </div>
          {engagement && <div className="foot"><Btn onClick={() => go("load")}>Next: Load data</Btn></div>}
        </Card>
      </div>
    </>
  );
}
