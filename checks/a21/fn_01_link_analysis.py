"""FN-01 Link Analysis.

Customers are linked when they share a mobile number, e-mail, address, bank account, device
(from Application Data) or guarantor; identifiers are compared as tokens, so no PII is read.
Linked customers are joined into clusters (connected components). An identifier shared by
more than max_link_group customers (an office address, a corporate account) is treated as
not identifying and ignored. Every customer in a cluster of min_cluster_size or more is
listed with the cluster's size, exposure and 90+ DPD rate; clusters linked by a bank account
or with defaults are High.
"""

import pyarrow as pa

REQUIRES = ["customer_master", "ead"]
PARAMS = {"min_cluster_size": 3, "max_link_group": 25}

_ATTRS = ["mobile_no", "email", "address", "bank_account_no", "guarantor_id"]


def run(ctx):
    mx = int(ctx.params["max_link_group"])
    parts = [
        f"SELECT customer_id, '{a}' AS attr, CAST({a} AS VARCHAR) AS v FROM v_customer WHERE {a} IS NOT NULL"
        for a in _ATTRS
    ]
    try:
        ctx.query("SELECT device_id FROM silver_application_data LIMIT 1")
        parts.append(
            "SELECT customer_id, 'device_id', CAST(device_id AS VARCHAR) FROM silver_application_data "
            "WHERE device_id IS NOT NULL AND customer_id IS NOT NULL"
        )
    except Exception:  # noqa: BLE001 - Application Data is optional
        pass
    groups = ctx.query(f"""
        WITH a AS ({" UNION ALL ".join(parts)})
        SELECT attr, v, list(DISTINCT customer_id) AS members FROM a
        WHERE v <> '' GROUP BY ALL
        HAVING count(DISTINCT customer_id) BETWEEN 2 AND {mx}
    """).to_pylist()
    parent: dict[str, str] = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    links: dict[str, set] = {}
    for g in groups:
        m = sorted(g["members"])
        for c in m[1:]:
            ra, rb = find(m[0]), find(c)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
        for c in m:
            links.setdefault(c, set()).add(g["attr"])
    clusters: dict[str, list] = {}
    for c in parent:
        clusters.setdefault(find(c), []).append(c)
    big = {r: m for r, m in clusters.items() if len(m) >= int(ctx.params["min_cluster_size"])}
    if not big:
        return pa.table({"entity_id": pa.array([], pa.string())})
    rows = [(c, r) for r, m in big.items() for c in m]
    ctx.con.register(
        "_fn01", pa.table({"customer_id": [c for c, _ in rows], "cluster": [r for _, r in rows]})
    )
    stats = ctx.query(
        """
        WITH e AS (SELECT customer_id, sum(outstanding_principal) AS pos, max(dpd) AS dpd
                   FROM v_ead WHERE tape = {{as_on_date}} GROUP BY 1)
        SELECT f.customer_id, f.cluster, coalesce(e.pos, 0) AS pos,
               count(*) OVER w AS size, sum(coalesce(e.pos, 0)) OVER w AS cluster_pos,
               avg(CASE WHEN e.dpd > 90 THEN 1.0 ELSE 0.0 END) OVER w AS dflt
        FROM _fn01 f LEFT JOIN e USING (customer_id)
        WINDOW w AS (PARTITION BY f.cluster)
    """.replace("{{as_on_date}}", f"DATE '{ctx.as_on_date}'")
    ).to_pylist()
    ctx.con.unregister("_fn01")
    out = []
    for s in stats:
        shared = sorted(links.get(s["customer_id"], ()))
        high = "bank_account_no" in shared or (s["dflt"] or 0) > 0
        out.append(
            {
                "entity_id": s["customer_id"],
                "entity_type": "customer",
                "cluster": "C-" + s["cluster"],
                "cluster_size": s["size"],
                "cluster_exposure": s["cluster_pos"],
                "cluster_default_rate_pct": round(100 * (s["dflt"] or 0), 1),
                "shared": ", ".join(shared),
                "amount_at_risk": s["pos"],
                "reason": "customer belongs to a cluster of borrowers linked by shared identifiers",
                "severity": "High" if high else "Medium",
            }
        )
    return pa.Table.from_pylist(out)
