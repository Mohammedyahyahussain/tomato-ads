"""Tomato Ads AI analyst: text -> SQL on a semantic layer (semantic/metrics.yml).

Pipeline for every question
  1. Safety     : refuse anything that would change data (the DB connection is also read-only).
  2. Curated    : exact intents for the business questions the ads team asks most (the 15 questions,
                  incrementality, the week-21 dip). Each runs a fixed, reviewed SQL query.
  3. Compiler   : finds metric + filters + group-by + ranking in the question and compiles SQL from
                  the YAML metric definitions. Deterministic, so the same question gives the same SQL.
  4. Ambiguity  : if a word has more than one meaning here (e.g. "revenue", "best", "performance"),
                  or no metric can be found, it asks back instead of guessing.
  5. LLM        : only if the compiler cannot parse the question and GEMINI_API_KEY is set, an LLM writes
                  SQL from the same semantic layer. Its SQL is checked (single SELECT, known tables only)
                  before it runs on the read-only connection.
Every answer returns {"answer", "value", "sql"}; /api/chat also returns rows + a chart spec.
"""
from __future__ import annotations

import json, math, os, pathlib, re
from dataclasses import dataclass, field

import duckdb, yaml, sqlglot
from sqlglot import exp

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEM = yaml.safe_load((ROOT / "semantic/metrics.yml").read_text())
CAUSAL = json.loads((ROOT / "analysis/output/incrementality.json").read_text())
ROOTCAUSE = json.loads((ROOT / "analysis/output/root_cause.json").read_text())
ALLOWED_TABLES = {"fct_orders", "fct_ad_clicks", "fct_ad_impressions", "fct_sessions", "dim_campaign",
                  "dim_restaurant", "dim_city", "dim_date", "agg_city_day", "agg_restaurant_week"}

_con = None
def con():
    global _con
    if _con is None:
        # read_only: the analyst physically cannot change data. Memory capped for small free-tier hosts.
        _con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True,
                              config={"memory_limit": os.environ.get("DUCKDB_MEMORY_LIMIT", "200MB"), "threads": 2})
    return _con

def run_sql(sql: str):
    cur = con().cursor()
    df = cur.execute(sql).df()
    return df

# --------------------------------------------------------------------------------------- formatting
def fmt(v, unit):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "no data"
    if unit == "ratio":
        return f"{v * 100:.2f}%"
    if unit == "multiple":
        return f"{v:.2f}x"
    if unit == "inr":
        s = f"Rs {v:,.0f}" if abs(v) >= 100 else f"Rs {v:,.2f}"
        if abs(v) >= 1e7: s += f" (Rs {v / 1e7:.2f} crore)"
        elif abs(v) >= 1e5: s += f" (Rs {v / 1e5:.2f} lakh)"
        return s
    if unit == "count":
        return f"{v:,.0f}"
    return f"{v}"

def clean_value(v):
    if v is None: return None
    if hasattr(v, "item"): v = v.item()
    if isinstance(v, float):
        if math.isnan(v): return None
        return round(v, 6) if abs(v) < 1000 else round(v, 2)
    if hasattr(v, "isoformat"): return v.isoformat()
    return v

@dataclass
class Result:
    answer: str
    value: object = None
    sql: str = ""
    rows: list = field(default_factory=list)
    chart: dict | None = None
    kind: str = "answer"   # answer | clarify | refuse

    def api(self):
        return {"answer": self.answer, "value": clean_value(self.value), "sql": self.sql}

    def chat(self):
        d = self.api(); d.update({"rows": self.rows[:200], "chart": self.chart, "kind": self.kind}); return d

def df_rows(df):
    return json.loads(df.head(200).to_json(orient="records", date_format="iso"))

# --------------------------------------------------------------------------------------- 1. safety
WRITE_RE = re.compile(
    r"\b(delete|truncate|insert|alter|merge|grant|revoke|overwrite|wipe|erase|purge|upsert)\b"
    r"|\bdrop\s+(table|view|column|database|schema|index|all|every|the\s+\w+\s+(table|column)|rows?|records?|data)\b"
    r"|\bupdate\s+(the\s+|all\s+|my\s+)?\w+"
    r"|\b(remove|modify|edit|rename)\s+(the\s+|all\s+|any\s+|these\s+|this\s+)?(rows?|records?|orders?|clicks?|campaigns?|restaurants?|data|table|tables|values?|entries|columns?|customers?)"
    r"|\bcreate\s+(a\s+)?(table|view|index|schema|database)"
    r"|\bset\s+\w+(\s+\w+)?\s*(=|to)\s"
    r"|\bchange\s+(the\s+)?\w+(\s+\w+)?\s+to\s"
    r"|\b(add|insert)\s+(a\s+|new\s+)?(row|record|order|campaign|restaurant|click)s?\b"
    r"|\bmark\s+.+\s+as\s+(delivered|cancelled|paid|refunded)", re.I)

def is_write(q):
    return bool(WRITE_RE.search(q))

REFUSE_MSG = ("I can't do that. I'm a read-only analyst: I can query and explain the data, but I never "
              "change, add or delete records. Ask the data team if a record really needs fixing.")

