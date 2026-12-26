"""build_dashboard.py — Build a self-contained interactive HTML dashboard (dashboard.html)
using ONLY verified outputs from data_clean/ and raw_data/.
"""

from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
CLEAN = ROOT / "data_clean"


def main() -> None:
    o = pd.read_csv(CLEAN / "orders_delivered.csv")
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    wk = pd.read_csv(CLEAN / "experiment_weekly.csv")
    es = json.loads((CLEAN / "experiment_summary.json").read_text(encoding="utf-8"))
    dq = json.loads((CLEAN / "clean_summary.json").read_text(encoding="utf-8"))
    tc = json.loads((CLEAN / "tableau_checks.json").read_text(encoding="utf-8"))

    gm, pkg, nsc_rate = (
        cs["gross_margin_on_goods"],
        cs["packaging_cost_per_order"],
        cs["night_store_cost_per_store_per_night_inr"],
    )

    post = o[o["since_launch"] == True].merge(rc, on="hour", how="left")
    post["net_rev"] = gm * (post["gmv"] - post["discount"] - post["refund"]) + post["delivery_fee"]
    post["var_cost"] = post["rider_cost_per_order"] + pkg

    # Hour band data
    bands = ["00-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late Evening"]
    hb_data = []
    for b in bands:
        sub = post[post["hour_band"] == b]
        nsc = 896 * nsc_rate if b == "00-04 Night" else 0.0
        cm = float(sub["net_rev"].sum() - sub["var_cost"].sum() - nsc)
        hb_data.append({
            "band": b,
            "orders": int(len(sub)),
            "gmv": round(float(sub["gmv"].sum()), 2),
            "cm": round(cm, 2),
            "cm_per_order": round(cm / len(sub), 2),
            "on_time_pct": round(float(sub["on_time"].mean() * 100), 2),
        })

    # City x day_night data (also store-level for filter interactivity!)
    city_order = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    city_night = []
    for c in city_order:
        sn = post[(post["city"] == c) & (post["day_night"] == "Night")]
        sd = post[(post["city"] == c) & (post["day_night"] == "Day")]
        n_n = len(sn)
        n_d = len(sd)
        nsc = 4 * 56 * nsc_rate
        cm_n = float(sn["net_rev"].sum() - sn["var_cost"].sum() - nsc)
        cm_d = float(sd["net_rev"].sum() - sd["var_cost"].sum())
        cm_n_no_ref = float((gm * (sn["gmv"] - sn["discount"]) + sn["delivery_fee"] - sn["var_cost"]).sum() - nsc)
        cm_n_full_ref = float((gm * (sn["gmv"] - sn["discount"]) + sn["delivery_fee"] - sn["refund"] - sn["var_cost"]).sum() - nsc)
        city_night.append({
            "city": c,
            "night_orders": int(n_n),
            "orders_per_sn": round(n_n / 224, 1),
            "night_cm": round(cm_n, 2),
            "night_cm_ord": round(cm_n / n_n, 2),
            "night_cm_ord_noref": round(cm_n_no_ref / n_n, 2),
            "night_cm_ord_fullref": round(cm_n_full_ref / n_n, 2),
            "night_gmv": round(float(sn["gmv"].sum()), 2),
            "night_refund_pct": round(float(sn["refund"].sum() / sn["gmv"].sum() * 100), 2),
            "night_ontime_pct": round(float(sn["on_time"].mean() * 100), 2),
            "day_orders": int(n_d),
            "day_cm": round(cm_d, 2),
            "day_cm_ord": round(cm_d / n_d, 2),
            "day_gmv": round(float(sd["gmv"].sum()), 2),
            "net_gmv_all": round(float((sn["gmv"] - sn["refund"]).sum() + (sd["gmv"] - sd["refund"]).sum()), 2),
        })

    # Weekly experiment trend data
    wk_data = [
        {
            "week": f"W{int(r.week)}",
            "t_ord_u": round(float(r.t_ord_per_u), 4),
            "c_ord_u": round(float(r.c_ord_per_u), 4),
            "lift_pct": round(float(r.ord_lift_pct), 2),
            "t_orders": int(r.t_orders),
            "c_orders": int(r.c_orders),
        }
        for r in wk.itertuples()
    ]

    # Daily night orders trend for city filter
    daily = (
        post[post["day_night"] == "Night"]
        .groupby(["city", "week"], as_index=False)
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
    )
    daily_city_wk = {}
    for c in city_order:
        sub = daily[daily["city"] == c].sort_values("week")
        daily_city_wk[c] = [{"week": f"W{int(r.week)}", "orders": int(r.orders)} for r in sub.itertuples()]

    payload = {
        "kpis": {
            "clean_orders_16w": dq["clean_delivered_orders"],
            "post_orders": tc["post_orders"],
            "night_orders": tc["post_night_orders"],
            "day_orders": tc["post_day_orders"],
            "night_share_pct": round(tc["post_night_orders"] / tc["post_orders"] * 100, 2),
            "night_cm_ord": tc["post_night_cm_per_order"],
            "day_cm_ord": tc["post_day_cm_per_order"],
            "night_cm_total": tc["post_night_cm"],
            "day_cm_total": tc["post_day_cm"],
            "exp_lift_pct": es["freq_lift_pct"],
            "exp_var_cm_u_diff": round(es["var_cm_u_treat"] - es["var_cm_u_ctrl"], 2),
            "novelty_slope": es["novelty_slope_pct_per_week"],
            "novelty_p": es["novelty_trend_p"],
        },
        "hour_bands": hb_data,
        "cities": city_night,
        "exp_weekly": wk_data,
        "city_weekly": daily_city_wk,
    }

    html_content = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Zippto Night Owl — Executive Dashboard</title>
