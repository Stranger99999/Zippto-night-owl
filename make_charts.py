"""make_charts.py — Generate clean charts in charts/ for report.md and report.pdf."""

from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
CLEAN = ROOT / "data_clean"
CHARTS = ROOT / "charts"
CHARTS.mkdir(exist_ok=True)

plt.rcParams.update({
    "figure.dpi": 160,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "font.size": 9.5,
})

BLUE = "#1d4ed8"
RED = "#dc2626"
AMBER = "#d97706"
GRAY = "#64748b"
GREEN = "#15803d"
DARK = "#0f172a"


def chart_utc_proof() -> None:
    ev = pd.read_csv(CLEAN / "utc_evidence_hours.csv")
    fig, ax = plt.subplots(figsize=(8.2, 3.6))
    x = ev["hour"]
    ax.plot(x, ev["app_ist"], marker="o", ms=3.5, lw=2, color=BLUE, label="app (IST)")
    ax.plot(x, ev["legacy_pos_raw_utc"], marker="s", ms=3.2, lw=1.8, ls="--", color=RED, label="legacy_pos raw (misaligned UTC)")
    ax.plot(x, ev["legacy_pos_shifted_ist"], marker="^", ms=3.2, lw=1.8, color=GREEN, label="legacy_pos shifted +05:30 (IST)")
    ax.axvspan(3.6, 5.4, color="#fee2e2", alpha=0.65, label="Closed hours (04:00–06:00 IST)")
    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f"{h:02d}" for h in range(0, 24, 2)])
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Delivered Orders (16 weeks)")
    ax.set_title("Timezone Proof: Shifting legacy_pos (+05:30) Eliminates Impossible Closed-Hour Orders", fontweight="bold", fontsize=10.5)
    ax.legend(frameon=False, ncol=2, fontsize=8.3, loc="upper left")
    fig.tight_layout()
    fig.savefig(CHARTS / "utc_proof.png")
    plt.close(fig)


def chart_unit_economics() -> None:
    o = pd.read_csv(CLEAN / "orders_delivered.csv")
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    stores = pd.read_csv(RAW / "stores.csv")
    cs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    gm, pkg, nsc_rate = cs["gross_margin_on_goods"], cs["packaging_cost_per_order"], cs["night_store_cost_per_store_per_night_inr"]

    post = o[o["since_launch"] == True].merge(rc, on="hour", how="left")
    post["net_rev"] = gm * (post["gmv"] - post["discount"] - post["refund"]) + post["delivery_fee"]
    post["var_cost"] = post["rider_cost_per_order"] + pkg

    # Hour band CM/order
    bands = ["00-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late Evening"]
    hb_rows = []
    for b in bands:
        sub = post[post["hour_band"] == b]
        nsc = 896 * nsc_rate if b == "00-04 Night" else 0.0
        cm_ord = (sub["net_rev"].sum() - sub["var_cost"].sum() - nsc) / len(sub)
        hb_rows.append((b, cm_ord, len(sub)))
    hb_df = pd.DataFrame(hb_rows, columns=["band", "cm_ord", "n"])

    # Night CM/order by city + component breakdown
    city_order = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    c_rows = []
    for c in city_order:
        sub = post[(post["city"] == c) & (post["day_night"] == "Night")]
        n = len(sub)
        nsc_ord = 4 * 56 * nsc_rate / n
        c_rows.append({
            "city": c,
            "n": n,
            "net_rev": sub["net_rev"].sum() / n,
            "rider": sub["rider_cost_per_order"].sum() / n,
            "pkg": pkg,
            "store": nsc_ord,
            "cm": sub["net_rev"].sum() / n - sub["rider_cost_per_order"].sum() / n - pkg - nsc_ord,
        })
    c_df = pd.DataFrame(c_rows)

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.8))
    # Panel 1: hour band
    colors = [RED if v < 0 else BLUE for v in hb_df["cm_ord"]]
    bars = axes[0].bar(range(len(hb_df)), hb_df["cm_ord"], color=colors, width=0.62)
    axes[0].axhline(0, color=DARK, lw=0.9)
    axes[0].set_xticks(range(len(hb_df)))
    axes[0].set_xticklabels([b.replace(" ", "\n") for b in hb_df["band"]], fontsize=8)
    axes[0].set_ylabel("Contribution Margin / Order (₹)")
    axes[0].set_title("CM / Order by Hour Band (Since Launch)", fontweight="bold", fontsize=10)
    for bar, v in zip(bars, hb_df["cm_ord"]):
        va = "bottom" if v >= 0 else "top"
        off = 2.5 if v >= 0 else -2.5
        axes[0].text(bar.get_x() + bar.get_width() / 2, v + off, f"₹{v:+.1f}", ha="center", va=va, fontsize=8, fontweight="bold")
    axes[0].set_ylim(-42, 122)

    # Panel 2: night city cost vs net revenue
    xc = np.arange(len(c_df))
    w = 0.36
    axes[1].bar(xc - w / 2, c_df["net_rev"], width=w, color=GREEN, label="Net Revenue / order")
    axes[1].bar(xc + w / 2, c_df["rider"], width=w, color=AMBER, label="Rider (₹58)")
    axes[1].bar(xc + w / 2, c_df["pkg"], bottom=c_df["rider"], width=w, color=GRAY, label="Packaging (₹7)")
    axes[1].bar(xc + w / 2, c_df["store"], bottom=c_df["rider"] + c_df["pkg"], width=w, color=RED, label="Night Store Cost")
    axes[1].set_xticks(xc)
    axes[1].set_xticklabels(c_df["city"], fontsize=8.5)
    axes[1].set_ylabel("₹ per Night Order")
    axes[1].set_title("Night Cost Stack vs Net Revenue by City", fontweight="bold", fontsize=10)
    for i, r in c_df.iterrows():
        tot_cost = r["rider"] + r["pkg"] + r["store"]
        axes[1].text(i + w / 2, tot_cost + 2.5, f"CM ₹{r['cm']:+.1f}", ha="center", va="bottom", fontsize=7.6, color=RED, fontweight="bold")
    axes[1].set_ylim(0, 195)
    axes[1].legend(frameon=False, fontsize=7.5, loc="upper left")

    fig.tight_layout()
    fig.savefig(CHARTS / "unit_economics.png")
    plt.close(fig)