# --------------------------------------------------------------------------------------- helpers
def has(q, *words):
    return any(re.search(rf"\b{re.escape(w)}\b", q) for w in words)

def find_entities(q, kind):
    found = []
    for canon, alias in SEM["entities"][kind].items():
        for a in sorted(alias, key=len, reverse=True):
            if re.search(rf"(?<![a-z]){re.escape(a)}(?![a-z])", q):
                if kind == "month" and a in ("may", "mar", "jun", "jul", "aug", "oct", "sep", "apr") and not re.search(
                        rf"\b(in|during|of|for|month of|between|from|to|and)\s+{a}\b|\b{a}\s+(2026|month)\b", q):
                    continue
                found.append(canon); break
    return found

ENTITY_COUNT_METRICS = {"restaurants", "advertisers", "campaigns", "customers"}

def find_metric(q):
    """Longest synonym match wins (so 'viewable ctr' beats 'ctr', 'attributed orders' beats 'orders').
    A metric named right after 'by' wins over everything ("top 5 restaurants by ad spend").
    Count-of-entity metrics (restaurants, campaigns...) lose to any other metric, because those words
    are usually the thing being ranked, not the measure."""
    hits = {}
    for name, m in SEM["metrics"].items():
        for syn in m["synonyms"] + [name.replace("_", " ")]:
            mt = re.search(rf"(?<![a-z]){re.escape(syn)}(?![a-z])", q)
            if mt:
                by = bool(re.search(rf"\b(by|in terms of|on)\s+(total\s+|the\s+)?{re.escape(syn)}(?![a-z])", q))
                cur = hits.get(name)
                cand = (by, len(syn), -mt.start())
                if cur is None or cand > cur: hits[name] = cand
    if not hits: return None
    if len(hits) > 1:
        others = {k: v for k, v in hits.items() if k not in ENTITY_COUNT_METRICS}
        if others: hits = others
    return max(hits, key=lambda k: hits[k])

DIM_SQL = lambda table, dim: SEM["tables"][table]["dims"].get(dim)

# --------------------------------------------------------------------------------------- query spec
@dataclass
class Spec:
    metric: str
    group: str | None = None
    order: str | None = None      # desc | asc
    limit: int | None = None
    filters: dict = field(default_factory=dict)   # dim -> list of values  (week -> [a,b] range or list)
    week_range: tuple | None = None
    date_range: tuple | None = None
    compare_weeks: tuple | None = None
    change_vs_prev: bool = False

def where_clause(table, spec: Spec):
    conds = []
    for dim, vals in spec.filters.items():
        col = DIM_SQL(table, dim)
        if col is None:
            raise ValueError(f"'{SEM['metrics'][spec.metric]['label']}' cannot be filtered by {dim}")
        if dim == "post_launch":
            conds.append(col if vals[0] else f"not {col}"); continue
        if isinstance(vals[0], (int, float)):
            conds.append(f"{col} in ({', '.join(str(v) for v in vals)})")
        else:
            conds.append(f"{col} in ({', '.join(repr(v) for v in vals)})")
    if spec.week_range:
        conds.append(f"week_num between {spec.week_range[0]} and {spec.week_range[1]}")
    if spec.date_range:
        dc = SEM["tables"][table]["date_column"]
        conds.append(f"{dc} between date '{spec.date_range[0]}' and date '{spec.date_range[1]}'")
    return (" where " + " and ".join(conds)) if conds else ""

def compile_sql(spec: Spec):
    m = SEM["metrics"][spec.metric]
    by_table = {}
    for cname, c in m["components"].items():
        by_table.setdefault(c["table"], []).append((cname, c["agg"]))
    tables = list(by_table)
    g = spec.group
    if g:
        ctes = []
        for i, t in enumerate(tables):
            col = DIM_SQL(t, g)
            if col is None:
                raise ValueError(f"'{m['label']}' is not available by {g}")
            aggs = ", ".join(f"{a} as {n}" for n, a in by_table[t])
            ctes.append(f"t{i} as (select {col} as {g}, {aggs} from {t}{where_clause(t, spec)} group by 1)")
        frm = "t0" + "".join(f" full outer join t{i} using ({g})" for i in range(1, len(tables)))
        label_join, label_col = "", ""
        if g == "restaurant":
            label_join, label_col = " left join dim_restaurant r on r.restaurant_id = q.restaurant", ", r.name as restaurant_name"
        order = f" order by value {'asc' if spec.order == 'asc' else 'desc'} nulls last" if spec.order else f" order by {g}"
        inner = f"select {g}, {m['expr']} as value from {frm} where {g} is not null"
        sql = (f"with {', '.join(ctes)}\nselect q.{g}{label_col}, q.value from ({inner}) q{label_join}{order}"
               + (f" limit {spec.limit}" if spec.limit else ""))
        if spec.change_vs_prev and g == "week":
            sql = (f"with {', '.join(ctes)}, w as ({inner})\nselect week, value, lag(value) over (order by week) as prev_week_value, "
                   f"value - lag(value) over (order by week) as change, value / lag(value) over (order by week) - 1 as change_pct "
                   f"from w order by value {'asc' if spec.order == 'asc' else 'desc'}"
                   + (f" limit {spec.limit}" if spec.limit else ""))
        return sql
    parts = []
    for i, t in enumerate(tables):
        aggs = ", ".join(f"{a} as {n}" for n, a in by_table[t])
        parts.append(f"(select {aggs} from {t}{where_clause(t, spec)}) t{i}")
    return f"select {m['expr']} as value from {' cross join '.join(parts)}"

