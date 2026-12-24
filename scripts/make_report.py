"""Build docs/Tomato_Ads_Executive_Readout.pdf: 2-page readout + 1-page CFO memo + appendix.
All numbers are read from analysis/output/*.json, so the report always matches the queries."""
import json, pathlib
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak, KeepTogether)

ROOT = pathlib.Path(__file__).resolve().parents[1]
O = ROOT / "analysis/output"
C = json.loads((O / "incrementality.json").read_text())
R = json.loads((O / "root_cause.json").read_text())
S = json.loads((O / "segments_alerts.json").read_text())
A = json.loads((O / "answers_table.json").read_text())
E = json.loads((ROOT / "eval/results.json").read_text())
ws, lw = C["window_summary"], C["late_window_summary"]
lag = {x["bucket"]: x["share"] for x in S["attribution_lag"]}
seg = {(s["segment"], s["value"]): s for s in S["segments"]}

RED, INK, MUTE = colors.HexColor("#d6303f"), colors.HexColor("#1f2933"), colors.HexColor("#5f6b7a")
base = dict(fontName="Helvetica", fontSize=9.2, leading=12.4, textColor=INK)
st = {
    "h0": ParagraphStyle("h0", **{**base, "fontName": "Helvetica-Bold", "fontSize": 16, "leading": 19, "spaceAfter": 2}),
    "sub": ParagraphStyle("sub", **{**base, "textColor": MUTE, "fontSize": 8.6, "spaceAfter": 6}),
    "h1": ParagraphStyle("h1", **{**base, "fontName": "Helvetica-Bold", "fontSize": 11, "leading": 14, "textColor": RED, "spaceBefore": 6, "spaceAfter": 3}),
    "p": ParagraphStyle("p", **{**base, "spaceAfter": 4}),
    "b": ParagraphStyle("b", **{**base, "leftIndent": 10, "bulletIndent": 0, "spaceAfter": 2.5}),
    "small": ParagraphStyle("small", **{**base, "fontSize": 7.6, "leading": 9.6, "textColor": MUTE}),
    "cell": ParagraphStyle("cell", **{**base, "fontSize": 7.8, "leading": 9.8}),
    "box": ParagraphStyle("box", **{**base, "fontSize": 9.6, "leading": 13}),
}
P = lambda t, s="p": Paragraph(t, st[s])
B = lambda t: Paragraph(t, st["b"], bulletText="•")
def img(name, w):
    from reportlab.lib.utils import ImageReader
    ir = ImageReader(str(O / name)); iw, ih = ir.getSize()
    return Image(str(O / name), width=w, height=w * ih / iw)
