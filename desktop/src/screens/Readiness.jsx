import React from "react";
import { Header, Card, Btn, Badge } from "../ui.jsx";
import { READINESS } from "../data.js";

export default function Readiness({ go, complete }) {
  const gaps = READINESS.filter((r) => !r.ok).length;
  return (
    <>
      <Header eyebrow="Step 4" title="Data readiness">
        <Btn onClick={() => { complete("readiness"); go("run"); }}>Continue to checks</Btn>
      </Header>
      <div className="grid3">
        {READINESS.map((r) => (
          <Card key={r.report}>
            <div className="between"><b>{r.report}</b><Badge tone={r.ok ? "lime" : "orange"}>{r.ok ? "Ready" : "Gap"}</Badge></div>
            <div className="big">{r.rows.toLocaleString("en-IN")}</div>
            <div className="muted">rows · {r.rejected} rejected</div>
            {r.missing.length > 0 && <p className="err">Missing: {r.missing.join(", ")}</p>}
          </Card>
        ))}
      </div>
      {gaps > 0 && <Card><b>{gaps} report has a gap.</b> <span className="muted">Checks that need the missing column show “Not run, data not received”.</span></Card>}
    </>
  );
}