def chart_experiment() -> None:
    wk = pd.read_csv(CLEAN / "experiment_weekly.csv")
    es = json.loads((CLEAN / "experiment_summary.json").read_text(encoding="utf-8"))

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.65))
    # Panel 1: weekly orders/user
    axes[0].plot(wk["week"], wk["t_ord_per_u"], marker="o", lw=2, color=BLUE, label="free_delivery (₹0)")
    axes[0].plot(wk["week"], wk["c_ord_per_u"], marker="s", lw=2, color=GRAY, label="control (₹25)")
    axes[0].set_xticks(wk["week"])
    axes[0].set_xticklabels([f"W{int(w)}" for w in wk["week"]])
    axes[0].set_ylabel("Night Orders / Assigned User")
    axes[0].set_xlabel("Week (Post-Launch)")
    axes[0].set_title("Novelty Check: Weekly Night Orders / User", fontweight="bold", fontsize=10)
    axes[0].set_ylim(0, 0.125)
    for _, r in wk.iterrows():
        lbl = f"{r['ord_lift_pct']:+.0f}%" if abs(r["ord_lift_pct"]) >= 0.5 else f"{r['ord_lift_pct']:.1f}%"
        axes[0].text(r["week"], r["t_ord_per_u"] + 0.004, lbl, ha="center", fontsize=7.3, color=BLUE, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=8.3, loc="lower right")

    # Panel 2: weekly % lift with rough note + headline comparison bars
    labels = ["Orders / User\n(×100)", "Var CM / Order\n(₹)", "Var CM / User\n(₹)"]
    ctrl_vals = [es["freq_ctrl"] * 100, es["var_cm_ord_ctrl"], es["var_cm_u_ctrl"]]
    treat_vals = [es["freq_treat"] * 100, es["var_cm_ord_treat"], es["var_cm_u_treat"]]
    x = np.arange(len(labels))
    w = 0.35
    b1 = axes[1].bar(x - w / 2, ctrl_vals, width=w, color=GRAY, label="control (₹25)")
    b2 = axes[1].bar(x + w / 2, treat_vals, width=w, color=BLUE, label="free_delivery (₹0)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, fontsize=8.3)
    axes[1].set_ylabel("Metric Value")
    axes[1].set_title("Volume Up, Margin Down (Per Order & Per User)", fontweight="bold", fontsize=10)
    for bars in (b1, b2):
        for bar in bars:
            v = bar.get_height()
            axes[1].text(bar.get_x() + bar.get_width() / 2, v + 1.5, f"{v:.1f}", ha="center", va="bottom", fontsize=7.6)
    axes[1].set_ylim(0, max(max(ctrl_vals), max(treat_vals)) * 1.18)
    axes[1].legend(frameon=False, fontsize=8.3, loc="upper right")

    fig.tight_layout()
    fig.savefig(CHARTS / "experiment_effects.png")
    plt.close(fig)


def chart_refund_sensitivity() -> None:
    o = pd.read_csv(CLEAN / "orders_delivered.csv")
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    gm, pkg, nsc_rate = cs["gross_margin_on_goods"], cs["packaging_cost_per_order"], cs["night_store_cost_per_store_per_night_inr"]

    post_n = o[(o["since_launch"] == True) & (o["day_night"] == "Night")].merge(rc, on="hour", how="left")
    cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    vals_none, vals_prim, vals_full = [], [], []
    for c in cities:
        s = post_n[post_n["city"] == c]
        n = len(s)
        base = gm * (s["gmv"] - s["discount"]).sum() + s["delivery_fee"].sum() - s["rider_cost_per_order"].sum() - n * pkg - 4 * 56 * nsc_rate
        vals_none.append(base / n)
        vals_prim.append((base - gm * s["refund"].sum()) / n)
        vals_full.append((base - s["refund"].sum()) / n)

    fig, ax = plt.subplots(figsize=(7.6, 3.45))
    x = np.arange(len(cities))
    w = 0.25
    b1 = ax.bar(x - w, vals_none, w, color="#93c5fd", label="Literal cost_sheet (no refund deduction)")
    b2 = ax.bar(x, vals_prim, w, color=AMBER, label="Primary: 0.22 × refund deducted")
    b3 = ax.bar(x + w, vals_full, w, color=RED, label="Full write-off: 1.0 × refund deducted")
    ax.axhline(0, color=DARK, lw=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(cities)
    ax.set_ylabel("Night CM / Order (₹)")
    ax.set_title("Sensitivity: Night CM / Order Is Negative in Every City Under All 3 Refund Rules", fontweight="bold", fontsize=10)
    for bars in (b1, b2, b3):
        for bar in bars:
            v = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, v - 1.6, f"{v:.1f}", ha="center", va="top", fontsize=7.2)
    ax.set_ylim(-76, 8)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(CHARTS / "refund_sensitivity.png")
    plt.close(fig)


def main() -> None:
    chart_utc_proof()
    chart_unit_economics()
    chart_experiment()
    chart_refund_sensitivity()
    print("DONE make_charts.py — 4 PNGs written to charts/")


if __name__ == "__main__":
    main()
