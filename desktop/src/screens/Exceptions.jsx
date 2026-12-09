import React, { useState } from "react";
import { Header, Card, Btn, Badge, Field } from "../ui.jsx";
import { EXCEPTIONS } from "../data.js";

export default function Exceptions({ complete, dispositions, setDispositions }) {
  const [filter, setFilter] = useState("all");
  const [sel, setSel] = useState(0);
  const [form, setForm] = useState({ initials: "", comment: "" });
  const rows = EXCEPTIONS.map((e, i) => ({ ...e, i, closed: !!dispositions[i] })).filter((r) => filter === "all" || (filter === "open") !== r.closed);
  const cur = EXCEPTIONS[sel];
  const save = () => {
    const next = { ...dispositions, [sel]: dispositions[sel] ? undefined : { ...form } };
    setDispositions(next);
    setForm({ initials: "", comment: "" });
    if (EXCEPTIONS.every((_, i) => next[i])) complete("exceptions");
  };
  const ready = dispositions[sel] || (form.initials.trim() && form.comment.trim());
  return (
    <>
      <Header eyebrow="Step 6" title="Exception explorer" />
      <div className="split">
        <Card className="grow2">
          <div className="chips" role="group" aria-label="Filter">
            {["all", "open", "closed"].map((f) => <button key={f} className={"chip" + (filter === f ? " dark" : "")} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f[0].toUpperCase() + f.slice(1)}</button>)}
          </div>
          <div className="stack">
            {rows.map((r) => (
              <button key={r.lan} className={"row clickable" + (sel === r.i ? " sel" : "")} onClick={() => setSel(r.i)}>
                <span className="grow left"><b>{r.lan}</b><br /><span className="muted">{r.check}</span></span>
                <span className="num-r">₹ {r.amount}</span>
                <Badge tone={r.closed ? "lime" : "orange"}>{r.closed ? "Closed" : "Open"}</Badge>
              </button>
            ))}
          </div>
        </Card>
        <section className="card dark grow1">
          <div className="muted-d">Selected exception</div>
          <div className="big-d">{cur.lan}</div>
          <div className="muted-d">{cur.check} · ₹ {cur.amount}</div>
          {dispositions[sel] ? (
            <p>Dispositioned by <b>{dispositions[sel].initials}</b>: {dispositions[sel].comment}</p>
          ) : (
            <>
              <Field id="ini" label="Reviewer initials"><input id="ini" value={form.initials} onChange={(e) => setForm({ ...form, initials: e.target.value })} placeholder="e.g. SR" /></Field>
              <Field id="cm" label="Comment"><input id="cm" value={form.comment} onChange={(e) => setForm({ ...form, comment: e.target.value })} placeholder="Reason for disposition" /></Field>
            </>
          )}
          <Btn kind="lime" disabled={!ready} onClick={save}>{dispositions[sel] ? "Reopen" : "Save disposition"}</Btn>
        </section>
      </div>
    </>
  );
}