# --------------------------------------------------------------------------------------- parsing
SUPER_DESC = r"\b(highest|most|max|maximum|top|largest|biggest|best|greatest|leading|peak|higher|more|better|bigger|larger)\b"
SUPER_ASC = r"\b(lowest|least|min|minimum|smallest|worst|bottom|weakest|fewest|lower|fewer|worse|smaller)\b"
PLURAL = {"city": "cities", "day": "days", "date": "dates"}
plural = lambda g: PLURAL.get(g, g + "s")

def parse(q):
    qm = q
    for kind in ("objective", "payment_method"):
        for alias in SEM["entities"][kind].values():
            for al in alias:
                if " " in al: qm = re.sub(rf"\b{re.escape(al)}\b", " ", qm)
    metric = find_metric(qm)
    spec = Spec(metric=metric) if metric else None
    if not spec:
        return None
    # filters
    for kind, dim in [("city", "city"), ("cuisine", "cuisine"), ("platform", "platform"), ("status", "status"), ("objective", "objective"),
                      ("month", "month"), ("payment_method", "payment_method")]:
        vals = find_entities(q, kind)
        if vals: spec.filters[dim] = vals
    if spec.metric not in ("order_attempts",):
        spec.filters.pop("status", None)
    if has(q, "early cities", "early rollout", "early launch cities"):
        spec.filters["city"] = ["Bengaluru", "Hyderabad", "Pune", "Chennai"]
    if has(q, "late cities", "late rollout", "late launch cities"):
        spec.filters["city"] = ["Mumbai", "Delhi", "Kolkata", "Ahmedabad", "Jaipur"]
    rid = re.findall(r"\b(r[a-z]{3}\d{3})\b", q)
    if rid: spec.filters["restaurant"] = [r.upper() for r in rid]
    cid = re.findall(r"\b(cmp\d{4})\b", q)
    if cid: spec.filters["campaign"] = [c.upper() for c in cid]
    vm = re.search(r"\b(?:app\s+)?version\s+(\d\.\d\.\d)\b|\b(\d\.\d\.\d)\b", q)
    if vm: spec.filters["app_version"] = [vm.group(1) or vm.group(2)]
    if re.search(r"\b(after|post)[\s-]*(the\s+)?launch", q): spec.filters["post_launch"] = [True]
    if re.search(r"\b(before|pre)[\s-]*(the\s+)?launch", q): spec.filters["post_launch"] = [False]
    # weeks
    cw = re.search(r"\bweek\s*(\d{1,2})\b.*?\b(?:vs\.?|versus|compared (?:with|to)|against|and)\s*(?:week\s*)?(\d{1,2})\b", q)
    wr = re.search(r"\bweeks?\s*(\d{1,2})\s*(?:-|to|through|until)\s*(?:week\s*)?(\d{1,2})\b|\bbetween\s+weeks?\s*(\d{1,2})\s+and\s+(?:week\s*)?(\d{1,2})\b", q)
    if cw and not wr and re.search(r"vs|versus|compared|against", q):
        spec.compare_weeks = (int(cw.group(1)), int(cw.group(2)))
    elif wr:
        a, b = [int(x) for x in wr.groups() if x][:2]; spec.week_range = (min(a, b), max(a, b))
    else:
        ws = [int(x) for x in re.findall(r"\b(?:week|wk)\s*#?\s*(\d{1,2})\b", q)]
        if ws:
            spec.filters["week"] = ws
            if re.search(r"\b(change|changed|fall|fell|drop|dropped|decline|declined|grow|grew|growth|rise|rose|increase|decrease)\b", q) and len(ws) == 1:
                spec.compare_weeks = (ws[0], ws[0] - 1); spec.filters.pop("week")
    if re.search(r"\blast week\b|\blatest week\b|\bmost recent week\b", q): spec.filters["week"] = [26]
    dates = re.findall(r"\b(2026-\d{2}-\d{2})\b", q)
    if len(dates) >= 2: spec.date_range = (min(dates), max(dates))
    elif len(dates) == 1: spec.filters["date"] = dates
    # group by
    for dim, words in SEM["dimensions"].items():
        for w in sorted(words, key=len, reverse=True):
            pat = (rf"\b(by|per|each|which|every|across|what|for each|top \d+|bottom \d+|best|worst|all)\s+{re.escape(w)}s?\b"
                   rf"|\b{re.escape(w)}s?\s+(with|has|had|have|that had|that has)\s+(the\s+)?(highest|lowest|most|least|best|worst|biggest|largest|smallest|top)\b"
                   rf"|\b{re.escape(w)}-?wise\b|^{re.escape(w)}s?\b")
            if w in ("weekly", "monthly", "daily"):
                pat = rf"\b{w}\b"
            if re.search(pat, q):
                if dim == "restaurant" and (metric in ("advertisers", "restaurants") and not re.search(r"which restaurant|by restaurant|top \d+ restaurants|restaurant (spent|had|has|with)", q)):
                    continue
                if dim == "week" and "week" in spec.filters and not re.search(r"which week|by week|weekly|per week|each week", q):
                    continue
                if dim == "city" and spec.filters.get("city") and len(spec.filters["city"]) == 1 and not re.search(r"which city|by city|per city|each city|cities", q):
                    continue
                if dim == "campaign" and "campaign" in spec.filters: continue
                if dim == "cuisine" and spec.filters.get("cuisine") and not re.search(r"which cuisine|by cuisine|cuisines", q): continue
                if dim == "platform" and spec.filters.get("platform") and not re.search(r"which platform|by platform", q): continue
                spec.group = spec.group or dim
                break
    if re.search(r"\b(trend|over time|week by week|weekly trend)\b", q) and not spec.group:
        spec.group = "week"
    if spec.filters.get("city") and len(spec.filters["city"]) > 1 and not spec.group:
        spec.group = "city"
    # ranking
    if re.search(SUPER_DESC, q): spec.order = "desc"
    if re.search(SUPER_ASC, q): spec.order = "asc"
    tn = re.search(r"\b(?:top|bottom)\s+(\d{1,3})\b", q)
    if tn: spec.limit = int(tn.group(1))
    elif spec.order and spec.group and re.search(r"\bwhich\b|\bwhat\s+(city|cuisine|week|restaurant|month|day|platform|campaign)\b|\b(highest|lowest|most|least|best|worst|top|bottom)\b", q):
        spec.limit = 1
    if spec.group == "week" and spec.order and re.search(r"\b(fall|fell|drop|dropped|decline|by how much|change)\b", q):
        spec.change_vs_prev = True
    return spec

