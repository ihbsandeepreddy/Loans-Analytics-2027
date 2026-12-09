import React from "react";
import { Header, Card, Btn, Stat } from "../ui.jsx";
import { DPD_BUCKETS, PRODUCTS } from "../data.js";

export default function Analytics({ go, complete }) {
  const max = Math.max(...DPD_BUCKETS.map((b) => b.value));
  const total = DPD_BUCKETS.reduce((s, b) => s + b.value, 0);
  return (
    <>
      <Header eyebrow="Step 7" title="Portfolio analytics">
        <Btn onClick={() => { complete("analytics"); go("outputs"); }}>Continue to outputs</Btn>
      </Header>
      <div className="grid3">
        <Stat tone="violet" label="Loans on tape" value={total.toLocaleString("en-IN")} sub="Synthetic demo book" />
        <Stat tone="lime" label="Current" value={Math.round((DPD_BUCKETS[0].value / total) * 100) + "%"} sub="of loan count" />
        <Stat label="90+ DPD" value={Math.round((DPD_BUCKETS[4].value / total) * 1000) / 10 + "%"} sub="of loan count" />
      </div>
      <div className="split">
        <Card className="grow2">
          <h2>Loans by days past due</h2>
          <svg viewBox="0 0 520 240" role="img" aria-label="Bar chart of loan count by DPD bucket" className="chart">
            {DPD_BUCKETS.map((b, i) => {
              const h = (b.value / max) * 170;
              return (
                <g key={b.label}>
                  <rect x={30 + i * 98} y={200 - h} width="64" height={h} rx="10" fill={i === 0 ? "#6b4eff" : i === 4 ? "#e0661f" : "#b9a9ff"} />
                  <text x={62 + i * 98} y={192 - h} textAnchor="middle" fontSize="13" fontWeight="600" fill="#14171f">{b.value}</text>
                  <text x={62 + i * 98} y="224" textAnchor="middle" fontSize="12" fill="#555b6e">{b.label}</text>
                </g>
              );
            })}
          </svg>
        </Card>
        <Card className="grow1">
          <h2>Product mix</h2>
          <div className="stack">
            {PRODUCTS.map((p) => (
              <div key={p.name}><div className="between"><span>{p.name}</span><b>{p.share}%</b></div><div className="bar thin"><div style={{ width: p.share + "%" }} /></div></div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
