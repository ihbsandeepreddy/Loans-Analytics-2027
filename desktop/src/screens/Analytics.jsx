import React, { useEffect, useMemo, useState } from "react";
import { Header, Card, Btn, Stat, Msg, NeedEngagement } from "../ui.jsx";
import { api, crore, count, pct } from "../api.js";
import { Columns, Lines, HBars, Heat, Legend, ChartCard, PALETTE, short } from "../charts.jsx";

const TABS = [["mis", "Management MIS"], ["quality", "Portfolio quality"], ["risk", "Audit risk"]];
const BUCKETS = ["0", "1-30", "31-60", "61-90", "90+"];
const mon = (m) => { const [y, mm] = m.split("-"); return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(mm) - 1] + " " + y.slice(2); };
const tapeLabel = (t) => mon(t.slice(0, 7));
const n = (v) => (v === null || v === undefined || v === "" ? null : Number(v));

export default function Analytics({ go, engagement, overview }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [tab, setTab] = useState("mis");
  useEffect(() => { setD(null); if (engagement) api.portfolio(engagement).then(setD).catch((e) => setErr(e.message)); }, [engagement, overview?.loads, overview?.latest_run]);
  const x = d?.dash || {};
  const derived = useMemo(() => {
    if (!d || !d.aum?.length) return null;
    const tapes = [...new Set(d.aum.map((r) => r.tape))];
    const products = [...new Set(d.aum.map((r) => r.product))];
    const posBy = products.map((p) => ({ name: p, values: tapes.map((t) => n(d.aum.find((r) => r.tape === t && r.product === p)?.pos) || 0) }));
    const stages = [...new Set((x.stage_mix || []).map((r) => r.stage))];
    const stageBy = stages.map((s, i) => ({ name: s, color: ["#6b4eff", "#f2c12e", "#e0661f", "#8d92a3"][i] || PALETTE[i], values: tapes.map((t) => { const tot = (x.stage_mix || []).filter((r) => r.tape === t).reduce((a, r) => a + n(r.pos), 0) || 1; return ((n((x.stage_mix || []).find((r) => r.tape === t && r.stage === s)?.pos) || 0) / tot) * 100; }) }));
    const flows = (x.flows || []).slice(-18);
    return { tapes, products, posBy, stageBy, flows };
  }, [d]);
  if (!engagement) return <><Header eyebrow="Step 9" title="Charts and MIS" /><NeedEngagement go={go} /></>;
  if (!d) return <><Header eyebrow="Step 9" title="Charts and MIS" />{err ? <Msg tone="err">{err}</Msg> : <div className="grid3">{[0, 1, 2].map((i) => <div key={i} className="skeleton" style={{ height: 120 }} />)}</div>}</>;
  if (!d.aum.length) return <><Header eyebrow="Step 9" title="Charts and MIS" /><Card><b>No EAD tapes loaded yet.</b><span className="muted">Portfolio analytics read the EAD (POS) report.</span><div><Btn onClick={() => go("load")}>Go to Load data</Btn></div></Card></>;

  const k = x.kpis || {};
  const pos = n(k.pos) || 0;
  const { tapes, posBy, stageBy, flows } = derived;
  const tl = tapes.map(tapeLabel);
  const exc = x.exceptions || {};
  const roll = x.roll || { cells: [] };
  const rollCols = [...BUCKETS, "Closed"];

  return (
    <>
      <Header eyebrow="Step 9" title="Charts and MIS">
        <span className="muted">Latest tape {d.latest_tape} · {d.tapes.length} tapes</span>
        <Btn onClick={() => go("outputs")}>Continue to outputs</Btn>
      </Header>
      <p className="muted" style={{ margin: "-6px 0 14px" }}>Three tabs of charts for management MIS, portfolio quality and audit risk. The Excel workbook from Outputs carries the same charts, with their data, on the sheet <b>Charts - MIS and risk</b>.</p>
      <div className="grid3" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(200px,1fr))" }}>
        <Stat tone="violet" label="Principal outstanding" value={crore(pos)} sub={`${count(k.loans)} live loans · avg ${short(k.avg_pos)}`} />
        <Stat tone="lime" label="Gross NPA" value={pct(pos ? (n(k.gnpa) / pos) * 100 : 0, 2)} sub={`${crore(k.gnpa)} of principal`} />
        <Stat label="SMA (1-90 DPD)" value={pct(pos ? (n(k.sma) / pos) * 100 : 0, 2)} sub={crore(k.sma)} />
        <Stat label="Provision cover on GNPA" value={pct(n(k.gnpa) ? (n(k.provision) / n(k.gnpa)) * 100 : null, 0)} sub={`${crore(k.provision)} held`} />
        <Stat tone="dark" label="Weighted ROI" value={pct(k.wroi, 2)} sub="POS-weighted, latest tape" />
      </div>
      <div className="chips" role="tablist">{TABS.map(([id, label]) => <button key={id} role="tab" aria-selected={tab === id} className={"chip" + (tab === id ? " on" : "")} onClick={() => setTab(id)}>{label}</button>)}</div>

      {tab === "mis" && (
        <div className="grid2" key="mis">
          <ChartCard title="Principal outstanding by product" sub="Stacked by product, each tape"><Columns labels={tl} series={posBy} stacked title="POS by product" /><Legend items={posBy.map((s) => s.name)} /></ChartCard>
          {flows.length > 0 && <ChartCard title="Disbursements and collections" sub="Amount per month (last 18 months)"><Columns labels={flows.map((f) => mon(f.month))} series={[{ name: "Disbursed", values: flows.map((f) => n(f.disb) || 0) }, { name: "Collected", values: flows.map((f) => n(f.coll) || 0), color: "#a6d62a" }]} title="Disbursements and collections" /><Legend items={[{ name: "Disbursed" }, { name: "Collected", color: "#a6d62a" }]} /></ChartCard>}
          {flows.some((f) => f.efficiency_pct !== null) && <ChartCard title="Collection efficiency" sub="Collections as % of EMI due in the month (repayment schedule)"><Lines labels={flows.map((f) => mon(f.month))} series={[{ name: "Efficiency %", values: flows.map((f) => (f.efficiency_pct === null ? null : n(f.efficiency_pct))), area: true }]} fmt={(v) => pct(v)} yfmt={(v) => v.toFixed(0) + "%"} title="Collection efficiency" /></ChartCard>}
          {(x.yield || []).length > 1 && <ChartCard title="Yield and weighted ROI" sub="Interest income on average POS (annualised) against the POS-weighted ROI"><Lines labels={x.yield.map((r) => tapeLabel(r.tape))} series={[{ name: "Weighted ROI %", values: x.yield.map((r) => n(r.wroi)) }, { name: "Yield %", values: x.yield.map((r) => n(r.yield_pct)), color: "#ff8a3d" }]} fmt={(v) => pct(v, 2)} yfmt={(v) => v.toFixed(1) + "%"} title="Yield and ROI" /><Legend items={[{ name: "Weighted ROI %" }, { name: "Yield %", color: "#ff8a3d" }]} /></ChartCard>}
          {flows.length > 0 && <ChartCard title="Loans disbursed per month" sub="Count of new loans"><Columns labels={flows.map((f) => mon(f.month))} series={[{ name: "Loans", values: flows.map((f) => n(f.disb_n) || 0), color: "#2bb3c0" }]} fmt={count} title="Loans disbursed" /></ChartCard>}
          <ChartCard title="Product mix" sub="Share of principal outstanding, latest tape"><HBars rows={d.products.map((p) => ({ label: p.product, value: p.share_pct, note: `${crore(p.pos)} · ${count(p.loans)} loans` }))} fmt={(v) => pct(v)} /></ChartCard>
          {x.distributions && ["ticket", "roi", "tenure"].map((kd, i) => (x.distributions[kd] || []).length > 0 && (
            <ChartCard key={kd} title={{ ticket: "Ticket size distribution", roi: "ROI distribution", tenure: "Tenure distribution" }[kd]} sub="Loans disbursed, by band">
              <Columns labels={x.distributions[kd].map((b) => b.bucket)} series={[{ name: "Loans", values: x.distributions[kd].map((b) => b.loans), color: PALETTE[[0, 3, 5][i]] }]} fmt={count} title={kd} />
            </ChartCard>
          ))}
        </div>
      )}

      {tab === "quality" && (
        <div className="grid2" key="quality">
          <ChartCard title="Principal outstanding by days past due" sub="Latest tape">
            <Columns labels={d.dpd.map((b) => b.bucket)} series={[{ name: "POS", values: d.dpd.map((b) => n(b.pos)) }]} title="DPD mix" fmt={crore} />
          </ChartCard>
          {stageBy.length > 0 && <ChartCard title="Stage mix by tape" sub="% of principal outstanding"><Columns labels={tl} series={stageBy} stacked fmt={(v) => pct(v)} yfmt={(v) => v.toFixed(0) + "%"} title="Stage mix" /><Legend items={stageBy} /></ChartCard>}
          {d.npa.length > 0 && (() => {
            const prods = [...new Set(d.npa.map((r) => r.product))];
            return <ChartCard title="Gross NPA % by product" sub="Each tape"><Lines labels={tl} series={prods.map((p) => ({ name: p, values: tapes.map((t) => n(d.npa.find((r) => r.tape === t && r.product === p)?.npa_pct)) }))} fmt={(v) => pct(v, 2)} yfmt={(v) => v.toFixed(1) + "%"} title="NPA trend" /><Legend items={prods} /></ChartCard>;
          })()}
          {(x.vintage || []).length > 0 && <ChartCard title="Vintage delinquency" sub="Share of each disbursement quarter's POS that is 30+ and 90+ DPD today"><Columns labels={x.vintage.map((v) => v.vintage)} series={[{ name: "30+ DPD %", values: x.vintage.map((v) => n(v.dpd30_pct) || 0), color: "#f2c12e" }, { name: "90+ DPD %", values: x.vintage.map((v) => n(v.dpd90_pct) || 0), color: "#e0661f" }]} fmt={(v) => pct(v, 2)} yfmt={(v) => v.toFixed(1) + "%"} title="Vintage" /><Legend items={[{ name: "30+ DPD %", color: "#f2c12e" }, { name: "90+ DPD %", color: "#e0661f" }]} /></ChartCard>}
          {roll.cells.length > 0 && <ChartCard title="DPD roll rates" sub={`Loans by bucket on ${roll.from} (rows) and where they were on ${roll.to} (columns). Violet = stayed; orange = moved.`}><Heat rows={BUCKETS.filter((b) => roll.cells.some((c) => c.src === b))} cols={rollCols} cell={(r, c) => roll.cells.find((x) => x.src === r && x.dst === c)?.loans} /></ChartCard>}
          {(x.branches || []).length > 0 && <ChartCard title="Branch concentration" sub="Top branches by POS; hover for NPA %"><HBars rows={x.branches.map((b) => ({ label: b.k, value: b.share_pct, note: `${crore(b.pos)} · ${count(b.loans)} loans · NPA ${pct(b.npa_pct, 2)}`, color: n(b.npa_pct) > 2 ? "linear-gradient(90deg,#ff9b5c,#e0661f)" : undefined }))} fmt={(v) => pct(v)} /></ChartCard>}
          {(x.dealers || []).length > 1 && <ChartCard title="Dealer / channel concentration" sub="Top sources by POS; orange = 30+ DPD above 5%"><HBars rows={x.dealers.map((b) => ({ label: b.k, value: b.share_pct, note: `${crore(b.pos)} · ${count(b.loans)} loans · 30+ DPD ${pct(b.dpd30_pct, 2)}`, color: n(b.dpd30_pct) > 5 ? "linear-gradient(90deg,#ff9b5c,#e0661f)" : undefined }))} fmt={(v) => pct(v)} /></ChartCard>}
        </div>
      )}

      {tab === "risk" && (
        exc.by_group ? (
          <div className="grid2" key="risk">
            <ChartCard title="Exceptions by analytic group and severity" sub="Latest run, in process order"><Columns labels={exc.by_group.map((g) => g.group.split(".")[0])} series={[{ name: "High", values: exc.by_group.map((g) => g.high), color: "#e0661f" }, { name: "Medium", values: exc.by_group.map((g) => g.medium), color: "#f2c12e" }, { name: "Low", values: exc.by_group.map((g) => g.low), color: "#a6d62a" }]} stacked fmt={count} title="Exceptions by group" /><Legend items={[{ name: "High", color: "#e0661f" }, { name: "Medium", color: "#f2c12e" }, { name: "Low", color: "#a6d62a" }]} /><p className="muted small" style={{ margin: 0 }}>{exc.by_group.map((g) => g.group).join(" · ")}</p></ChartCard>
            <ChartCard title="Amount at risk by group" sub="Sum of the exceptions' amounts at risk"><HBars rows={exc.by_group.map((g) => ({ label: g.group.replace(/^\d+\.\s*/, ""), value: g.amount }))} fmt={crore} /></ChartCard>
            <ChartCard title="Analytics with the most exceptions" sub="Click through on Run checks"><HBars rows={(exc.top_analytics || []).map((r) => ({ label: `${r.ref} ${r.title || ""}`, value: r.n, note: `High ${r.high} · Medium ${r.medium} · Low ${r.low}` }))} fmt={count} /></ChartCard>
            <ChartCard title="Exceptions by branch" sub="Loan-level exceptions; hover for LANs and High"><HBars rows={(exc.by_branch || []).map((r) => ({ label: r.k, value: r.n, note: `${r.lans} LANs · ${r.high} High` }))} fmt={count} color="linear-gradient(90deg,#ff9b5c,#e0661f)" /></ChartCard>
            <ChartCard title="Exceptions by product" sub="Loan-level exceptions"><HBars rows={(exc.by_product || []).map((r) => ({ label: r.k, value: r.n, note: `${r.lans} LANs · ${r.high} High` }))} fmt={count} color="linear-gradient(90deg,#2bb3c0,#6b4eff)" /></ChartCard>
          </div>
        ) : <Card><b>No exceptions to chart yet.</b><span className="muted">Run the checks to see where the risk sits.</span><div><Btn onClick={() => go("run")}>Go to Run checks</Btn></div></Card>
      )}
    </>
  );
}