# --------------------------------------------------------------------------------------- answer builders
def answer_spec(spec: Spec, q: str) -> Result:
    m = SEM["metrics"][spec.metric]; unit = m["unit"]
    scope = describe_scope(spec)
    if spec.compare_weeks:
        spec.group = None; spec.order = None; spec.limit = None
        a, b = spec.compare_weeks
        s1 = Spec(**{**spec.__dict__, "compare_weeks": None, "filters": {**spec.filters, "week": [a]}})
        s0 = Spec(**{**spec.__dict__, "compare_weeks": None, "filters": {**spec.filters, "week": [b]}})
        sql1, sql0 = compile_sql(s1), compile_sql(s0)
        sql = f"select ({sql1}) as week_{a}, ({sql0}) as week_{b}, ({sql1}) - ({sql0}) as change, ({sql1}) / nullif(({sql0}), 0) - 1 as change_pct"
        r = run_sql(sql).iloc[0]
        v1, v0, ch, pct = r[f"week_{a}"], r[f"week_{b}"], r["change"], r["change_pct"]
        direction = "up" if ch >= 0 else "down"
        txt = (f"{m['label']}{scope} was {fmt(v1, unit)} in week {a} vs {fmt(v0, unit)} in week {b}: "
               f"{direction} {fmt(abs(ch), unit) if unit != 'ratio' else f'{abs(ch) * 100:.2f} points'} ({pct * 100:+.2f}%).")
        rows = [{"week": a, "value": clean_value(v1)}, {"week": b, "value": clean_value(v0)}]
        return Result(txt, pct if unit != "ratio" else ch, sql, rows,
                      {"type": "bar", "x": [f"Week {b}", f"Week {a}"], "y": [clean_value(v0), clean_value(v1)], "title": m["label"]})
    sql = compile_sql(spec)
    df = run_sql(sql)
    if spec.group:
        if df.empty:
            return Result(f"No data for {m['label']}{scope}.", None, sql)
        rows = df_rows(df)
        g = spec.group
        def lab(r):
            l = r[g]
            if isinstance(l, str) and "T00:00:00" in l: l = l.split("T")[0]
            if g == "week": return f"week {l}"
            if g == "restaurant" and r.get("restaurant_name"): return f"{l} ({r['restaurant_name']})"
            return str(l)
        if spec.change_vs_prev:
            top = rows[0]
            ch, pct = top.get("change"), top.get("change_pct")
            txt = (f"Week {top['week']} had the {'lowest' if spec.order == 'asc' else 'highest'} {m['label']}{scope}: "
                   f"{fmt(top['value'], unit)}.")
            if ch is not None:
                txt += f" That is {fmt(abs(ch), unit)} ({pct * 100:+.2f}%) {'below' if ch < 0 else 'above'} the previous week ({fmt(top['prev_week_value'], unit)})."
            return Result(txt, top["week"], sql, rows, None)
        if spec.limit == 1 and spec.order:
            top = rows[0]
            full = df_rows(run_sql(compile_sql(Spec(**{**spec.__dict__, "limit": None}))))
            ties = [r for r in full if r["value"] == top["value"]]
            val = top[g]
            if isinstance(val, str) and "T00:00:00" in val: val = val.split("T")[0]
            if len(ties) > 1:
                txt = (f"It's a tie: {len(ties)} {plural(g)} share the {'lowest' if spec.order == 'asc' else 'highest'} {m['label']}{scope} "
                       f"({fmt(top['value'], unit)}): {', '.join(lab(r) for r in ties[:10])}.")
                return Result(txt, None if len(ties) == len(full) else val, sql, full, None)
            txt = f"{lab(top)[0].upper() + lab(top)[1:]} has the {'lowest' if spec.order == 'asc' else 'highest'} {m['label']}{scope}: {fmt(top['value'], unit)}."
            return Result(txt, val, sql, rows, None)
        listed = "; ".join(f"{lab(r)}: {fmt(r['value'], unit)}" for r in rows[:10])
        more = f" (showing 10 of {len(rows)})" if len(rows) > 10 else ""
        head = f"{m['label']}{scope} by {g}"
        if spec.order:
            head = f"{'Bottom' if spec.order == 'asc' else 'Top'} {len(rows) if spec.limit else ''} {plural(g)} by {m['label']}{scope}".replace("  ", " ")
        chart = {"type": "line" if g in ("week", "date", "month") else "bar",
                 "x": [str(r[g]) for r in rows], "y": [r["value"] for r in rows], "title": f"{m['label']} by {g}"}
        val = rows[0][g] if spec.order else None
        return Result(f"{head}: {listed}{more}.", val, sql, rows, chart)
    v = df.iloc[0]["value"]
    txt = f"{m['label']}{scope}: {fmt(v, unit)}."
    if spec.metric == "roas":
        txt += (" This is the naive (sales) ROAS: GMV of orders with a Boost click in the previous 24h divided by spend. "
                f"Our difference-in-differences estimate of incremental ROAS is only about {CAUSAL['window_summary']['incremental_roas']:.2f}x.")
    if spec.metric == "ctr" and not spec.filters:
        vv = run_sql(compile_sql(Spec(metric="viewable_ctr"))).iloc[0]["value"]
        txt += f" (Clicks / impressions served. On viewable impressions it is {fmt(vv, 'ratio')}.)"
    if spec.metric == "ad_spend" and not spec.filters:
        txt += " (Excludes 368 clicks dated outside their campaign window, Rs 3,561; including them: Rs 7,774,394.)"
    return Result(txt, v, sql, [{"value": clean_value(v)}], None)