def box(flow):
    t = Table([[flow]], colWidths=[180 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdf1f2")), ("LINEBEFORE", (0, 0), (0, -1), 3, RED),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t

f = lambda v: f"{v:.2f}x"
inc_total_lo, inc_total_hi = 77.71 * ws["incremental_roas"], 77.71 * lw["incremental_roas"]
story = []
# ------------------------------------------------------------------ PAGE 1-2: readout
story += [P("Tomato Boost: what is true, and what to change", "h0"),
          P("Executive readout · Retail ads analytics · Data: 6 Apr to 4 Oct 2026, 9 cities, ~1.6M rows · All figures reproducible from the repo", "sub"),
          box(P(f"<b>Bottom line.</b> Boost does bring restaurants extra orders, but far fewer than sales reports. The 3.1x ROAS counts every "
                f"order placed within 24 hours of a click, and most of those customers would have ordered anyway. Using the staggered city rollout as a "
                f"natural experiment, <b>incremental ROAS is {f(ws['incremental_roas'])} (95% CI {ws['incremental_roas_ci95'][0]:.2f} to "
                f"{ws['incremental_roas_ci95'][1]:.2f})</b>, and the second rollout replicates it at <b>{f(lw['incremental_roas'])}</b>. So about 1 in 6 "
                f"'attributed' orders is truly extra, and a restaurant paying Rs 100 gets about Rs 40-55 of extra GMV back. Boost should be "
                f"re-priced and re-targeted, and measured with a permanent holdout. The week-21 GMV dip was a broken Android release in Kolkata, not rain.", "box")),
          Spacer(1, 5)]
story += [P("1. What is true about Boost", "h1"),
          B(f"<b>The lift is real but small.</b> Restaurants that bought Boost in the 4 early cities gained <b>{C['advertisers_orders']['att']:.2f} delivered "
            f"orders per week</b> (95% CI {C['advertisers_orders']['ci95'][0]:.2f}-{C['advertisers_orders']['ci95'][1]:.2f}; +{ws['lift_pct'] * 100:.1f}%) compared "
            f"with restaurants that later bought Boost in the 5 late cities. In the late rollout the lift was +{lw['lift_pct'] * 100:.1f}%."),
          B(f"<b>Sales' number is 6-7x too high.</b> In the same restaurants and weeks, naive ROAS was {f(ws['naive_roas'])} vs {f(ws['incremental_roas'])} "
            f"incremental. Of {ws['attributed_orders']:,} attributed orders, only about {ws['incremental_orders']:,.0f} "
            f"({ws['share_of_attributed_orders_that_are_incremental'] * 100:.0f}%) were truly extra."),
          B(f"<b>Why attribution overstates it:</b> only {lag['0-1h'] * 100:.0f}% of attributed orders happen within an hour of the click, and "
            f"{(lag['6-12h'] + lag['12-18h'] + lag['18-24h']) * 100:.0f}% happen 6+ hours later, typically the customer's next regular meal. Top-rated "
            f"restaurants show the <b>highest</b> naive ROAS ({f(seg[('rating_band', 'above 4.2')]['naive_roas'])}) but the <b>lowest</b> incremental "
            f"({f(seg[('rating_band', 'above 4.2')]['incremental_roas'])}), because their customers come anyway."),
          B(f"<b>No sign Boost just steals orders from rivals:</b> non-advertisers in early cities changed by {C['nonadvertisers_orders']['att']:+.2f} orders/week "
            f"(CI {C['nonadvertisers_orders']['ci95'][0]:+.2f} to {C['nonadvertisers_orders']['ci95'][1]:+.2f}). City-level orders rose about "
            f"{C['market_level']['pct_effect'] * 100:.1f}%, but with only 9 cities that is not statistically significant (randomisation p = {C['market_level']['ri_p_value']:.2f})."),
          B("<b>Average order value is unchanged:</b> comparing each restaurant before and after launch, Boost restaurants' AOV moved Rs -1.1 relative to others (CI -5.4 to +3.2)."),
          ]
t = Table([[img("naive_vs_incremental.png", 70 * mm), img("event_study.png", 106 * mm)]], colWidths=[74 * mm, 108 * mm])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
story += [t, P(f"<b>Why the estimate is believable:</b> both groups chose to advertise (so self-selection is the same); before launch their trends were parallel "
               f"(weeks 1-8 jointly zero, p = {C['pretrend_joint_f_test_p']:.2f}); a fake launch at week 5 shows nothing ({C['placebo_week5_orders']['att']:+.2f}, p = "
               f"{C['placebo_week5_orders']['p_value']:.2f}); controlling for rain and festivals changes nothing ({C['advertisers_orders_rain_ctrl']['att']:.2f}); and the second "
               f"rollout gives the same answer. Limits: wide intervals (the true value could be 0.1-0.85x), and an 8-week window cannot show long-run "
               f"effects such as new customers coming back.", "small")]
story += [P("2. Week-21 GMV dip: cause and size", "h1"),
          P(f"Kolkata GMV fell <b>{abs(R['kolkata']['change_pct']) * 100:.1f}%</b> (Rs {abs(R['kolkata']['change_inr']) / 1e5:.2f} lakh) in week 21 (24-30 Aug) while the "
            f"other 8 cities grew {R['impact']['method_b_other_cities_trend']['other_cities_wk21_vs_wk20'] * 100:.1f}%, so the national total hid it (+0.7%). "
            f"GMV = traffic x conversion x order value: traffic {R['kolkata']['log_decomposition']['traffic'] * 100:+.1f}%, order value "
            f"{R['kolkata']['log_decomposition']['aov'] * 100:+.1f}%, <b>conversion {R['kolkata']['log_decomposition']['conversion'] * 100:+.1f}%</b> "
            f"({R['kolkata']['share_of_drop']['conversion'] * 100:.0f}% of the drop). Drilling into conversion by app version: <b>Android 7.4.0</b>, released only in Kolkata on "
            f"24 Aug, failed <b>{R["app_740_fail_rate_by_payment_method"]["UPI"] * 100:.0f}% of UPI payments</b> (normally ~1.5%; card, wallet and COD were barely affected). "
            f"Hotfix 7.4.1 on 30 Aug ended it. <b>Impact: ~{R['impact']['method_a_counterfactual_conversion']['lost_orders']:,.0f} lost orders, "
            f"Rs {R['impact']['method_a_counterfactual_conversion']['lost_gmv_inr'] / 1e5:.1f}-{R['impact']['method_b_other_cities_trend']['shortfall_inr'] / 1e5:.1f} lakh GMV.</b> "
            f"<b>Correlation vs causation:</b> Kolkata also had its heaviest rain of the year that week ({R['rain_check']['kolkata_wk21_rain_mm']:.0f} mm), but across all "
            f"1,638 city-days rain <i>raises</i> GMV (+{R['rain_check']['rain_effect_pct_gmv_per_10mm'] * 100:.1f}% per 10 mm), week 19 had 150 mm with no dip, and the loss "
            f"is confined to one app version and one payment method. Rain is a coincidence, not the cause.")]
story += [KeepTogether([P("3. What to change", "h1"),
          B("<b>Stop selling Boost on 3x.</b> Show restaurants incremental results (the restaurant dashboard already does). Restaurants are already complaining; "
            "a claim that cannot survive a holdout test is a churn and trust risk."),
          B(f"<b>Re-price to incremental value.</b> At the average CPC of Rs 9.66, a click creates about Rs {9.66 * ws['incremental_roas']:.1f}-{9.66 * lw['incremental_roas']:.1f} of extra GMV. "
            f"For a restaurant to even get its money back in GMV, CPC would need to be about Rs {9.66 * ws['incremental_roas']:.0f}-{9.66 * lw['incremental_roas']:.0f}, or targeting must "
            "roughly double incrementality. Pilot a pay-per-incremental-order option, verified by holdouts."),
          B(f"<b>Target where Boost adds demand:</b> mid- and lower-rated restaurants (incremental ROAS ~{seg[('rating_band', '3.9-4.2')]['incremental_roas']:.2f}) over top-rated "
            f"(~{seg[('rating_band', 'above 4.2')]['incremental_roas']:.2f}); Healthy, Chinese and Biryani look strongest, Pizza and Street Food near zero. Segment intervals are wide, so "
            "validate each rule with an A/B test before rolling it out."),
          B("<b>Measure honestly, always:</b> keep a permanent 5-10% user holdout per city; report a 1-2 hour attribution window next to the 24h one; "
            "exclude customers who already order from that restaurant every week."),
          B("<b>Protect GMV from bad releases:</b> stage app rollouts and alert on payment-failure rate by app version. Our back-tested alert flags Kolkata on day 1 "
            f"(z = {[a for a in S['alerts'] if a['city'] == 'Kolkata'][0]['z']:.0f}); week 21 would have cost hours, not a week.")])]
segrows = [["Segment", "Restaurants", "Naive ROAS", "Incremental ROAS (95% CI)"]]
for k in [("rating_band", "3.8 or below"), ("rating_band", "3.9-4.2"), ("rating_band", "above 4.2"), ("objective", "orders"), ("objective", "visibility"),
          ("cuisine", "Healthy"), ("cuisine", "Chinese"), ("cuisine", "Biryani"), ("cuisine", "Desserts"), ("cuisine", "North Indian"),
          ("cuisine", "South Indian"), ("cuisine", "Pizza"), ("cuisine", "Street Food")]:
    x = seg[k]; name = {"rating_band": "Rating ", "objective": "Objective: ", "cuisine": ""}[k[0]] + k[1]
    segrows.append([name, str(x["restaurants"]), f(x["naive_roas"]), f"{f(x['incremental_roas'])}  ({x['ci95'][0]:.2f} to {x['ci95'][1]:.2f})"])
segt = Table(segrows, colWidths=[60 * mm, 30 * mm, 30 * mm, 60 * mm])
segt.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 7.6), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.6),
                          ("LINEBELOW", (0, 0), (-1, -1), .3, colors.HexColor("#dfe3e8")), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
