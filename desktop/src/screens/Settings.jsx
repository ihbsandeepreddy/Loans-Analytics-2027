import React, { useEffect, useMemo, useState } from "react";
import { Header, Card, Btn, Badge, Field, Msg, NeedEngagement } from "../ui.jsx";
import { api, count } from "../api.js";

const MODES = [["tape", "Each tape"], ["month", "Monthly"], ["quarter", "Quarterly (FY)"], ["half_year", "Half-yearly (FY)"], ["year", "Financial year"], ["custom", "Custom"]];
const clone = (o) => JSON.parse(JSON.stringify(o));
const isStructured = (p) => ["table", "list", "regex", "time range", "column", "date list"].includes(p.unit) || (p.default !== null && typeof p.default === "object");
const show = (v) => (v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v));

function parse(p, text) {
  const t = text.trim();
  if (t === "") return null;
  if (isStructured(p) || t.startsWith("[") || t.startsWith("{")) {
    try { return JSON.parse(t); } catch { return t; }
  }
  const num = Number(t.replace(/,/g, ""));
  return Number.isFinite(num) ? num : t;
}

export default function Settings({ go, engagement, refresh }) {
  const [data, setData] = useState(null);
  const [s, setS] = useState(null);
  const [text, setText] = useState({}); // parameter name -> typed text
  const [q, setQ] = useState("");
  const [only, setOnly] = useState(false);
  const [msg, setMsg] = useState(["", ""]);
  const [busy, setBusy] = useState(false);
  const [cfg, setCfg] = useState(null); // config export result or a file chosen to import
  const load = () => api.settings(engagement).then((d) => {
    setData(d); setS(clone(d.settings));
    setText(Object.fromEntries(d.parameters.map((p) => [p.name, show(p.value)])));
  }).catch((e) => setMsg(["err", e.message]));
  useEffect(() => { if (engagement) load(); }, [engagement]);
  const groups = useMemo(() => {
    if (!data) return [];
    const t = q.toLowerCase();
    return data.sections.map((sec) => ({
      ...sec,
      params: data.parameters.filter((p) => p.section === sec.id
        && (!only || (text[p.name] ?? "") !== "")
        && (!t || p.label.toLowerCase().includes(t) || p.name.includes(t) || p.used_by.some((u) => u.ref.toLowerCase().includes(t) || u.title.toLowerCase().includes(t)))),
    })).filter((g) => g.params.length);
  }, [data, q, only, text]);
  if (!engagement) return <><Header eyebrow="Step 6" title="Analytics settings" /><NeedEngagement go={go} /></>;
  if (!data || !s) return <><Header eyebrow="Step 6" title="Analytics settings" />{msg[1] ? <Msg tone="err">{msg[1]}</Msg> : <div className="skeleton" style={{ height: 300 }} />}</>;

  const set = (path, v) => setS((old) => { const o = clone(old); let cur = o; path.slice(0, -1).forEach((k) => (cur = cur[k])); cur[path[path.length - 1]] = v; return o; });
  const changed = Object.values(text).filter((v) => v !== "").length;
  const save = async () => {
    setBusy(true); setMsg(["", ""]);
    const params = {};
    data.parameters.forEach((p) => { const v = parse(p, text[p.name] ?? ""); if (v !== null) params[p.name] = v; });
    try {
      const d = await api.saveSettings(engagement, { ...s, params });
      setData(d); setS(clone(d.settings));
      setMsg(["ok", `Saved. ${Object.keys(params).length} parameter${Object.keys(params).length === 1 ? "" : "s"} differ from the defaults. The next run uses these values.`]);
      refresh();
    } catch (e) { setMsg(["err", e.message]); }
    setBusy(false);
  };
  const reset = () => { setText(Object.fromEntries(data.parameters.map((p) => [p.name, ""]))); setS(clone(data.defaults)); setMsg(["info", "Defaults restored on screen. Save to keep them."]); };
  const exportCfg = async () => {
    setMsg(["", ""]);
    try {
      const d = await api.exportConfig(engagement);
      setCfg({ exported: d });
      setMsg(["ok", `Configuration saved as ${d.file}. It holds these settings and the confirmed column mappings, never client data.`]);
    } catch (e) { setMsg(["err", e.message]); }
  };
  const pickCfg = async (file) => {
    if (!file) return;
    try {
      const doc = JSON.parse(await file.text());
      if (doc.format !== "lekha-config") throw new Error("not a Lekha configuration file");
      setCfg({ pending: doc, name: file.name, settings: true, mappings: true, review_dates: false });
    } catch (e) { setMsg(["err", `${file.name}: ${e.message.replace(/^JSON.parse: /, "")}`]); }
  };
  const importCfg = async () => {
    setBusy(true); setMsg(["", ""]);
    try {
      const d = await api.importConfig(engagement, cfg.pending, { settings: cfg.settings, mappings: cfg.mappings, review_dates: cfg.review_dates });
      setData(d); setS(clone(d.settings));
      setText(Object.fromEntries(d.parameters.map((p) => [p.name, show(p.value)])));
      const bits = [];
      if (d.settings) bits.push("settings applied");
      if (d.reports.length) bits.push(`mappings added for ${d.reports.join(", ")}`);
      if (d.rebuilt.length) bits.push(`loaded data rebuilt for ${d.rebuilt.join(", ")}`);
      if (d.skipped.length) bits.push(`skipped: ${d.skipped.join("; ")}`);
      setMsg(["ok", `Imported ${cfg.name}: ${bits.join("; ") || "nothing new to apply"}.`]);
      setCfg(null); refresh();
    } catch (e) { setMsg(["err", e.message]); }
    setBusy(false);
  };
  const preview = data.periods[s.periods.mode] || [];
  const custom = s.periods.custom || [];
  const tapes = data.tapes || [];

  return (
    <>
      <Header eyebrow="Step 6" title="Analytics settings">
        <Btn kind="ghost" onClick={reset}>Restore defaults</Btn>
        <Btn disabled={busy} onClick={save}>{busy ? "Saving…" : "Save settings"}</Btn>
        <Btn kind="lime" onClick={async () => { await save(); go("run"); }}>Save and run checks</Btn>
      </Header>
      <Msg tone={msg[0]}>{msg[1]}</Msg>
      <Card>
        <div className="between">
          <div>
            <h2>Configuration file</h2>
            <p className="sub" style={{ marginTop: 4 }}>Reuse this engagement's settings for the next quarter, another client or a colleague. The file holds the settings on this screen and the confirmed column mappings. It never holds client data, file names or the PII key.</p>
          </div>
          <div className="inline" style={{ flexShrink: 0 }}>
            <Btn kind="ghost" onClick={exportCfg}>Export configuration</Btn>
            <label className="btn ghost" style={{ cursor: "pointer" }}>Import configuration<input type="file" accept=".json,application/json" hidden onChange={(e) => { pickCfg(e.target.files[0]); e.target.value = ""; }} /></label>
          </div>
        </div>
        {cfg?.exported && (
          <div className="inline" style={{ marginTop: 10 }}>
            <Badge>{cfg.exported.file}</Badge>
            <Btn kind="ghost" onClick={() => api.openExport(engagement, cfg.exported.path, true)}>Show in folder</Btn>
          </div>
        )}
        {cfg?.pending && (
          <div className="stack" style={{ marginTop: 12 }}>
            <p className="small" style={{ margin: 0 }}><b>{cfg.name}</b>, exported from “{cfg.pending.exported_from}” on {String(cfg.pending.exported_at).slice(0, 10)}: {Object.keys(cfg.pending.settings?.params || {}).length} changed parameters, mappings for {Object.keys(cfg.pending.mappings || {}).length} report(s).</p>
            <label className="switch"><input type="checkbox" checked={cfg.settings} onChange={(e) => setCfg({ ...cfg, settings: e.target.checked })} />Analytics settings (parameters, periods, outputs, risk scoring)</label>
            <label className="switch"><input type="checkbox" checked={cfg.review_dates} disabled={!cfg.settings} onChange={(e) => setCfg({ ...cfg, review_dates: e.target.checked })} />Also take its review period and cut-off date (off keeps this engagement's dates)</label>
            <label className="switch"><input type="checkbox" checked={cfg.mappings} onChange={(e) => setCfg({ ...cfg, mappings: e.target.checked })} />Column mappings (reports already loaded are rebuilt with them)</label>
            <div className="inline"><Btn disabled={busy || (!cfg.settings && !cfg.mappings)} onClick={importCfg}>{busy ? "Importing…" : "Import into this engagement"}</Btn><Btn kind="ghost" onClick={() => setCfg(null)}>Cancel</Btn></div>
          </div>
        )}
      </Card>
      <div className="grid2">
        <Card>
          <h2>Review period and cut-off</h2>
          <p className="sub">The run covers this period. The cut-off date is the period end: cut-off and roll-forward analytics test around it. Blank uses the tapes loaded.</p>
          <div className="grid4">
            <Field id="ps" label="Period start"><input id="ps" type="date" value={s.review.period_start || ""} onChange={(e) => set(["review", "period_start"], e.target.value || null)} /></Field>
            <Field id="pe" label="Cut-off date (period end)"><input id="pe" type="date" value={s.review.period_end || ""} onChange={(e) => set(["review", "period_end"], e.target.value || null)} /></Field>
          </div>
          <p className="muted small" style={{ margin: 0 }}>{tapes.length ? `EAD tapes loaded: ${tapes[0]} to ${tapes[tapes.length - 1]} (${tapes.length})` : "No EAD tapes loaded yet."}</p>
        </Card>
        <Card>
          <h2>Outputs</h2>
          <p className="sub">Sizes of the workbook's customer risk profile and TOC/TOD sample.</p>
          <div className="grid4">
            <Field id="rc" label="High-risk customers to profile"><input id="rc" type="number" min="1" value={s.outputs.risk_customers} onChange={(e) => set(["outputs", "risk_customers"], e.target.value)} /></Field>
            <Field id="ss" label="TOC/TOD sample size (LANs)"><input id="ss" type="number" min="1" value={s.outputs.sample_size} onChange={(e) => set(["outputs", "sample_size"], e.target.value)} /></Field>
            <Field id="rows" label="Rows per Excel sheet (rest in CSV)"><input id="rows" type="number" min="1000" step="1000" value={s.outputs.excel_rows_per_sheet} onChange={(e) => set(["outputs", "excel_rows_per_sheet"], e.target.value)} /></Field>
          </div>
          <label className="switch"><input type="checkbox" checked={!!s.outputs.show_customer_names} onChange={(e) => set(["outputs", "show_customer_names"], e.target.checked)} />Show customer names in the workbook</label>
        </Card>
      </div>

      <div className="grid2">
        <Card>
          <h2>Materiality (SA 320)</h2>
          <p className="sub">Overall materiality is a % of the benchmark; performance materiality and the clearly-trivial threshold are % of overall. The draft observations are ranked against these. Gross loans with no amount uses the EAD principal at the cut-off.</p>
          <div className="grid4">
            <Field id="mb" label="Benchmark">
              <select id="mb" value={s.materiality?.benchmark || "gross_loans"} onChange={(e) => set(["materiality", "benchmark"], e.target.value)}>
                <option value="gross_loans">Gross loans</option><option value="total_assets">Total assets</option><option value="pbt">Profit before tax</option><option value="revenue">Total income</option><option value="custom">Other</option>
              </select>
            </Field>
            <Field id="ma" label="Benchmark amount (₹)"><input id="ma" type="number" min="0" value={s.materiality?.benchmark_amount ?? ""} placeholder={s.materiality?.benchmark === "gross_loans" ? "From the EAD" : "Required"} onChange={(e) => set(["materiality", "benchmark_amount"], e.target.value === "" ? null : e.target.value)} /></Field>
            <Field id="mo" label="Overall %"><input id="mo" type="number" step="0.05" value={s.materiality?.overall_pct ?? 1} onChange={(e) => set(["materiality", "overall_pct"], e.target.value)} /></Field>
            <Field id="mp" label="Performance % of overall"><input id="mp" type="number" step="5" value={s.materiality?.performance_pct ?? 75} onChange={(e) => set(["materiality", "performance_pct"], e.target.value)} /></Field>
            <Field id="mt" label="Clearly trivial % of overall"><input id="mt" type="number" step="1" value={s.materiality?.trivial_pct ?? 5} onChange={(e) => set(["materiality", "trivial_pct"], e.target.value)} /></Field>
          </div>
          <Field id="mr" label="Rationale"><input id="mr" value={s.materiality?.rationale || ""} onChange={(e) => set(["materiality", "rationale"], e.target.value)} placeholder="Why this benchmark and %, e.g. loan book is the key metric for users of an NBFC's results" /></Field>
          {data.materiality && <p className="muted small" style={{ margin: 0 }}>Saved values: overall ₹{Number(data.materiality.overall || 0).toLocaleString("en-IN")}, performance ₹{Number(data.materiality.performance || 0).toLocaleString("en-IN")}, clearly trivial ₹{Number(data.materiality.trivial || 0).toLocaleString("en-IN")}.</p>}
        </Card>
        <Card>
          <h2>Engagement team</h2>
          <p className="sub">Shown on the working papers and offered on sign-offs.</p>
          <div className="grid4">
            {[["firm", "Firm"], ["frn", "Firm registration no. (FRN)"], ["partner", "Engagement partner"], ["preparer", "Preparer"], ["reviewer", "Reviewer"]].map(([k, label]) => (
              <Field key={k} id={"tm-" + k} label={label}><input id={"tm-" + k} value={s.team?.[k] || ""} onChange={(e) => set(["team", k], e.target.value)} /></Field>
            ))}
          </div>
        </Card>
        <Card>
          <h2>RBI IRACP provisioning rates (%)</h2>
          <p className="sub">Used by the IRACP vs Ind AS 109 schedule to work out any Impairment Reserve. Doubtful rates apply to the secured portion; the unsecured portion takes the doubtful unsecured rate.</p>
          <div className="grid4">
            {[["standard_pct", "Standard"], ["substandard_pct", "Sub-standard"], ["d1_secured_pct", "Doubtful 1 (secured)"], ["d2_secured_pct", "Doubtful 2 (secured)"], ["d3_secured_pct", "Doubtful 3 (secured)"], ["doubtful_unsecured_pct", "Doubtful (unsecured)"], ["loss_pct", "Loss"]].map(([k, label]) => (
              <Field key={k} id={"ir-" + k} label={label}><input id={"ir-" + k} type="number" step="0.05" min="0" max="100" value={s.iracp?.[k] ?? ""} onChange={(e) => set(["iracp", k], e.target.value)} /></Field>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <div className="between"><div><h2>Review periods</h2><p className="sub" style={{ marginTop: 4 }}>How tapes are grouped. Period-on-period analytics (trend, roll-forward, staging movement) compare each period's closing tape with the previous period's, and the workbook's Trend analysis has one column per period.</p></div></div>
        <div className="chips">{MODES.map(([id, label]) => <button key={id} className={"chip" + (s.periods.mode === id ? " on" : "")} onClick={() => set(["periods", "mode"], id)}>{label}</button>)}</div>
        {s.periods.mode === "custom" && (
          <div className="stack">
            {custom.map((p, i) => (
              <div className="row" key={i}>
                <input aria-label="Period name" value={p.name} onChange={(e) => { const c = clone(custom); c[i].name = e.target.value; set(["periods", "custom"], c); }} style={{ width: 160 }} />
                <input aria-label="Start" type="date" value={p.start} onChange={(e) => { const c = clone(custom); c[i].start = e.target.value; set(["periods", "custom"], c); }} />
                <span className="muted">to</span>
                <input aria-label="End" type="date" value={p.end} onChange={(e) => { const c = clone(custom); c[i].end = e.target.value; set(["periods", "custom"], c); }} />
                <span className="grow" />
                <button className="chip" onClick={() => set(["periods", "custom"], custom.filter((_, j) => j !== i))}>Remove</button>
              </div>
            ))}
            <div className="inline">
              <Btn kind="ghost" className="btn ghost small" onClick={() => set(["periods", "custom"], [...custom, { name: `Period ${custom.length + 1}`, start: tapes[0] || "", end: tapes[tapes.length - 1] || "" }])}>+ Add a period</Btn>
              {tapes.length > 1 && <button className="chip" onClick={() => { const mid = tapes[Math.floor(tapes.length / 2) - 1]; set(["periods", "custom"], [{ name: "First half", start: tapes[0].slice(0, 8) + "01", end: mid }, { name: "Second half", start: mid, end: tapes[tapes.length - 1] }]); }}>Split the tapes in two</button>}
            </div>
          </div>
        )}
        {preview.length > 0 && (
          <div className="table-wrap"><table>
            <thead><tr><th>Period</th><th>From</th><th>To</th><th className="r">Tapes</th><th>Closing tape compared</th></tr></thead>
            <tbody>{preview.map((p) => <tr key={p.name}><td><b>{p.name}</b></td><td>{p.start}</td><td>{p.end}</td><td className="r">{p.tapes}</td><td>{p.closing_tape || <span className="muted">none in range</span>}</td></tr>)}</tbody>
          </table></div>
        )}
        {s.periods.mode === "custom" && <p className="muted small" style={{ margin: 0 }}>Save to see the preview of new custom periods.</p>}
      </Card>

      <Card>
        <div className="between">
          <div><h2>Analytics parameters</h2><p className="sub" style={{ marginTop: 4 }}>{data.parameters.length} values found across the analytics: limits, tolerances, ageing and thresholds that change from client to client. Blank keeps the default; a value here applies to every analytic that uses it.</p></div>
          <Badge tone={changed ? "violet" : "gray"}>{changed} changed</Badge>
        </div>
        <div className="grid4">
          <input type="search" aria-label="Search parameters" placeholder="Search a parameter or an analytic (e.g. cash, tenure, AC-05)" value={q} onChange={(e) => setQ(e.target.value)} />
          <label className="switch"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} />Only changed values</label>
        </div>
        {groups.map((g) => (
          <details key={g.id} open={!!q || only || ["materiality", "limits", "tenure", "ageing"].includes(g.id)}>
            <summary><b>{g.title}</b> <span className="muted small">· {g.params.length}</span></summary>
            <div className="table-wrap" style={{ marginTop: 8, maxHeight: "none" }}><table>
              <thead><tr><th style={{ width: "28%" }}>Parameter</th><th style={{ width: 90 }}>Unit</th><th style={{ width: 150 }}>Default</th><th style={{ width: 220 }}>Value for this client</th><th>Used by</th></tr></thead>
              <tbody>{g.params.map((p) => {
                const v = text[p.name] ?? "";
                return (
                  <tr key={p.name}>
                    <td><b>{p.label}</b><br /><span className="tag">{p.name}</span>{p.source && <span className="muted small"> · from {p.source}</span>}</td>
                    <td className="small">{p.unit_label || "-"}</td>
                    <td className="small mono" style={{ wordBreak: "break-word" }}>{typeof p.default === "number" ? p.default.toLocaleString("en-IN") : show(p.default) || <span className="muted">set per client</span>}</td>
                    <td>{isStructured(p)
                      ? <textarea rows={2} className={v ? "changed" : ""} aria-label={p.label} placeholder={show(p.default) || "JSON list or table"} value={v} onChange={(e) => setText({ ...text, [p.name]: e.target.value })} style={{ width: "100%", fontFamily: "ui-monospace,Consolas,monospace", fontSize: 12 }} />
                      : <input className={v ? "changed" : ""} aria-label={p.label} placeholder={show(p.default) || "enter a value"} value={v} onChange={(e) => setText({ ...text, [p.name]: e.target.value })} style={{ width: "100%" }} />}</td>
                    <td className="small">{p.used_by.slice(0, 6).map((u) => <span key={u.ref} title={u.title} className="badge gray" style={{ margin: "0 4px 4px 0" }}>{u.ref}</span>)}{p.used_by.length > 6 && <span className="muted">+{count(p.used_by.length - 6)} more</span>}</td>
                  </tr>
                );
              })}</tbody>
            </table></div>
          </details>
        ))}
        {groups.length === 0 && <p className="muted">No parameter matches.</p>}
      </Card>

      <Card>
        <h2>Risk scoring</h2>
        <p className="sub">Points used to rank LANs and customers for the risk profile and the sample. Every point shows in the workbook, so each score traces to the exceptions behind it.</p>
        <div className="grid4">
          {["High", "Medium", "Low"].map((sev) => <Field key={sev} id={"sp" + sev} label={`Points per ${sev} exception`}><input id={"sp" + sev} type="number" min="0" value={s.scoring.severity_points[sev]} onChange={(e) => set(["scoring", "severity_points", sev], Number(e.target.value))} /></Field>)}
          <Field id="ap" label="Points per analytic flagged"><input id="ap" type="number" min="0" value={s.scoring.analytic_points} onChange={(e) => set(["scoring", "analytic_points"], Number(e.target.value))} /></Field>
          <Field id="amt" label="Points per lakh at risk"><input id="amt" type="number" min="0" step="0.1" value={s.scoring.amount_points_per_lakh} onChange={(e) => set(["scoring", "amount_points_per_lakh"], Number(e.target.value))} /></Field>
          <Field id="cap" label="Most points for amount"><input id="cap" type="number" min="0" value={s.scoring.amount_points_cap} onChange={(e) => set(["scoring", "amount_points_cap"], Number(e.target.value))} /></Field>
          <Field id="npa" label="Points if NPA"><input id="npa" type="number" min="0" value={s.scoring.npa_points} onChange={(e) => set(["scoring", "npa_points"], Number(e.target.value))} /></Field>
          <Field id="dpd" label="Points per 30 days past due"><input id="dpd" type="number" min="0" value={s.scoring.dpd_points_per_30} onChange={(e) => set(["scoring", "dpd_points_per_30"], Number(e.target.value))} /></Field>
        </div>
      </Card>
    </>
  );
}
