# AI analyst: design, safety and accuracy

**Live:** `/analyst` (chat page) and `POST /api/ask` (the test hook).

```
POST /api/ask   {"question": "Which city has the highest CTR?"}
-> {"answer": "Ahmedabad has the highest CTR: 3.33%.", "value": "Ahmedabad", "sql": "with t0 as (...) select ..."}
```

## How a question is answered (`app/agent.py`)

1. **Safety check.** Anything that would change data (delete, update, drop table, insert, "set X to Y", "mark as delivered"...) is refused. The database connection is also opened **read-only**, so even a bad query can't write.
2. **Curated intents.** The most-asked business questions (the 15 questions, incremental ROAS, the week-21 dip, "share of orders from ads") run fixed, reviewed SQL, so they always match the answer table.
3. **Semantic-layer compiler.** For everything else it finds:
   - the **metric** (from synonyms in `semantic/metrics.yml`, e.g. "click-through rate" means `ctr`)
   - **filters** (city, cuisine, platform, month, week, app version, payment method, campaign objective, restaurant ID, before/after launch)
   - the **breakdown** ("by city", "which week", "top 5 restaurants")
   - the **ranking** (highest/lowest, top N)
   - **comparisons** ("week 21 vs week 20")

   It then compiles SQL from the YAML metric definitions. Because it is deterministic, the same question always gives the same SQL and the same number as the dashboards.
4. **Ask back when unclear.** "Revenue" (GMV or ad revenue?), "best/performing" with no metric, "ROI" (naive or incremental?), "this month" (the data ends 4 Oct), weeks outside 1-26, and "average per restaurant" all get a clarifying question instead of a guess.
5. **LLM fallback (optional).** If the compiler can't parse a question and `GEMINI_API_KEY` is set, Gemini writes SQL from the same semantic layer. The SQL is checked with `sqlglot` (one SELECT only, known tables only, no write statements) before it runs read-only. Without a key, the analyst asks the user to rephrase instead.

Every answer includes the number (`value`), the SQL (`sql`), and in the chat page a chart when the answer is a breakdown or trend.

## Accuracy

`python eval/run_eval.py` runs 20 test questions (`eval/test_questions.yaml`): 17 numeric or label questions, 1 refusal and 2 ambiguous questions. The expected answers come from **independent hand-written SQL**, not from the agent. To test the live site: `python eval/run_eval.py https://<your-app>`.

**Result: 20/20** (see `eval/results.json`). The hidden questions will be harder than this test set, so read the failures below.

## Wrong answers found during testing (and fixed)

| Question | What went wrong | Fix |
|---|---|---|
| "What is the ROAS of Boost the way sales measures it?" | Returned **total GMV**. "sales" was listed as a synonym for GMV and was a longer match than "roas". | Removed the ambiguous synonym; a metric named in the question now wins. |
| "Why did GMV **drop** in Kolkata in week 21?" | **Refused** as a write request, because "drop" matched `DROP`. | `drop` is only treated as a write in `drop table/column/rows...`. |
| "Top 5 restaurants by ad spend" | Ranked restaurants by "number of restaurants" (every value = 1). | A metric after "by" wins, and entity-count metrics lose to any other metric. |
| "What was the conversion rate for Chinese restaurants?" | Broke the answer down by restaurant instead of giving one number. | Breakdowns now need an explicit cue ("by", "which", "per", "top N"). |
| "After launch, is AOV different at Boost restaurants?" | A first version reported a -Rs 19 drop from an order-weighted comparison. That was a mix effect: comparing each restaurant with itself, it is -Rs 1.1 (not significant). | The answer now uses the per-restaurant before/after comparison. |

## Known limits

- "Average X per restaurant/day" isn't in the semantic layer, so it asks back (or uses the LLM if a key is set).
- Incremental ROAS is a pre-computed causal estimate (`analysis/incrementality.py`), not a live query. It can't be re-cut by any filter on the fly.
- The LLM fallback can still write SQL that is valid but wrong. That's why its answers say "LLM-generated SQL, check before relying on it".
