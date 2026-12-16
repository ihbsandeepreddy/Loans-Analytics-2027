import React, { useEffect, useMemo, useState } from "react";
import { Header, Card, Btn, Badge, Field, Msg, Stat, NeedEngagement, NeedRun, plural } from "../ui.jsx";
import { api, count, crore, money } from "../api.js";
import { short } from "../charts.jsx";

const TABS = [["signoff", "Sign-off"], ["notes", "Review notes"], ["obs", "Draft observations"], ["sched", "RBI and Ind AS schedules"], ["trail", "Audit trail"]];
const PRI = { High: "red", Medium: "orange", Low: "gray" };
const when = (t) => (t ? String(t).slice(0, 16).replace("T", " ") : "");
const who = (x) => (x ? `${x.name} · ${when(x.at)}${x.stale ? " (earlier run)" : ""}` : "");

export default function Review({ go, engagement, runId }) {
  const [tab, setTab] = useState("signoff");
  const [data, setData] = useState(null);
  const [obs, setObs] = useState(null);
  const [sched, setSched] = useState(null);
  const [msg, setMsg] = useState(["", ""]);
  const [name, setName] = useState(() => localStorage.getItem("lekha.reviewer") || "");
  const [sel, setSel] = useState({});
  const [q, setQ] = useState("");
  const [only, setOnly] = useState("");
  const [note, setNote] = useState({ ref: "", text: "" });
  const [reply, setReply] = useState({});
  const load = () => api.review(engagement, runId).then(setData).catch((e) => setMsg(["err", e.message]));
  useEffect(() => { if (engagement && runId) { load(); setObs(null); } }, [engagement, runId]);
  useEffect(() => { if (tab === "obs" && !obs && runId) api.observations(engagement, runId).then(setObs).catch((e) => setMsg(["err", e.message])); }, [tab, obs, runId]);
  useEffect(() => { if (tab === "sched" && !sched && engagement) api.schedules(engagement).then(setSched).catch((e) => setMsg(["err", e.message])); }, [tab, sched, engagement]);
  useEffect(() => { localStorage.setItem("lekha.reviewer", name); }, [name]);
  const rows = useMemo(() => {
    const t = q.toLowerCase();
    return (data?.checks || []).filter((c) => c.status !== "Not started"
      && (!t || c.ref.toLowerCase().includes(t) || c.title.toLowerCase().includes(t))
      && (!only || (only === "unprepared" && !(c.preparer && !c.preparer.stale)) || (only === "unreviewed" && c.preparer && !(c.reviewer && !c.reviewer.stale)) || (only === "notes" && c.open_notes > 0)));
  }, [data, q, only]);
  if (!engagement) return <><Header eyebrow="Step 10" title="Review and sign-off" /><NeedEngagement go={go} /></>;
  if (!runId) return <><Header eyebrow="Step 10" title="Review and sign-off" /><NeedRun go={go} /></>;
  const refs = Object.keys(sel).filter((k) => sel[k]);
  const act = async (p, ok) => {
    setMsg(["", ""]);
    try {
      const r = await p;
      const refused = Object.entries(r?.refused || {});
      setMsg(refused.length ? ["err", `${ok(r)} Not signed: ${refused.slice(0, 6).map(([k, v]) => `${k} (${v})`).join("; ")}${refused.length > 6 ? ` and ${refused.length - 6} more` : ""}.`] : ["ok", ok(r)]);
      setSel({}); load();
    } catch (e) { setMsg(["err", e.message]); }
  };
  const sign = (role, withdraw = false) => act(api.reviewSign(engagement, { refs, role, name, run_id: runId, withdraw }),
    (r) => withdraw ? `Withdrew the ${role} sign-off on ${plural((r.unsigned || refs).length, "analytic")}.` : `Signed ${plural(r.signed.length, "analytic")} as ${role}.`);
  const s = data?.summary;
  const m = data?.materiality;
  return (
    <>
      <Header eyebrow="Step 10" title="Review and sign-off">
        Preparer and reviewer sign-off on each analytic (SA 220, SA 230), review notes, the draft limited-review observations and the engagement's audit trail.
      </Header>
      {s && (
        <div className="grid4 stats">
          <Stat label="Analytics run" value={count(s.analytics)} />
          <Stat tone="lime" label="Prepared" value={count(s.prepared)} sub={`${Math.round((s.prepared * 100) / Math.max(s.analytics, 1))}% signed by the preparer`} />
          <Stat tone="dark" label="Reviewed" value={count(s.reviewed)} sub={`${Math.round((s.reviewed * 100) / Math.max(s.analytics, 1))}% signed by the reviewer`} />
          <Stat tone={s.open_notes ? "orange" : "white"} label="Open review notes" value={count(s.open_notes)} />
          {m && <Stat label="Performance materiality" value={crore(m.performance)} sub={`${money(m.performance)} · overall ${crore(m.overall)} · trivial ${short(m.trivial)}`} />}
        </div>
      )}
      <div className="chips" role="tablist">
        {TABS.map(([id, label]) => <button key={id} role="tab" aria-selected={tab === id} className={"chip" + (tab === id ? " dark" : "")} onClick={() => setTab(id)}>{label}</button>)}
      </div>
      <Msg tone={msg[0]}>{msg[1]}</Msg>
      {tab === "signoff" && (
        <Card>
          <div className="grid4">
            <Field id="rv-name" label="Your name or initials"><input id="rv-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. SR" /></Field>
            <Field id="rv-q" label="Find"><input id="rv-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ref or analytic" /></Field>
            <Field id="rv-only" label="Show">
              <select id="rv-only" value={only} onChange={(e) => setOnly(e.target.value)}>
                <option value="">All analytics</option><option value="unprepared">Not yet prepared</option><option value="unreviewed">Prepared, not reviewed</option><option value="notes">With open notes</option>
              </select>
            </Field>
          </div>
          <div className="between small">
            <label className="check small"><input type="checkbox" checked={rows.length > 0 && rows.every((r) => sel[r.ref])} onChange={(e) => setSel(e.target.checked ? Object.fromEntries(rows.map((r) => [r.ref, true])) : {})} />Select all shown ({count(rows.length)})</label>
            <span>
              <Btn kind="lime" disabled={!refs.length || !name.trim()} onClick={() => sign("preparer")}>Sign as preparer</Btn>{" "}
              <Btn kind="dark" disabled={!refs.length || !name.trim()} onClick={() => sign("reviewer")}>Sign as reviewer</Btn>{" "}
              <Btn kind="ghost" disabled={!refs.length || !name.trim()} onClick={() => sign("reviewer", true)}>Withdraw review</Btn>{" "}
              <Btn kind="ghost" disabled={!refs.length || !name.trim()} onClick={() => sign("preparer", true)}>Withdraw preparation</Btn>
            </span>
          </div>
          <p className="muted small">The reviewer must be a different person from the preparer, and an analytic with an open review note cannot be signed off as reviewed. A sign-off given on an earlier run shows as "earlier run" and needs signing again.</p>
          <table className="mini wide">
            <thead><tr><th /><th>Ref</th><th>Analytic</th><th>Status</th><th className="r">High</th><th className="r">Open</th><th>Prepared</th><th>Reviewed</th><th className="r">Notes</th></tr></thead>
            <tbody>{rows.map((c) => (
              <tr key={c.ref}>
                <td><input type="checkbox" aria-label={"Select " + c.ref} checked={!!sel[c.ref]} onChange={(e) => setSel({ ...sel, [c.ref]: e.target.checked })} /></td>
                <td className="nw"><b>{c.ref}</b></td><td>{c.title}</td><td><Badge tone={/no exceptions/i.test(c.status) ? "lime" : /exceptions/i.test(c.status) ? "orange" : "gray"}>{c.status}</Badge></td>
                <td className="r">{c.high || ""}</td><td className="r">{c.open || ""}</td>
                <td className="small">{c.preparer ? <Badge tone={c.preparer.stale ? "orange" : "lime"}>{who(c.preparer)}</Badge> : ""}</td>
                <td className="small">{c.reviewer ? <Badge tone={c.reviewer.stale ? "orange" : "lime"}>{who(c.reviewer)}</Badge> : ""}</td>
                <td className="r">{c.open_notes ? <button className="plain" onClick={() => { setTab("notes"); }}><Badge tone="orange">{c.open_notes}</Badge></button> : ""}</td>
              </tr>))}</tbody>
          </table>
        </Card>
      )}
      {tab === "notes" && (
        <div className="split">
          <Card className="grow2">
            {(data?.notes || []).length === 0 && <p className="muted">No review notes yet.</p>}
            <div className="stack list">
              {(data?.notes || []).slice().reverse().map((n) => (
                <div key={n.id} className="row" style={{ alignItems: "flex-start" }}>
                  <div className="grow">
                    <b>{n.ref || "General"}</b> <Badge tone={n.status === "open" ? "orange" : "lime"}>{n.status === "open" ? "Open" : "Cleared"}</Badge>
                    <div>{n.text}</div>
                    <div className="muted small">Raised by {n.raised_by} · {when(n.raised_at)}</div>
                    {n.response && <div className="small"><b>Response:</b> {n.response}{n.responded_by ? ` (${n.responded_by})` : ""}</div>}
                    {n.cleared_at && <div className="muted small">Cleared by {n.cleared_by} · {when(n.cleared_at)}</div>}
                    {n.status === "open" && (
                      <div className="between small">
                        <input aria-label="Response" value={reply[n.id] || ""} onChange={(e) => setReply({ ...reply, [n.id]: e.target.value })} placeholder="Preparer's response" />
                        <span>
                          <Btn kind="ghost" disabled={!name.trim() || !(reply[n.id] || "").trim()} onClick={() => act(api.reviewNote(engagement, { action: "respond", id: n.id, response: reply[n.id], name }), () => "Response saved.")}>Respond</Btn>{" "}
                          <Btn kind="lime" disabled={!name.trim()} onClick={() => act(api.reviewNote(engagement, { action: "clear", id: n.id, response: reply[n.id] || null, name }), () => "Note cleared.")}>Clear</Btn>
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Card>
          <section className="card dark grow1">
            <b>Raise a review note</b>
            <Field id="nt-name" label="Your name or initials"><input id="nt-name" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field id="nt-ref" label="Analytic (blank for a general note)">
              <select id="nt-ref" value={note.ref} onChange={(e) => setNote({ ...note, ref: e.target.value })}>
                <option value="">General</option>{(data?.checks || []).map((c) => <option key={c.ref} value={c.ref}>{c.ref} · {c.title}</option>)}
              </select>
            </Field>
            <Field id="nt-text" label="Note"><textarea id="nt-text" rows={4} value={note.text} onChange={(e) => setNote({ ...note, text: e.target.value })} placeholder="What the preparer should do or explain" /></Field>
            <Btn kind="lime" disabled={!name.trim() || !note.text.trim()} onClick={() => act(api.reviewNote(engagement, { action: "raise", ref: note.ref || null, text: note.text, name, run_id: runId }), () => { setNote({ ref: note.ref, text: "" }); return "Review note raised."; })}>Raise note</Btn>
          </section>
        </div>
      )}
      {tab === "obs" && (
        <Card>
          {!obs ? <div className="skeleton" style={{ height: 200 }} /> : (
            <>
              <p className="muted small">
                {plural(obs.observations.length, "draft observation")} from the exceptions still open or confirmed after review, ranked against performance materiality of {money(obs.materiality.performance)} ({obs.materiality.benchmark_label}). Fraud, control and regulatory findings rank High whatever the amount. These are drafts: edit them in the workbook's Draft observations sheet before use. Set materiality on <button className="plain link" onClick={() => go("settings")}>Analytics settings</button>.
              </p>
              <div className="stack">
                {obs.observations.map((o) => (
                  <details key={o.ref} className="obs">
                    <summary><b>{o.no}. {o.title}</b> <span className="muted small">{o.ref} · {o.area}</span> <Badge tone={PRI[o.priority]}>{o.priority}</Badge> {o.above_performance_materiality && <Badge tone="red">Above PM</Badge>} <span className="num-r">{money(o.amount_at_risk)}</span></summary>
                    <dl className="facts">
                      <dt>Criteria</dt><dd>{o.criteria}</dd>
                      <dt>Condition</dt><dd>{o.condition}</dd>
                      {o.examples?.length > 0 && <><dt>Examples</dt><dd>{o.examples.map((x) => <div key={x}>{x}</div>)}</dd></>}
                      <dt>Effect</dt><dd>{o.effect}</dd>
                      <dt>Recommendation</dt><dd>{o.recommendation}</dd>
                    </dl>
                  </details>
                ))}
              </div>
            </>
          )}
        </Card>
      )}
      {tab === "sched" && (!sched ? <div className="skeleton" style={{ height: 240 }} /> : <Schedules d={sched} />)}
      {tab === "trail" && (
        <Card>
          <p className="muted small">Every run, export, settings change, configuration import, disposition, sign-off and review note is recorded here and cannot be edited from the app. Showing the latest {count((data?.trail || []).length)} of {count(data?.trail_total || 0)}.</p>
          <table className="mini wide">
            <thead><tr><th>When (UTC)</th><th>Event</th><th>By</th><th>Details</th><th>Windows user</th></tr></thead>
            <tbody>{(data?.trail || []).map((ev) => {
              const { id, at, event, name: n, os_user, ...rest } = ev;
              return <tr key={id}><td className="small">{when(at)}</td><td>{String(event).replace(/_/g, " ")}</td><td>{n || ""}</td>
                <td className="small">{Object.entries(rest).filter(([, v]) => v !== null && v !== "").map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join("; ").slice(0, 300)}</td><td className="small">{os_user}</td></tr>;
            })}</tbody>
          </table>
        </Card>
      )}
    </>
  );
}

const pct = (v) => (v === null || v === undefined ? "-" : Number(v).toFixed(2) + "%");
const Table = ({ head, rows, total }) => (
  <table className="mini wide">
    <thead><tr>{head.map((h, i) => <th key={i} className={i ? "r" : ""}>{h}</th>)}</tr></thead>
    <tbody>
      {rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={j ? "r" : ""}>{c}</td>)}</tr>)}
      {total && <tr className="tot">{total.map((c, j) => <td key={j} className={j ? "r" : ""}><b>{c}</b></td>)}</tr>}
    </tbody>
  </table>
);

function Schedules({ d }) {
  const r = d.iracp;
  const t = r.total;
  const m = d.npa;
  const sm = d.stages;
  const x = d.disclosures;
  const sum = (a) => a.reduce((p, c) => p + Number(c || 0), 0);
  return (
    <div className="stack">
      <div className="grid4 stats">
        <Stat tone={r.impairment_reserve > 0 ? "orange" : "lime"} label="Impairment reserve required" value={money(r.impairment_reserve)} sub="IRACP above Ind AS 109, in aggregate" />
        <Stat label="Gross NPA" value={pct(r.gnpa_pct)} sub={money(r.gnpa) + " recomputed from DPD"} />
        <Stat label="Net NPA" value={pct(r.nnpa_pct)} sub={"Provision cover " + pct(r.pcr_pct)} />
        <Stat tone={r.flag_mismatch.loans ? "orange" : "white"} label="NPA flag differs from client" value={count(r.flag_mismatch.loans)} sub={`${count(r.npa_not_stage3.loans)} NPAs not in Stage 3`} />
      </div>
      <Card>
        <h2>IRACP provisions vs Ind AS 109 allowance at {r.tape}</h2>
        <p className="sub">The RBI format for NBFCs on Ind AS (circular of 13 March 2020). The RBI class is recomputed from DPD at borrower level.</p>
        <Table head={["RBI class", "Ind AS stage", "Loans", "Gross carrying amount", "Ind AS 109 allowance", "Net carrying amount", "IRACP provision", "Difference"]}
          rows={r.rows.map((y) => [y.rbi_class, y.stage, count(y.loans), money(y.gross), money(y.ecl), money(y.net), money(y.iracp), money(y.difference)])}
          total={["Total", "", count(t.loans), money(t.gross), money(t.ecl), money(t.net), money(t.iracp), money(t.difference)]} />
      </Card>
      {m && (
        <Card>
          <h2>Movement of gross NPAs, {m.opening_tape} to {m.closing_tape}</h2>
          <Table head={["Particulars", "Amount", "Loans"]} rows={[
            ["Opening gross NPA", money(m.opening), ""],
            ["Add: additions", money(m.additions), count(m.additions_n)],
            ["Less: upgradations", money(m.upgrades), count(m.upgrades_n)],
            ["Less: recoveries on continuing NPAs", money(m.recoveries), ""],
            ["Less: write-offs", money(m.write_offs), count(m.write_offs_n)],
            ["Less: assigned or sold", money(m.sold), ""],
            ["Less: closed or settled", money(m.closed), ""],
          ]} total={["Closing gross NPA", money(m.closing), ""]} />
          <Table head={["Ratio", "Opening", "Closing"]} rows={[
            ["Gross NPA %", pct(m.opening_gnpa_pct), pct(m.closing_gnpa_pct)],
            ["Net NPA %", pct(m.opening_nnpa_pct), pct(m.closing_nnpa_pct)],
            ["Provision coverage %", pct(m.opening_pcr_pct), pct(m.closing_pcr_pct)],
          ]} />
        </Card>
      )}
      {sm && ["gross", "ecl"].map((k) => (
        <Card key={k}>
          <h2>Ind AS 107: movement in {k === "gross" ? "gross carrying amount" : "loss allowance"} by stage</h2>
          <Table head={["Particulars", "Stage 1", "Stage 2", "Stage 3", "Total"]}
            rows={sm.lines.slice(0, -1).map((ln) => [ln, ...sm[k][ln].map(money), money(sum(sm[k][ln]))])}
            total={["Closing balance", ...sm[k]["Closing balance"].map(money), money(sum(sm[k]["Closing balance"]))]} />
        </Card>
      ))}
      <Card>
        <h2>Schedule III and RBI disclosures at {x.tape}</h2>
        <Table head={["Loans", "Count", "Gross", "ECL", "% of gross"]} rows={x.security.map((y) => [y.kind, count(y.loans), money(y.gross), money(y.ecl), pct(y.share_pct)])} />
        <Table head={["Concentration", "Amount", "%"]} rows={[
          ["Twenty largest borrowers (% of advances)", money(x.top20_total), pct(x.top20_pct)],
          ["Top four NPA accounts (% of gross NPA)", money(x.top4_total), pct(x.top4_pct_of_gnpa)],
        ]} />
        <Table head={["Product", "Loans", "Gross", "% of total", "Gross NPA", "GNPA %", "ECL"]} rows={x.product.map((y) => [y.product, count(y.loans), money(y.gross), pct(y.share_pct), money(y.gnpa), pct(y.gnpa_pct), money(y.ecl)])} />
      </Card>
    </div>
  );
}
