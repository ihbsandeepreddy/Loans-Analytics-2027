import React, { useEffect, useState } from "react";
import { Header, Card, Btn, Badge, Field, Msg, NeedEngagement, NeedRun, plural } from "../ui.jsx";
import { api, money, count } from "../api.js";

const SEV = { High: "red", Medium: "orange", Low: "gray" };
const CARD = ["#3d5afe", "#ff7a3d", "#ff6fa8", "#ffc93c", "#8b6cf0", "#22b07d"];
const brief = (t) => { const s = String(t || "").replace(/\s+/g, " ").trim(); const i = s.indexOf(". "); const f = i > 0 && i < 140 ? s.slice(0, i + 1) : s; return f.length > 120 ? f.slice(0, 117) + "…" : f; };
const key = (r) => r.check_ref + "|" + r.entity_id;
const ACRONYMS = /\b(lan|emi|roi|dpd|pos|ead|npa|pan|gst|ifsc|cif|ltv|foir|eir|ecl|pd|lgd|kyc|nach|tds|id)\b/g;
const label = (k) => k.replace(/_/g, " ").replace(/\bpct\b/, "%").replace(ACRONYMS, (m) => m.toUpperCase()).replace(/^./, (c) => c.toUpperCase());
const MONEYISH = /amount|outstanding|principal|balance|pos|emi|fee|charges|value|limit|income|interest|sanction|disbursed/i;
// A value shown to a reviewer: money with ₹ and Indian grouping, dates and text as they are.
const show = (k, v) => {
  if (v === null || v === undefined || v === "") return "-";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  const n = typeof v === "number" ? v : /^-?\d+(\.\d+)?$/.test(String(v)) ? Number(v) : NaN;
  if (Number.isFinite(n)) return MONEYISH.test(k) ? money(n) : n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  return typeof v === "object" ? JSON.stringify(v) : String(v);
};
const Facts = ({ obj }) => (
  <dl className="facts small">{Object.entries(obj).map(([k, v]) => <React.Fragment key={k}><dt>{label(k)}</dt><dd>{show(k, v)}</dd></React.Fragment>)}</dl>
);
const parse = (s) => { try { return JSON.parse(s); } catch { return null; } };