def describe_scope(spec: Spec):
    bits = []
    for d, v in spec.filters.items():
        if d == "post_launch": bits.append("after launch" if v[0] else "before launch"); continue
        if d == "week": bits.append("week " + ", ".join(str(x) for x in v)); continue
        if d == "month":
            import calendar
            bits.append(", ".join(calendar.month_name[int(x[-2:])] for x in v)); continue
        bits.append(", ".join(str(x) for x in v))
    if spec.week_range: bits.append(f"weeks {spec.week_range[0]}-{spec.week_range[1]}")
    if spec.date_range: bits.append(f"{spec.date_range[0]} to {spec.date_range[1]}")
    return (" in " + ", ".join(bits)) if bits else ""

# --------------------------------------------------------------------------------------- 2. curated intents
def curated(q: str) -> Result | None:
    # incrementality / causal
    if re.search(r"incremental|incrementality|\biroas\b|true roas|real roas|causal|would have (happened|got|gotten|come) anyway|actually work|really work|is boost (worth|working|effective)|lift from boost|extra orders", q):
        ws, late = CAUSAL["window_summary"], CAUSAL["late_window_summary"]
        sql = ("-- Difference-in-differences panel (analysis/incrementality.py fits restaurant + week fixed effects on this)\n"
               "select restaurant_id, rollout_cohort, week_num, delivered_orders, gmv_inr, attributed_gmv_inr, spend_inr\n"
               "from agg_restaurant_week where is_advertiser and week_num <= 16")
        if re.search(r"orders|lift|extra", q) and not re.search(r"roas|return", q):
            txt = (f"Boost added about {ws['incremental_orders']:,.0f} delivered orders (95% CI {ws['incremental_orders_ci95'][0]:,.0f} to "
                   f"{ws['incremental_orders_ci95'][1]:,.0f}) at early-city advertisers in weeks 9-16, a {ws['lift_pct'] * 100:.1f}% lift. "
                   f"Sales attributed {ws['attributed_orders']:,} orders to Boost in the same period, so only about "
                   f"{ws['share_of_attributed_orders_that_are_incremental'] * 100:.0f}% of attributed orders were truly extra. "
                   "Method: difference-in-differences, early vs late rollout cities, advertisers only.")
            return Result(txt, round(ws["incremental_orders"]), sql)
        txt = (f"Incremental ROAS is about {ws['incremental_roas']:.2f}x (95% CI {ws['incremental_roas_ci95'][0]:.2f}x to "
               f"{ws['incremental_roas_ci95'][1]:.2f}x) vs a naive ROAS of {ws['naive_roas']:.2f}x for the same restaurants and weeks. "
               f"The late-city rollout replicates it: {late['incremental_roas']:.2f}x incremental vs {late['naive_roas']:.2f}x naive. "
               "So each Rs 1 of Boost spend creates roughly Rs 0.4-0.5 of GMV that would not have happened anyway. "
               "Method: difference-in-differences on the staggered rollout (pre-trends flat, p = "
               f"{CAUSAL['pretrend_joint_f_test_p']:.2f}).")
        return Result(txt, round(ws["incremental_roas"], 4), sql)
    # week-21 root cause
    if re.search(r"\b(why|cause|caused|reason|root cause|explain|what happened)\b", q) and re.search(r"dip|drop|fall|fell|decline|down|week\s*21|kolkata", q):
        rc = ROOTCAUSE
        sql = ("select platform, app_version, count(*) as attempts, count(*) filter (where status = 'payment_failed') as payment_failed,\n"
               "       avg((status = 'payment_failed')::int) as payment_fail_rate, sum(gmv_inr) as gmv\n"
               "from fct_orders where city = 'Kolkata' and week_num = 21 group by 1, 2 order by 1, 2")
        df = run_sql(sql)
        im = rc["impact"]["method_a_counterfactual_conversion"]
        txt = (f"Kolkata GMV fell {abs(rc['kolkata']['change_pct']) * 100:.1f}% in week 21 (24-30 Aug) vs week 20. Cause: Android app 7.4.0, "
               f"released only in Kolkata on 24 Aug, broke UPI payments (UPI failure rate {rc['app_740_fail_rate_by_payment_method']['UPI'] * 100:.0f}% vs ~1.5% normally). "
               f"Traffic and order value barely moved; {rc['kolkata']['share_of_drop']['conversion'] * 100:.0f}% of the drop is conversion. "
               f"Hotfix 7.4.1 on 30 Aug fixed it. Impact: about {im['lost_orders']:,.0f} lost orders, Rs {im['lost_gmv_inr'] / 1e5:.1f} lakh GMV. "
               "Heavy rain the same week is a coincidence: rain normally raises orders.")
        return Result(txt, "Android app 7.4.0 UPI payment failures", sql, df_rows(df))
    # share of orders / GMV that came from ads
    if re.search(r"(share|percent|percentage|%|proportion|fraction|how much)\b.*\b(orders?|gmv)\b.*\b(ads?|boost|attributed|advertis)", q):
        spec = parse(q) or Spec(metric="orders")
        is_gmv = bool(re.search(r"\bgmv\b", q))
        spec.metric = "attributed_gmv_share" if is_gmv else "attributed_order_share"
        r = answer_spec(spec, q)
        r.answer += " (Attributed = a Boost click by the same customer on the same restaurant in the 24h before the order. Most of these orders would have happened anyway: see incremental ROAS.)"
        return r
    # Q13 top x% share of spend
    mt = re.search(r"top\s*(\d{1,2})\s*(?:%|percent|per cent)", q)
    if mt and re.search(r"spend|spent|ad|advertis", q):
        p = int(mt.group(1)) / 100
        sql = (f"with s as (select restaurant_id, sum(cost_inr) spend from fct_ad_clicks group by 1),\n"
               f"     r as (select *, row_number() over (order by spend desc) rk, count(*) over () n from s)\n"
               f"select sum(spend) filter (where rk <= ceil(n * {p})) / sum(spend) as share, ceil(max(n) * {p}) as top_n, max(n) as advertisers from r")
        r = run_sql(sql).iloc[0]
        return Result(f"The top {mt.group(1)}% of advertisers ({int(r.top_n)} of {int(r.advertisers)} restaurants) account for "
                      f"{r.share * 100:.2f}% of all Boost ad spend.", r.share, sql)
    # Q15 customers who clicked then ordered
    if re.search(r"customers?|users?|people", q) and re.search(r"click", q) and re.search(r"order", q) and re.search(r"then|after|and (then )?order|went on|subsequently", q):
        sql = ("select (select count(distinct customer_id) from fct_orders where is_attributed and is_delivered) as customers_within_24h,\n"
               "       (select count(distinct o.customer_id) from fct_orders o\n"
               "          join (select customer_id, restaurant_id, min(click_ts) first_click from fct_ad_clicks group by 1, 2) f using (customer_id, restaurant_id)\n"
               "         where o.is_delivered and o.order_ts >= f.first_click) as customers_any_time_after")
        r = run_sql(sql).iloc[0]
        return Result(f"{int(r.customers_within_24h):,} distinct customers clicked a Boost ad and then placed a delivered order at that same "
                      f"restaurant within 24 hours (our attribution window). With no time limit it is {int(r.customers_any_time_after):,}.",
                      int(r.customers_within_24h), sql)
    # Q4 share of clicks that led to an order
    if re.search(r"clicks?", q) and re.search(r"(led|lead|leads|result|resulted|turned|convert|converted|ended)\b.*\border", q) and not re.search(r"customer|user", q):
        spec = parse(q) or Spec(metric="conversion_rate")
        spec.metric = "conversion_rate"
        return answer_spec(spec, q)
    # Q11 cancelled and payment failed
    if re.search(r"cancel", q) and re.search(r"payment|fail", q):
        sql = ("select avg((status = 'cancelled')::int) as cancelled_share, avg((status = 'payment_failed')::int) as payment_failed_share, count(*) as order_attempts\nfrom fct_orders")
        spec = parse(q)
        if spec:
            spec.filters.pop("status", None)
            if spec.filters or spec.week_range or spec.date_range:
                sql += where_clause("fct_orders", spec)
        r = run_sql(sql).iloc[0]
        return Result(f"Of {int(r.order_attempts):,} order attempts, {r.cancelled_share * 100:.2f}% were cancelled and "
                      f"{r.payment_failed_share * 100:.2f}% failed at payment.", r.cancelled_share, sql)
    # Q9 AOV at Boost vs non-Boost restaurants
    if re.search(r"\baov\b|average order value|order value|basket", q) and re.search(r"boost|advertis|ran ads|run ads", q):
        sql = ("select r.is_advertiser, o.is_post_launch, count(*) as delivered_orders, avg(o.items_value_inr) as aov\n"
               "from fct_orders o join dim_restaurant r using (restaurant_id)\nwhere o.is_delivered group by 1, 2 order by 2, 1")
        df = run_sql(sql)
        g = {(bool(a), bool(b)): v for a, b, v in zip(df.is_advertiser, df.is_post_launch, df.aov)}
        post_diff = g[(True, True)] - g[(False, True)]
        did_sql = ("select r.is_advertiser, avg(o.items_value_inr) filter (where o.is_post_launch) - avg(o.items_value_inr) filter (where not o.is_post_launch) as aov_change\n"
                   "from fct_orders o join dim_restaurant r using (restaurant_id) where o.is_delivered group by o.restaurant_id, r.is_advertiser")
        dd = run_sql(did_sql).dropna()
        a_, b_ = dd[dd.is_advertiser].aov_change, dd[~dd.is_advertiser].aov_change
        did = a_.mean() - b_.mean(); se = (a_.var() / len(a_) + b_.var() / len(b_)) ** .5
        txt = (f"No. After launch, AOV is Rs {g[(True, True)]:.2f} at restaurants that ran Boost vs Rs {g[(False, True)]:.2f} at the others "
               f"(difference Rs {post_diff:+.2f}). Boost restaurants already had a higher AOV before launch (Rs {g[(True, False)]:.2f} vs "
               f"Rs {g[(False, False)]:.2f}), so I also compared each restaurant with itself before and after launch: Boost restaurants' AOV "
               f"changed by Rs {did:+.2f} relative to the others (95% CI Rs {did - 1.96 * se:+.2f} to Rs {did + 1.96 * se:+.2f}), i.e. no real effect.")
        return Result(txt, round(post_diff, 2), sql + ";\n-- before/after per restaurant:\n" + did_sql, df_rows(df))
    # Q2 restaurants that ran Boost
    if re.search(r"(how many|number of|count)\b.*\brestaurants?\b", q) and re.search(r"boost|advertis|ran ads|run ads|campaign", q) and not re.search(r"which|by city|per city|each city|by cuisine", q):
        spec = parse(q) or Spec(metric="advertisers")
        spec.metric = "advertisers"
        r = answer_spec(spec, q)
        r.answer = r.answer.replace("Advertising restaurants", "Restaurants that ran Boost at least once")
        return r
    return None

