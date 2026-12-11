import React, { useEffect, useState } from "react";
import { Header, Card, Btn, Stat, Msg, NeedEngagement } from "../ui.jsx";
import { api, crore, count } from "../api.js";

export default function Analytics({ go, engagement, overview }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { if (engagement) api.portfolio(engagement).then(setD).catch((e) => setErr(e.message)); }, [engagement, overview?.loads]);
  if (!engagement) return <><Header eyebrow="Step 7" title="Portfolio analytics" /><NeedEngagement go={go} /></>;
  if (!d) return <><Header eyebrow="Step 7" title="Portfolio analytics" /><Msg tone={err ? "err" : "info"}>{err || "Loading…"}</Msg></>;
  if (!d.aum.length) return <><Header eyebrow="Step 7" title="Portfolio analytics" /><Card><b>No EAD tapes loaded yet.</b><span className="muted">Portfolio analytics read the EAD (POS) report.</span><div><Btn onClick={() => go("load")}>Go to Load data</Btn></div></Card></>;

  const dpd = d.dpd;
  const loans = dpd.reduce((s, b) => s + b.loans, 0);
  const pos = dpd.reduce((s, b) => s + b.pos, 0);
  const max = Math.max(...dpd.map((b) => b.pos), 1);
  const share = (label) => dpd.find((b) => b.bucket === label)?.share_pct || 0;
  const npaLatest = d.npa.filter((r) => r.tape === d.latest_tape);
  const npaPos = d.products.reduce((s, p) => s + p.pos * ((npaLatest.find((n) => n.product === p.product)?.npa_pct || 0) / 100), 0);
  const trend = [...new Set(d.aum.map((r) => r.tape))].map((t) => ({ tape: t, pos: d.aum.filter((r) => r.tape === t).reduce((s, r) => s + r.pos, 0) }));
  const tmax = Math.max(...trend.map((t) => t.pos), 1);
  return (
    <>
      <Header eyebrow="Step 7" title="Portfolio analytics">
        <span className="muted">Latest tape {d.latest_tape} · {d.tapes.length} tapes</span>
        <Btn onClick={() => go("outputs")}>Continue to outputs</Btn>
      </Header>
      <div className="grid3">
        <Stat tone="violet" label="Principal outstanding" value={crore(pos)} sub={`${count(loans)} loans on the latest tape`} />
        <Stat tone="lime" label="Current (0 DPD)" value={share("Current").toFixed(1) + "%"} sub="of principal outstanding" />
        <Stat label="90+ DPD" value={share("90+").toFixed(1) + "%"} sub={`Gross NPA ${(pos ? (npaPos / pos) * 100 : 0).toFixed(2)}% of principal`} />
      </div>
      <div className="split">
        <Card className="grow2">
          <h2>Principal outstanding by days past due</h2>
          <svg viewBox="0 0 520 240" role="img" aria-label="Bar chart of principal outstanding by DPD bucket" className="chart">
            {dpd.map((b, i) => {
              const h = (b.pos / max) * 170;
              return (
                <g key={b.bucket}>
                  <rect x={30 + i * 98} y={200 - h} width="64" height={h} rx="10" fill={i === 0 ? "#6b4eff" : b.bucket === "90+" ? "#e0661f" : "#b9a9ff"}><title>{`${b.bucket}: ${crore(b.pos)}, ${count(b.loans)} loans`}</title></rect>
                  <text x={62 + i * 98} y={192 - h} textAnchor="middle" fontSize="13" fontWeight="600" fill="#14171f">{b.share_pct.toFixed(1)}%</text>
                  <text x={62 + i * 98} y="224" textAnchor="middle" fontSize="12" fill="#555b6e">{b.bucket}</text>
                </g>
              );
            })}
          </svg>
          <details><summary className="muted">Show data</summary>
            <table><thead><tr><th>Bucket</th><th className="r">Loans</th><th className="r">Principal</th><th className="r">Share</th></tr></thead>
              <tbody>{dpd.map((b) => <tr key={b.bucket}><td>{b.bucket}</td><td className="r">{count(b.loans)}</td><td className="r">{crore(b.pos)}</td><td className="r">{b.share_pct.toFixed(1)}%</td></tr>)}</tbody></table>
          </details>
        </Card>
        <Card className="grow1">
          <h2>Product mix</h2>
          <p className="muted small">Share of principal outstanding, latest tape</p>
          <div className="stack">
            {d.products.map((p) => (
              <div key={p.product}><div className="between"><span>{p.product}</span><b>{p.share_pct.toFixed(1)}%</b></div><div className="bar thin"><div style={{ width: p.share_pct + "%" }} /></div>
                <span className="muted small">{crore(p.pos)} · {count(p.loans)} loans · NPA {(npaLatest.find((n) => n.product === p.product)?.npa_pct || 0).toFixed(2)}%</span></div>
            ))}
          </div>
        </Card>
      </div>
      {trend.length > 1 && (
        <Card>
          <h2>Principal outstanding by tape</h2>
          <div className="stack">
            {trend.map((t) => <div key={t.tape}><div className="between"><span>{t.tape}</span><b>{crore(t.pos)}</b></div><div className="bar thin"><div style={{ width: (t.pos / tmax) * 100 + "%" }} /></div></div>)}
          </div>
        </Card>
      )}
    </>
  );
}