export default function Exceptions({ go, engagement, runId, overview, refresh, state, exCheck, setExCheck }) {
  const [filter, setFilterRaw] = useState({ status: "open", check: exCheck || "", severity: "", q: "" });
  const setFilter = (f) => { setFilterRaw(f); if (setExCheck && f.check !== exCheck) setExCheck(f.check); };
  useEffect(() => { if (exCheck !== undefined && exCheck !== filter.check) setFilterRaw((f) => ({ ...f, check: exCheck })); }, [exCheck]);
  const [data, setData] = useState(null);
  const [sel, setSel] = useState({});
  const [focus, setFocus] = useState(null);
  const [form, setForm] = useState({ status: "Explained, no misstatement", reviewer: "", comment: "" });
  const [msg, setMsg] = useState(["", ""]);
  const [lan, setLan] = useState(null);
  const [checks, setChecks] = useState(null);
  const [sort, setSort] = useState("open");
  useEffect(() => { if (engagement && runId) api.checks(engagement, runId).then((d) => setChecks(d.checks || [])).catch(() => setChecks([])); }, [engagement, runId, overview]);
  const load = () => api.exceptions(engagement, runId, filter).then((d) => { setData(d); setFocus((f) => d.rows.find((r) => f && key(r) === key(f)) || d.rows[0] || null); }).catch((e) => setMsg(["err", e.message]));
  useEffect(() => { if (engagement && runId) { const t = setTimeout(load, 200); return () => clearTimeout(t); } }, [engagement, runId, filter]);
  useEffect(() => {
    setLan(null);
    if (focus?.lan) api.lan(engagement, focus.lan).then(setLan).catch(() => setLan(null));
  }, [focus?.lan]);
  if (!engagement) return <><Header eyebrow="Step 8" title="Exceptions review" /><NeedEngagement go={go} /></>;
  if (!runId) return <><Header eyebrow="Step 8" title="Exceptions review" /><NeedRun go={go} /></>;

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
      <Header eyebrow="Step 8" title="Exceptions review">
        {data && <span className="muted">{count(data.counts.open)} open of {count(data.counts.total)}</span>}
      </Header>
      {data && data.counts.total === 0 && <Card><b>This run has no exceptions.</b></Card>}
      {data && data.counts.total > 0 && (() => {
        const total = data.counts.total, open = data.counts.open, done = total - open;
        const all = (checks || []).filter((c) => Number(c.exceptions) > 0);
        const highOpen = all.reduce((s, c) => s + Math.min(Number(c.high) || 0, Number(c.open) || 0), 0);
        const shown = [...(sort === "high" ? all.filter((c) => Number(c.high) > 0) : all)].sort((a, b) => sort === "high" ? b.high - a.high : sort === "all" ? 0 : b.open - a.open).slice(0, sort === "all" ? 60 : 6);
        const next = () => { setFilter({ ...filter, status: "open" }); document.querySelector(".list .row")?.scrollIntoView({ behavior: "smooth", block: "center" }); };
        return (
          <>
            <div className="hero ex-banner">
              <svg viewBox="0 0 24 24" width="38" height="38" aria-hidden="true"><path d="M12 3 22 20H2Z" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinejoin="round" /></svg>
              <div className="grow">
                <div className="label">Step 8 · Review exceptions</div>
                <div className="hero-title" style={{ margin: "2px 0 8px" }}>{count(open)} of {count(total)} exceptions still need a disposition</div>
                <div className="bar" style={{ maxWidth: 460 }}><div style={{ width: (total ? (done * 100) / total : 0) + "%" }} /></div>
              </div>
              {open > 0 && <Btn onClick={next}>Next open exception</Btn>}
            </div>
            <div className="grid3">
              <div className="stat"><div className="stat-label">Exceptions</div><div className="stat-value">{count(total)}</div><div className="stat-sub">from {plural(all.length, "check")} in this run</div></div>
              <div className="stat"><div className="stat-label">Disposed</div><div className="stat-value">{count(done)}</div><div className="stat-sub">{total ? Math.round((done * 100) / total) : 0}% done</div></div>
              <div className={"stat" + (highOpen ? " orange" : " lime")}><div className="stat-label">High risk, open</div><div className="stat-value">{count(highOpen)}</div><div className="stat-sub">{highOpen ? "clear these before sign-off" : "none left open"}</div></div>
            </div>
            <div className="between">
              <h2 className="sec-title">Checks <span className="pill">{shown.length} of {all.length}</span></h2>
              <div className="chips" role="group" aria-label="Order checks">{[["open", "Most open"], ["high", "High risk"], ["all", "All"]].map(([id, l]) => <button key={id} className={"chip" + (sort === id ? " on" : "")} aria-pressed={sort === id} onClick={() => setSort(id)}>{l}</button>)}</div>
            </div>
            <div className="grid3 check-cards">
              {shown.map((c, i) => {
                const ex = Number(c.exceptions) || 0, op = Number(c.open) || 0;
                const sev = Number(c.high) > 0 ? "High" : c.severity || "Medium";
                return (
                  <button key={c.ref} className={"ccard" + (filter.check === c.ref ? " on" : "")} onClick={() => setFilter({ ...filter, check: filter.check === c.ref ? "" : c.ref })} aria-pressed={filter.check === c.ref}>
                    <div className="ccard-top" style={{ background: CARD[i % CARD.length] }}><span className="tag">{c.ref}</span><span className="ccard-n">{count(ex)}</span></div>
                    <div className="ccard-body">
                      <h3>{c.title}</h3>
                      <p className="muted small">{brief(c.procedure) || c.group}</p>
                      <div className="bar"><div style={{ width: (ex ? ((ex - op) * 100) / ex : 0) + "%" }} /></div>
                      <div className="between"><span className="num-r small muted">{count(ex - op)} of {count(ex)} disposed</span><Badge tone={SEV[sev] || "gray"}>{sev}</Badge></div>
                    </div>
                  </button>
                );
              })}
            </div>
            <h2 className="sec-title">Open exceptions <span className="pill">{count(open)}</span></h2>
          </>
        );
      })()}
      <div className="split">
        <Card className="grow2">
          <div className="chips" role="group" aria-label="Filter">
            {["all", "open", "closed"].map((f) => <button key={f} className={"chip" + (filter.status === f || (f === "all" && !filter.status) ? " dark" : "")} aria-pressed={filter.status === f} onClick={() => setFilter({ ...filter, status: f === "all" ? "" : f })}>{f[0].toUpperCase() + f.slice(1)}</button>)}
          </div>
          <div className="grid4">
            <select aria-label="Check" value={filter.check} onChange={(e) => setFilter({ ...filter, check: e.target.value })}><option value="">All checks</option>{[...new Set([...(data?.check_refs || []), ...(filter.check ? [filter.check] : [])])].map((c) => <option key={c}>{c}</option>)}</select>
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
                {focus.expected !== null && <><dt>Expected</dt><dd>{show("amount", focus.expected)}</dd></>}
                {focus.actual !== null && <><dt>Actual</dt><dd>{show("amount", focus.actual)}</dd></>}
                {focus.difference !== null && <><dt>Difference</dt><dd>{money(focus.difference)}</dd></>}
                <dt>As on</dt><dd>{focus.as_on_date || "-"}</dd>
                <dt>Disposition</dt><dd>{focus.status}{focus.reviewer ? ` by ${focus.reviewer}` : ""}{focus.comment ? `: ${focus.comment}` : ""}</dd>
              </dl>
              {(() => {
                const d = focus.details ? parse(focus.details) : null;
                if (!d) return null;
                const { reason, ...rest } = d;
                return (
                  <>
                    {reason && <div className="reason">{String(reason)[0].toUpperCase() + String(reason).slice(1)}</div>}
                    {Object.keys(rest).length > 0 && <details open><summary className="muted-d">What the check found</summary><Facts obj={rest} /></details>}
                  </>
                );
              })()}
              {focus.source_report && <div className="muted-d small">Source: {focus.source_report.replace(/_/g, " ")}{focus.source_row_no ? `, row ${focus.source_row_no}` : ""}</div>}
              {lan?.profile && <details><summary className="muted-d">Loan {focus.lan}: {lan.profile.product_code} · {money(lan.profile.disbursed_amount)} · {lan.history.length} tape{lan.history.length === 1 ? "" : "s"}</summary>
                <Facts obj={lan.profile} />
                {lan.history.length > 0 && <table className="mini"><thead><tr><th>Tape</th><th className="r">POS</th><th className="r">DPD</th><th>Stage</th></tr></thead>
                  <tbody>{lan.history.map((h) => <tr key={h.tape}><td>{h.tape}</td><td className="r">{money(h.outstanding_principal)}</td><td className="r">{h.dpd ?? "-"}</td><td>{h.stage || "-"}</td></tr>)}</tbody></table>}
                {lan.history.length === 0 && <p className="muted-d small">Not on any EAD tape (for example a closed loan).</p>}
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