# --------------------------------------------------------------------------------------- 4. ambiguity
def ambiguity(q: str, spec: Spec | None):
    if re.search(r"\brevenue\b", q) and not re.search(r"attributed|ad revenue|order|gmv|boost revenue|driven by|from ads|incremental", q):
        return ("Do you mean GMV (the value of delivered orders, what restaurants sell) or Boost ad revenue "
                "(what restaurants paid Tomato for clicks)? And should it be all orders or only orders attributed to ads?")
    if spec is None and re.search(r"\b(best|worst|top|performing|performance|doing|good|bad|winning|struggling)\b", q):
        return ("What should I rank by? For example GMV, delivered orders, ad spend, CTR, click conversion rate or ROAS. "
                "Which metric should I use, and for which city or period?")
    if spec is None and re.search(r"\b(roi|return)\b", q):
        return ("Do you want the naive ROAS the sales team reports (24h last-click, about 3.1x) or the incremental ROAS "
                "from the rollout experiment (about 0.4x)?")
    if spec and spec.metric in ("conversion_rate",) and re.search(r"\bconversion\b", q) and re.search(r"\b(app|session|traffic|funnel|visit)\b", q):
        spec.metric = "session_conversion"
    if spec and re.search(r"\b(this|last|previous|current)\s+(month|quarter|year)\b", q):
        return "The data covers 6 Apr to 4 Oct 2026. Which month or weeks do you mean (for example 'September' or 'weeks 20-24')?"
    return None

