"""NP-16 NPA by Linked Identifiers.

Link customers that share a bank account, mobile, address or email (tokens) into groups
(connected components). Every customer in a group of two or more is listed; groups that
mix NPA and standard loans at the latest tape are High: the same borrower may sit under
different Customer IDs.
"""

import pyarrow as pa

REQUIRES = ["customer_master"]
FIELDS = ("bank_account_no", "mobile_no", "address", "email")


def components(pairs):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    groups = {}
    for x in parent:
        groups.setdefault(find(x), []).append(x)
    return [sorted(g) for g in groups.values() if len(g) > 1]


def run(ctx):
    union = " UNION ALL ".join(
        f"SELECT customer_id, '{f}' AS field, {f} AS v FROM v_customer WHERE {f} IS NOT NULL"
        for f in FIELDS
    )
    rows = ctx.query(f"""
        WITH x AS ({union}),
        d AS (SELECT field, v FROM x GROUP BY ALL HAVING count(DISTINCT customer_id) > 1)
        SELECT a.customer_id AS a, b.customer_id AS b, a.field
        FROM x a JOIN x b ON a.field = b.field AND a.v = b.v AND a.customer_id < b.customer_id
        JOIN d ON d.field = a.field AND d.v = a.v
    """).to_pylist()
    fields = {}
    for r in rows:
        fields.setdefault(r["a"], set()).add(r["field"])
        fields.setdefault(r["b"], set()).add(r["field"])
    groups = components((r["a"], r["b"]) for r in rows)
    npa = dict(ctx.con.execute(
        f"SELECT customer_id, bool_or(npa_flag) FROM v_ead WHERE tape = "
        f"{ctx.sql('{{as_on_date}}')} GROUP BY 1").fetchall())
    out = []
    for i, g in enumerate(groups, 1):
        flags = {npa.get(c) for c in g} - {None}
        mixed = flags == {True, False}
        for c in g:
            out.append({
                "entity_id": c, "group_no": i, "group_size": len(g),
                "shared_fields": ", ".join(sorted(fields.get(c, ()))),
                "npa": npa.get(c),
                "severity": "High" if mixed else "Medium",
                "reason": "linked group mixes NPA and standard" if mixed else "customers linked by shared identifiers",
            })
    schema = pa.schema([("entity_id", pa.string()), ("group_no", pa.int64()), ("group_size", pa.int64()),
                        ("shared_fields", pa.string()), ("npa", pa.bool_()), ("severity", pa.string()),
                        ("reason", pa.string())])
    return pa.Table.from_pylist(out, schema=schema)
