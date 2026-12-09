import React, { useEffect, useState } from "react";
import { Header, Card, Btn, Badge, Field, Msg, NeedEngagement, NeedRun, plural } from "../ui.jsx";
import { api, money, count } from "../api.js";

const SEV = { High: "orange", Medium: "violet", Low: "gray" };
const key = (r) => r.check_ref + "|" + r.entity_id;

export default function Exceptions({ go, engagement, runId, overview, refresh, state }) {
  const [filter, setFilter] = useState({ status: "open", check: "", severity: "", q: "" });
  const [data, setData] = useState(null);
  const [sel, setSel] = useState({});
  const [focus, setFocus] = useState(null);
  const [form, setForm] = useState({ status: "Explained, no misstatement", reviewer: "", comment: "" });
  const [msg, setMsg] = useState(["", ""]);
  const [lan, setLan] = useState(null);
  const load = () => api.exceptions(engagement, runId, filter).then((d) => { setData(d); setFocus((f) => d.rows.find((r) => f && key(r) === key(f)) || d.rows[0] || null); }).catch((e) => setMsg(["err", e.message]));
  useEffect(() => { if (engagement && runId) { const t = setTimeout(load, 200); return () => clearTimeout(t); } }, [engagement, runId, filter]);
  useEffect(() => {
    setLan(null);
    if (focus?.lan) api.lan(engagement, focus.lan).then(setLan).catch(() => setLan(null));
  }, [focus?.lan]);
  if (!engagement) return <><Header eyebrow="Step 6" title="Exception explorer" /><NeedEngagement go={go} /></>;
  if (!runId) return <><Header eyebrow="Step 6" title="Exception explorer" /><NeedRun go={go} /></>;

  const picked = data ? data.rows.filter((r) => sel[key(r)]) : [];
  const targets = picked.length ? picked : focus ? [focus] : [];
  const save = async () => {
    if (!form.reviewer.trim()) return setMsg(["err", "Reviewer initials are required."]);
    try {
      const r = await api.dispose(engagement, { items: targets.map((t) => [t.check_ref, t.entity_id]), status: form.status, reviewer: form.reviewer, comment: form.comment, run_id: runId });
      setMsg(["ok", `Saved ${plural(r.saved, "disposition")}.`]);
      setSel({}); setForm({ ...form, comment: "" });
      await load(); refresh();
    } catch (e) { setMsg(["err", e.message]); }
  };
  const allOn = data && data.rows.length > 0 && data.rows.every((r) => sel[key(r)]);
  return (
    <>
      <Header eyebrow="Step 6" title="Exception explorer">
        {data && <span className="muted">{count(data.counts.open)} open of {count(data.counts.total)}</span>}
      </Header>
      {data && data.counts.total === 0 && <Card><b>This run has no exceptions.</b></Card>}
      <div className="split">
        <Card className="grow2">
          <div className="chips" role="group" aria-label="Filter">
            {["all", "open", "closed"].map((f) => <button key={f} className={"chip" + (filter.status === f || (f === "all" && !filter.status) ? " dark" : "")} aria-pressed={filter.status === f} onClick={() => setFilter({ ...filter, status: f === "all" ? "" : f })}>{f[0].toUpperCase() + f.slice(1)}</button>)}
          </div>
          <div className="grid4">
            <select aria-label="Check" value={filter.check} onChange={(e) => setFilter({ ...filter, check: e.target.value })}><option value="">All checks</option>{(data?.check_refs || []).map((c) => <option key={c}>{c}</option>)}</select>
            <select aria-label="Severity" value={filter.severity} onChange={(e) => setFilter({ ...filter, severity: e.target.value })}><option value="">All severities</option>{["High", "Medium", "Low"].map((c) => <option key={c}>{c}</option>)}</select>
            <input aria-label="Entity or LAN" value={filter.q} onChange={(e) => setFilter({ ...filter, q: e.target.value })} placeholder="Entity or LAN contains" />
          </div>
          {data && (
            <div className="between small">
              <label className="check small"><input type="checkbox" checked={allOn} onChange={(e) => setSel(e.target.checked ? Object.fromEntries(data.rows.map((r) => [key(r), true])) : {})} />Select all shown</label>
              <span className="muted">{data.matching > data.rows.length ? `Showing the first ${count(data.rows.length)} of ${count(data.matching)}` : `${count(data.matching)} matching`}</span>
            </div>
          )}
          <div className="stack list">
            {(data?.rows || []).map((r) => (
              <div key={key(r)} className={"row" + (focus && key(focus) === key(r) ? " sel" : "")}>
                <input type="checkbox" aria-label={"Select " + r.entity_id} checked={!!sel[key(r)]} onChange={(e) => setSel({ ...sel, [key(r)]: e.target.checked })} />
                <button className="grow left plain" onClick={() => setFocus(r)}>
                  <b>{r.entity_id}</b> <span className="muted small">{r.check_ref}</span><br /><span className="muted">{r.title}</span>
                </button>
                <span className="num-r">{money(r.amount_at_risk)}</span>
                <Badge tone={SEV[r.severity]}>{r.severity}</Badge>
                <Badge tone={r.status === "Open" ? "orange" : "lime"}>{r.status === "Open" ? "Open" : "Closed"}</Badge>
              </div>
            ))}
          </div>
        </Card>
        <section className="card dark grow1">
          {focus ? (
            <>
              <div className="muted-d">Selected exception</div>
              <div className="big-d">{focus.entity_id}</div>
              <div className="muted-d">{focus.check_ref} · {focus.title}</div>
              <dl className="facts">
                <dt>Severity</dt><dd>{focus.severity}</dd>
                <dt>Amount at risk</dt><dd>{money(focus.amount_at_risk)}</dd>
                {focus.expected !== null && <><dt>Expected</dt><dd>{focus.expected}</dd></>}
                {focus.actual !== null && <><dt>Actual</dt><dd>{focus.actual}</dd></>}
                {focus.difference !== null && <><dt>Difference</dt><dd>{money(focus.difference)}</dd></>}
                <dt>As on</dt><dd>{focus.as_on_date || "-"}</dd>
                <dt>Disposition</dt><dd>{focus.status}{focus.reviewer ? ` by ${focus.reviewer}` : ""}{focus.comment ? `: ${focus.comment}` : ""}</dd>
              </dl>
              {focus.details && <details><summary className="muted-d">Details</summary><pre className="small">{JSON.stringify(JSON.parse(focus.details), null, 2)}</pre></details>}
              {lan?.profile && <details><summary className="muted-d">Loan {focus.lan}: {lan.profile.product_code} · {money(lan.profile.disbursed_amount)} · {lan.history.length} tapes</summary>
                <pre className="small">{JSON.stringify(lan.profile, null, 2)}</pre>
                {lan.history.map((h) => <div key={h.tape} className="small">{h.tape}: POS {money(h.outstanding_principal)} · DPD {h.dpd ?? "-"} · {h.stage || ""}</div>)}
              </details>}
            </>
          ) : <div className="muted-d">No exception selected.</div>}
          <hr />
          <b>Disposition for {targets.length > 1 ? plural(targets.length, "selected exception") : "this exception"}</b>
          <Field id="st" label="Disposition">
            <select id="st" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              {(state?.dispositions || []).filter((d) => d !== "Open").concat(["Open"]).map((d) => <option key={d}>{d}</option>)}
            </select>
          </Field>
          <Field id="ini" label="Reviewer initials"><input id="ini" value={form.reviewer} onChange={(e) => setForm({ ...form, reviewer: e.target.value })} placeholder="e.g. SR" /></Field>
          <Field id="cm" label="Comment"><input id="cm" value={form.comment} onChange={(e) => setForm({ ...form, comment: e.target.value })} placeholder="Reason for the disposition" /></Field>
          <Btn kind="lime" disabled={!targets.length || !form.reviewer.trim()} onClick={save}>Save disposition</Btn>
          <Msg tone={msg[0]}>{msg[1]}</Msg>
        </section>
      </div>
    </>
  );
}