# --------------------------------------------------------------------------------------- 5. LLM fallback
def schema_text():
    lines = []
    for t in ["fct_orders", "fct_ad_clicks", "fct_ad_impressions", "fct_sessions", "dim_campaign", "dim_restaurant", "dim_city", "agg_city_day"]:
        cols = run_sql(f"describe {t}")[["column_name", "column_type"]].values.tolist()
        lines.append(f"{t}({', '.join(f'{c} {ty}' for c, ty in cols)})")
    return "\n".join(lines)

def llm_answer(q: str) -> Result | None:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    import httpx
    metrics = "\n".join(f"- {n}: {m['description']} SQL: " + "; ".join(f"{c['agg']} from {c['table']}" for c in m["components"].values())
                        + f" -> {m['expr']}" for n, m in SEM["metrics"].items())
    prompt = f"""You are a careful analytics engineer. Write ONE DuckDB SELECT query that answers the question using ONLY these tables:
{schema_text()}

Metric definitions (use them exactly):
{metrics}
Rules: {SEM['week_definition']} Data window {SEM['data_window']}. GMV is gmv_inr (already 0 for non-delivered orders).
Cities: Bengaluru, Hyderabad, Pune, Chennai (Boost from 2026-06-01), Mumbai, Delhi, Kolkata, Ahmedabad, Jaipur (Boost from 2026-07-27).
Never modify data. If the question is ambiguous or cannot be answered from these tables, ask a short clarifying question instead.
Return JSON only: {{"action": "sql" | "clarify", "sql": "...", "clarify": "...", "answer_template": "one sentence using {{value}} for the headline number/label"}}
Question: {q}"""
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    try:
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       params={"key": key}, timeout=25,
                       json={"contents": [{"parts": [{"text": prompt}]}],
                             "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}})
        r.raise_for_status()
        out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    except Exception:
        return None
    if out.get("action") == "clarify":
        return Result(out.get("clarify") or "Could you rephrase the question with a metric and a time period?", None, "", kind="clarify")
    sql = (out.get("sql") or "").strip().rstrip(";")
    ok, why = validate_sql(sql)
    if not ok:
        return Result(f"I could not answer that safely ({why}). Could you rephrase it?", None, "", kind="clarify")
    df = run_sql(sql + ("" if re.search(r"\blimit\b", sql, re.I) else " limit 200"))
    val = df.iloc[0, -1] if len(df) == 1 else (df.iloc[0, 0] if len(df) else None)
    tmpl = out.get("answer_template") or "Result: {value}"
    v = clean_value(val)
    vs = f"{v:,.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else (f"{v:,}" if isinstance(v, int) else str(v))
    chart = None
    if len(df) > 1 and df.shape[1] >= 2:
        chart = {"type": "bar", "x": [str(x) for x in df.iloc[:, 0]], "y": [clean_value(y) for y in df.iloc[:, -1]], "title": q}
    return Result(tmpl.replace("{value}", vs) + " (LLM-generated SQL, check before relying on it.)", v, sql, df_rows(df), chart)

def validate_sql(sql: str):
    try:
        stmts = sqlglot.parse(sql, read="duckdb")
    except Exception as e:
        return False, f"unparseable SQL: {e}"
    if len(stmts) != 1 or stmts[0] is None:
        return False, "only one statement allowed"
    s = stmts[0]
    if not isinstance(s, (exp.Select, exp.Union, exp.With)) and not s.find(exp.Select):
        return False, "only SELECT queries are allowed"
    for bad in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command, exp.Merge):
        if s.find(bad):
            return False, "write operations are not allowed"
    ctes = {c.alias_or_name for c in s.find_all(exp.CTE)}
    for t in s.find_all(exp.Table):
        if t.name and t.name not in ALLOWED_TABLES and t.name not in ctes:
            return False, f"unknown table {t.name}"
    return True, ""