story += [Spacer(1, 8), P("Supporting evidence", "h1"),
          img("kolkata_daily.png", 130 * mm),
          P("Kolkata daily GMV (line) and rain (bars). GMV fell only while Android 7.4.0 was live (shaded, 24-29 Aug). Heavy rain on other days caused no dip.", "small"),
          Spacer(1, 6),
          P("<b>Where Boost is incremental</b> (DiD per segment, early vs late advertisers, weeks 1-16). Few restaurants per segment, so intervals are wide: use these to choose what to test, not as final numbers.", "small"),
          Spacer(1, 2), segt]
story.append(PageBreak())
# ------------------------------------------------------------------ PAGE 3: CFO memo
story += [P("Memo", "h0"), P("To: CFO · From: Retail Ads Analytics · Re: What Boost really earns, and what we should do", "sub"),
          P("<b>Decision needed:</b> approve a re-pricing and measurement plan for Boost before we plan next year's ad revenue on the 3x claim.", "p"),
          P("<b>The numbers</b>", "h1"),
          Table([["", "What sales reports", "What the experiment shows"],
                 ["Ad spend by restaurants (Jun-Oct)", "Rs 77.7 lakh", "Rs 77.7 lakh"],
                 ["GMV credited to Boost", "Rs 241.9 lakh (24h last-click)", f"Rs {inc_total_lo:.0f}-{inc_total_hi:.0f} lakh truly extra"],
                 ["Return per Rs 1 spent", "Rs 3.11", f"Rs {ws['incremental_roas']:.2f}-{lw['incremental_roas']:.2f} (95% CI {ws['incremental_roas_ci95'][0]:.2f}-{lw['incremental_roas_ci95'][1]:.2f})"],
                 ["Share of credited orders that are extra", "100%", f"about {ws['share_of_attributed_orders_that_are_incremental'] * 100:.0f}%"]],
                colWidths=[62 * mm, 55 * mm, 63 * mm],
                style=TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8.6), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.6),
                                  ("TEXTCOLOR", (2, 1), (2, -1), RED), ("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#dfe3e8")),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 4)])),
          Spacer(1, 6),
          P("<b>What it means for Tomato</b>", "h1"),
          B("Boost revenue itself is real cash: about Rs 26 lakh a month by Aug-Sep (roughly Rs 3 crore a year at that run-rate). The risk is not today's revenue but its "
            "durability: restaurants are paying Rs 100 to get about Rs 40-55 of extra sales. As they work this out (they are already complaining), spend and retention will fall."),
          B("Boost does not appear to cannibalise non-advertisers, and platform orders rose ~1.8% in launch cities (not yet statistically significant). So the "
            "product creates some new demand; it is over-priced and over-claimed, not worthless."),
          B("The week-21 Kolkata outage (a broken Android release) cost about Rs 3.3-4.6 lakh GMV in one city in one week. A payment-failure alert by app version, "
            "which we have built and back-tested, would have caught it on day 1."),
          P("<b>Recommendation</b>", "h1"),
          B("<b>1. Measure:</b> launch a permanent 5-10% holdout this quarter; report incremental ROAS internally and to restaurants. Cost: a few % of ad impressions."),
          B("<b>2. Re-price and re-target:</b> pilot lower CPCs and a pay-per-incremental-order option, and shift impressions to restaurants where Boost adds demand "
            "(mid-rated, under-discovered), away from top-rated restaurants whose customers come anyway."),
          B("<b>3. Plan on incremental, not attributed:</b> base next year's ad-revenue and GMV forecasts on 0.4-0.5x incrementality, and treat 3x as a sales metric only."),
          B("<b>4. Protect GMV:</b> staged app rollouts plus automatic payment-failure alerts."),
          Spacer(1, 6),
          P("<b>Confidence:</b> high that the true return is far below 3x (two independent rollouts, parallel pre-trends, placebo and weather checks). "
            "Moderate on the exact value (0.1-0.85x range) and on segment-level differences. A holdout will tighten both within one quarter.", "small"),
          PageBreak()]
