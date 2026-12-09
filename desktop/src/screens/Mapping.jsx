import React, { useState } from "react";
import { Header, Card, Btn } from "../ui.jsx";
import { HEADERS } from "../data.js";

export default function Mapping({ go, complete }) {
  const [pick, setPick] = useState({});
  const left = HEADERS.length - Object.keys(pick).length;
  const save = () => { complete("mapping"); go("readiness"); };
  return (
    <>
      <Header eyebrow="Step 3" title="Column mapping"><Btn disabled={left > 0} onClick={save}>Save mapping</Btn></Header>
      <Card>
        <div className="between"><h2>Headers to review</h2><span className="muted">{left} left</span></div>
        <p className="muted">Choose the A25 column for each header, or ignore it. Silver is rebuilt for every loaded tape of the report.</p>
        <div className="stack">
          {HEADERS.map((h, i) => (
            <div className="row" key={h.header}>
              <span className="grow left"><span className="muted small">Header in file</span><br /><b>{h.header}</b></span>
              <div className="chips" role="group" aria-label={"Map " + h.header}>
                {h.options.map((o) => (
                  <button key={o} className={"chip" + (pick[i] === o ? " on" : "")} aria-pressed={pick[i] === o} onClick={() => setPick({ ...pick, [i]: o })}>{o}</button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}