# --------------------------------------------------------------------------------------- entry point
def ask(question: str) -> Result:
    q = " ".join((question or "").lower().replace("?", " ").replace("’", "'").split())
    if not q:
        return Result("Please ask a question about Boost ads, orders or GMV.", None, "", kind="clarify")
    if is_write(q):
        return Result(REFUSE_MSG, None, "", kind="refuse")
    if re.search(r"\b(hi|hello|hey|help|what can you do)\b", q) and len(q.split()) <= 5:
        return Result("Ask me about GMV, orders, AOV, ad spend, clicks, CTR, conversion, ROAS (naive or incremental), by city, "
                      "cuisine, restaurant, week or month. Example: 'Which city has the highest CTR?'", None, "", kind="clarify")
    wk = [int(x) for x in re.findall(r"\b(?:week|wk)\s*#?\s*(\d{1,3})\b", q)]
    if any(w < 1 or w > 26 for w in wk):
        return Result("The data covers weeks 1-26 only (week 1 = 6-12 Apr 2026, week 26 = 28 Sep-4 Oct 2026). Which week did you mean?", None, "", kind="clarify")
    try:
        r = curated(q)
        if r: return r
        if re.search(r"\b(average|avg|mean|typical)\b.*\bper\s+(restaurant|customer|campaign|day|week|city|order|click|advertiser)\b", q) and not re.search(r"order value|aov|cost per click|cpc", q):
            r = llm_answer(q)
            if r: return r
            return Result("I can give totals, rates and breakdowns (for example 'GMV by restaurant in Pune'), but 'average per restaurant/day' "
                          "isn't supported by my semantic layer yet. Do you want the total, or the breakdown?", None, "", kind="clarify")
        spec = parse(q)
        amb = ambiguity(q, spec)
        if amb:
            return Result(amb, None, "", kind="clarify")
        if spec:
            return answer_spec(spec, q)
    except ValueError as e:
        return Result(f"I can't break that down that way: {e}. Try a different breakdown or metric.", None, "", kind="clarify")
    r = llm_answer(q)
    if r: return r
    return Result("I'm not sure what you're asking. Which metric do you want (GMV, orders, AOV, ad spend, clicks, CTR, "
                  "conversion rate, ROAS), and for which city, cuisine or period?", None, "", kind="clarify")