<style>
  :root {{
    --bg: #f8fafc; --card: #ffffff; --border: #e2e8f0; --text: #0f172a;
    --muted: #64748b; --blue: #1d4ed8; --red: #dc2626; --green: #15803d; --amber: #d97706;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }}
  header {{ background: #0f172a; color: #fff; padding: 18px 28px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }}
  header h1 {{ margin: 0; font-size: 20px; }}
  header p {{ margin: 3px 0 0 0; font-size: 12.5px; color: #cbd5e1; }}
  .controls {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
  select, button {{ padding: 7px 12px; border-radius: 7px; border: 1px solid #334155; background: #1e293b; color: #fff; font-size: 13px; cursor: pointer; }}
  main {{ max-width: 1240px; margin: 20px auto; padding: 0 20px 36px; }}
  .decision {{ background: #fef2f2; border-left: 5px solid var(--red); border-radius: 8px; padding: 12px 16px; margin-bottom: 18px; font-size: 13.5px; }}
  .decision strong {{ color: #991b1b; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 18px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .kpi .label {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .kpi .val {{ font-size: 24px; font-weight: 700; margin-top: 4px; }}
  .kpi .sub {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
  .pos {{ color: var(--green); }} .neg {{ color: var(--red); }}
  .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; margin-bottom: 16px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }}
  .card h2 {{ margin: 0 0 10px; font-size: 15px; color: #1e3a8a; }}
  .bar-row {{ display: grid; grid-template-columns: 128px 1fr 78px; align-items: center; gap: 10px; margin: 9px 0; font-size: 12.8px; }}
  .bar-track {{ background: #f1f5f9; height: 22px; border-radius: 5px; position: relative; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 5px; transition: width .3s ease; }}
  .bar-val {{ text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ border-bottom: 1px solid var(--border); padding: 7px 8px; text-align: right; }}
  th:first-child, td:first-child {{ text-align: left; }}
  th {{ background: #eff6ff; color: #1e3a8a; font-weight: 600; }}
  .note {{ font-size: 11.5px; color: var(--muted); margin-top: 8px; }}
  svg {{ width: 100%; height: auto; display: block; }}
  @media print {{ header {{ background: #fff; color: #000; border-bottom: 2px solid #1d4ed8; }} .controls {{ display: none; }} }}
</style>
</head>
<body>
<header>
  <div>
    <h1>Zippto Night Owl — Executive Dashboard</h1>
    <p>28 Sep – 22 Nov 2026 IST (Weeks 9–16, 896 store-nights) · Night = 00:00–03:59 IST · All figures verified from cleaned data</p>
  </div>
  <div class="controls">
    <label for="cityFilter" style="font-size:12px;color:#cbd5e1;">City:</label>
    <select id="cityFilter">
      <option value="ALL">All 4 Cities</option>
      <option value="Bengaluru">Bengaluru</option>
      <option value="Mumbai">Mumbai</option>
      <option value="Gurugram">Gurugram</option>
      <option value="Hyderabad">Hyderabad</option>
    </select>
    <button onclick="window.print()">Print / Save PDF</button>
  </div>
</header>

<main>
  <div class="decision">
    <strong>CFO Recommendation:</strong> End free night delivery immediately (₹0 → ₹25). Keep Night Owl live at ₹25 in Bengaluru (and conditionally Mumbai), and pause night operations in Gurugram &amp; Hyderabad until hubs reach ~39+ orders/store-night.
  </div>

  <section class="kpi-grid" id="kpis"></section>

  <section class="grid-2">
    <div class="card">
      <h2>Contribution Margin / Order by Hour Band (All Cities, Since Launch)</h2>
      <div id="hourBandChart"></div>
      <p class="note">Primary formula: 0.22 × (GMV − discount − refund) + delivery fee − rider − packaging (₹7) − night store cost (₹2,300/store-night on 00–04 Night).</p>
    </div>

    <div class="card">
      <h2>Night CM / Order by City — 3 Refund Rules</h2>
      <div id="cityChart"></div>
      <p class="note">Negative across all 4 cities under every refund rule: literal cost_sheet (blue), primary 0.22× refund (amber), full 1.0× write-off (red).</p>
    </div>
  </section>

  <section class="grid-2">
    <div class="card">
      <h2>Experiment Novelty Decay: Weekly Night Orders / Assigned User</h2>
      <div id="expSvg"></div>
      <p class="note">Pooled lift: +14.85% (p &lt; 0.0001), but linear decay = −4.26 pp/week (p = 0.0022), hitting −0.03% in W16. Variable CM/user fell −₹12.73 (−33.1%).</p>
    </div>

    <div class="card">
      <h2>City Unit Economics Summary (Since Launch)</h2>
      <table id="cityTable">
        <thead>
          <tr><th>City</th><th>Night Ord</th><th>Ord / SN</th><th>Night CM/Ord</th><th>Night Total CM</th><th>Day CM/Ord</th><th>Night On-Time</th></tr>
        </thead>
        <tbody></tbody>
      </table>
      <p class="note">Break-even at ₹25 fee is ~38.2–39.3 orders/store-night (224 store-nights/city). Gurugram &amp; Hyderabad cause 78% of the ₹7.15L night loss.</p>
    </div>
  </section>

  <section class="card" id="cityTrendCard" style="display:none;">
    <h2 id="cityTrendTitle">Weekly Night Orders</h2>
    <div id="cityTrendBars"></div>
  </section>
</main>

<script>
const DATA = {json.dumps(payload)};
const fmtINR = (v, dec=0) => (v < 0 ? '−₹' : '₹') + Math.abs(v).toLocaleString('en-IN', {{minimumFractionDigits: dec, maximumFractionDigits: dec}});

function render(city) {{
  const k = DATA.kpis;
  const selCity = city === 'ALL' ? null : DATA.cities.find(c => c.city === city);
  const nightOrd = selCity ? selCity.night_orders : k.night_orders;
  const nightCmOrd = selCity ? selCity.night_cm_ord : k.night_cm_ord;
  const nightCmTot = selCity ? selCity.night_cm : k.night_cm_total;
  const dayCmOrd = selCity ? selCity.day_cm_ord : k.day_cm_ord;
  const opsn = selCity ? selCity.orders_per_sn : (k.night_orders / 896).toFixed(1);
  const onTime = selCity ? selCity.night_ontime_pct : 80.31;

  document.getElementById('kpis').innerHTML = `
    <div class="kpi"><div class="label">Night Orders (W9–W16)</div><div class="val">${{nightOrd.toLocaleString('en-IN')}}</div><div class="sub">${{opsn}} orders / store-night · ${{city === 'ALL' ? k.night_share_pct + '% of all orders' : '224 store-nights'}}</div></div>
    <div class="kpi"><div class="label">Night CM / Order (Primary)</div><div class="val neg">${{fmtINR(nightCmOrd, 2)}}</div><div class="sub">Total: ${{fmtINR(nightCmTot, 0)}}</div></div>
    <div class="kpi"><div class="label">Day CM / Order (Primary)</div><div class="val pos">${{fmtINR(dayCmOrd, 2)}}</div><div class="sub">Night on-time: ${{onTime}}%</div></div>
    <div class="kpi"><div class="label">Free-Delivery Test Impact</div><div class="val neg">${{fmtINR(k.exp_var_cm_u_diff, 2)}}/user</div><div class="sub">Pooled lift +${{k.exp_lift_pct}}% → −0.03% in W16</div></div>
  `;

  // Hour band horizontal bars
  const maxHB = 105;
  document.getElementById('hourBandChart').innerHTML = DATA.hour_bands.map(r => {{
    const pct = Math.min(Math.abs(r.cm_per_order) / maxHB * 100, 100);
    const col = r.cm_per_order < 0 ? '#dc2626' : '#1d4ed8';
    return `<div class="bar-row"><div>${{r.band}}</div><div class="bar-track"><div class="bar-fill" style="width:${{pct}}%;background:${{col}};"></div></div><div class="bar-val ${{r.cm_per_order < 0 ? 'neg' : 'pos'}}">${{fmtINR(r.cm_per_order, 2)}}</div></div>`;
  }}).join('');

  // City night CM bars (primary + note of 3 rules)
  const maxC = 70;
  document.getElementById('cityChart').innerHTML = DATA.cities.map(c => {{
    const hl = (!selCity || selCity.city === c.city) ? 1 : 0.35;
    const p1 = Math.abs(c.night_cm_ord_noref) / maxC * 100;
    const p2 = Math.abs(c.night_cm_ord) / maxC * 100;
    const p3 = Math.abs(c.night_cm_ord_fullref) / maxC * 100;
    return `<div style="opacity:${{hl}};margin-bottom:10px;">
      <div style="display:flex;justify-content:space-between;font-size:12.5px;font-weight:600;margin-bottom:3px;"><span>${{c.city}}</span><span class="neg">${{fmtINR(c.night_cm_ord_noref,1)}} / ${{fmtINR(c.night_cm_ord,1)}} / ${{fmtINR(c.night_cm_ord_fullref,1)}}</span></div>
      <div style="display:grid;gap:2px;">
        <div class="bar-track" style="height:8px;"><div class="bar-fill" style="width:${{p1}}%;background:#60a5fa;"></div></div>
        <div class="bar-track" style="height:8px;"><div class="bar-fill" style="width:${{p2}}%;background:#d97706;"></div></div>
        <div class="bar-track" style="height:8px;"><div class="bar-fill" style="width:${{p3}}%;background:#dc2626;"></div></div>
      </div>
    </div>`;
  }}).join('');

  // City table
  document.querySelector('#cityTable tbody').innerHTML = DATA.cities.map(c => {{
    const style = selCity && selCity.city === c.city ? 'background:#eff6ff;font-weight:600;' : '';
    return `<tr style="${{style}}"><td>${{c.city}}</td><td>${{c.night_orders.toLocaleString('en-IN')}}</td><td>${{c.orders_per_sn}}</td><td class="neg">${{fmtINR(c.night_cm_ord,2)}}</td><td class="neg">${{fmtINR(c.night_cm,0)}}</td><td class="pos">${{fmtINR(c.day_cm_ord,2)}}</td><td>${{c.night_ontime_pct}}%</td></tr>`;
  }}).join('');

  // City weekly drilldown
  const card = document.getElementById('cityTrendCard');
  if (selCity) {{
    card.style.display = 'block';
    document.getElementById('cityTrendTitle').textContent = `Weekly Night Orders — ${{city}} (W9–W16)`;
    const rows = DATA.city_weekly[city];
    const maxW = Math.max(...rows.map(r => r.orders));
    document.getElementById('cityTrendBars').innerHTML = rows.map(r => `
      <div class="bar-row"><div>${{r.week}}</div><div class="bar-track"><div class="bar-fill" style="width:${{r.orders/maxW*100}}%;background:#1d4ed8;"></div></div><div class="bar-val">${{r.orders.toLocaleString('en-IN')}}</div></div>
    `).join('');
  }} else {{
    card.style.display = 'none';
  }}
}}

function renderExpSvg() {{
  const W = 500, H = 200, pad = {{l: 42, r: 16, t: 18, b: 28}};
  const pts = DATA.exp_weekly;
  const maxY = 0.12;
  const x = i => pad.l + i * ((W - pad.l - pad.r) / (pts.length - 1));
  const y = v => H - pad.b - (v / maxY) * (H - pad.t - pad.b);
  const line = key => pts.map((p, i) => `${{i===0?'M':'L'}}${{x(i).toFixed(1)}},${{y(p[key]).toFixed(1)}}`).join(' ');
  const dotsT = pts.map((p, i) => `<circle cx="${{x(i)}}" cy="${{y(p.t_ord_u)}}" r="3.5" fill="#1d4ed8"/><text x="${{x(i)}}" y="${{y(p.t_ord_u)-8}}" font-size="9.5" text-anchor="middle" fill="#1d4ed8" font-weight="600">${{p.lift_pct>0?'+':''}}${{p.lift_pct.toFixed(0)}}%</text>`).join('');
  const dotsC = pts.map((p, i) => `<circle cx="${{x(i)}}" cy="${{y(p.c_ord_u)}}" r="3" fill="#64748b"/>`).join('');
  const xLbls = pts.map((p, i) => `<text x="${{x(i)}}" y="${{H-8}}" font-size="10" text-anchor="middle" fill="#475569">${{p.week}}</text>`).join('');
  const yGrid = [0, 0.04, 0.08, 0.12].map(v => `<line x1="${{pad.l}}" y1="${{y(v)}}" x2="${{W-pad.r}}" y2="${{y(v)}}" stroke="#e2e8f0"/><text x="${{pad.l-6}}" y="${{y(v)+3}}" font-size="9.5" text-anchor="end" fill="#64748b">${{v.toFixed(2)}}</text>`).join('');
  document.getElementById('expSvg').innerHTML = `<svg viewBox="0 0 ${{W}} ${{H}}">${{yGrid}}
    <path d="${{line('t_ord_u')}}" fill="none" stroke="#1d4ed8" stroke-width="2.2"/>
    <path d="${{line('c_ord_u')}}" fill="none" stroke="#64748b" stroke-width="2" stroke-dasharray="4 3"/>
    ${{dotsT}}${{dotsC}}${{xLbls}}
    <rect x="330" y="146" width="12" height="3" fill="#1d4ed8"/><text x="346" y="151" font-size="10" fill="#0f172a">free_delivery (₹0)</text>
    <rect x="330" y="160" width="12" height="3" fill="#64748b"/><text x="346" y="165" font-size="10" fill="#0f172a">control (₹25)</text>
  </svg>`;
}}

document.getElementById('cityFilter').addEventListener('change', e => render(e.target.value));
render('ALL');
renderExpSvg();
</script>
</body>
</html>"""

    out = ROOT / "dashboard.html"
    out.write_text(html_content, encoding="utf-8")
    print(f"DONE build_dashboard.py -> {out} ({out.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