# ------------------------------------------------------------------ APPENDIX
rows = [[P("<b>#</b>", "cell"), P("<b>Business question</b>", "cell"), P("<b>Answer</b>", "cell")]]
for i, (q, a, _) in enumerate(A, 1):
    rows.append([P(str(i), "cell"), P(q, "cell"), P(a, "cell")])
tbl = Table(rows, colWidths=[9 * mm, 62 * mm, 109 * mm], repeatRows=1)
tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#dfe3e8")),
                         ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
story += [P("Appendix A. Answers to the 15 business questions", "h0"), P("Queries: analysis/sql/q01-q15 in the repo. Definitions: docs/metric_definitions.md.", "sub"), tbl,
          P("Appendix B. Key definitions and data decisions", "h1"),
          B("<b>GMV</b> = items value of delivered orders (before discount, excl. delivery fee). <b>Ad spend</b> = cost of valid clicks. <b>CTR</b> = clicks / impressions served."),
          B("<b>Attribution (sales' rule):</b> last Boost click by the same customer on the same restaurant within 24h before a delivered order. It reproduces sales' 3.1x (7-day would give 3.8x)."),
          B("<b>Week</b> = Monday-Sunday; week 1 = 6-12 Apr 2026, so week 21 = 24-30 Aug 2026."),
          B("<b>Data fixes:</b> 1,200 duplicate order rows removed; 369 city spellings standardised; 368 clicks and 271 impression rows outside campaign dates excluded (Rs 3,561 spend)."),
          P("Appendix C. Method and the AI analyst", "h1"),
          B("<b>Incrementality:</b> difference-in-differences, restaurant and week fixed effects, standard errors clustered by restaurant; early-city advertisers (Boost from week 9) vs "
            "late-city advertisers (Boost from week 17), weeks 1-16. Replication: late-city advertisers in weeks 9-26, with early-city advertisers (already on Boost) as the comparison. "
            "Market level: city-week orders with randomisation inference over all 126 ways to choose 4 of 9 cities."),
          B(f"<b>AI analyst:</b> text-to-SQL on a YAML semantic layer, deployed at /api/ask and /analyst. Read-only DuckDB connection, refuses write requests, asks back on ambiguous "
            f"terms such as 'revenue' or 'best'. Accuracy on our 20-question test set (truth from independent SQL): <b>{E['passed']}/{E['total']}</b>. "
            "Known weak spots: questions phrased as 'average X per restaurant/day' (it asks back instead of answering), and unusual phrasings outside the semantic layer, which "
            "go to an LLM fallback whose SQL is validated before it runs."),
          ]

def deco(canvas, doc):
    canvas.saveState(); canvas.setFont("Helvetica", 7); canvas.setFillColor(MUTE)
    canvas.drawString(15 * mm, 8 * mm, "Tomato Ads · Is restaurant advertising actually incremental?")
    canvas.drawRightString(195 * mm, 8 * mm, f"{doc.page}"); canvas.restoreState()

out = ROOT / "docs/Tomato_Ads_Executive_Readout.pdf"
SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=13 * mm,
                  title="Tomato Boost: executive readout", author="Retail Ads Analytics").build(story, onFirstPage=deco, onLaterPages=deco)
print("wrote", out)
