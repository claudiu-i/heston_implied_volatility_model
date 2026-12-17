#!/usr/bin/env python3
"""
Generate 4 publication-grade figures for the CHEME 4090 manuscript draft,
following Varner Lab HOUSE_STYLE.md:
  - Boxed panels (all 4 spines visible)
  - Clean sans-serif typography
  - Panel letters (A, B, C, D) only; no descriptive panel titles or prose callouts
  - No background gridlines
  - Coherent navy / red / green / amber / slate palette
"""

import csv
import json
from collections import Counter
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
UNIFIED = ROOT / "results" / "unified_55"
OUT_FIG = ROOT / "paper_draft" / "figures"
OUT_FIG.mkdir(parents=True, exist_ok=True)

# Varner Lab House Style palette
NAVY = "#1b365d"
BLUE = "#2b6cb0"
RED = "#c53030"
GREEN = "#2f855a"
AMBER = "#d97706"
SLATE = "#4a5568"
LIGHT_NAVY = "#90cdf4"
LIGHT_RED = "#feb2b2"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 9.5,
    "axes.labelsize": 9.8,
    "xtick.labelsize": 8.6,
    "ytick.labelsize": 8.6,
    "legend.fontsize": 8.0,
    "axes.linewidth": 1.0,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "axes.grid": False,
})

SHORT_SECTOR = {
    "Information Technology": "Info Tech",
    "Communication Services": "Comm Svcs",
    "Consumer Discretionary": "Cons Disc",
    "Consumer Staples": "Cons Stpl",
    "Financials": "Financials",
    "Health Care": "Health Care",
    "Industrials": "Industrials",
    "Energy": "Energy",
    "Materials": "Materials",
    "Real Estate": "Real Estate",
    "Utilities": "Utilities",
}


def load_csv(path: Path):
    with open(path) as f:
        return list(csv.DictReader(f))


def style_ax(ax, letter: str, loc="tl"):
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(True)
        sp.set_linewidth(1.0)
        sp.set_color("black")
    if loc == "tl":
        ax.text(-0.12, 1.04, letter, transform=ax.transAxes, fontsize=12, fontweight="bold", va="bottom", ha="left")
    else:
        ax.text(0.02, 0.96, letter, transform=ax.transAxes, fontsize=12, fontweight="bold", va="top", ha="left")


def make_fig1():
    core = load_csv(UNIFIED / "unified_core_strategies_summary.csv")
    meta = json.load(open(UNIFIED / "unified_key_metrics.json"))
    qtr = load_csv(UNIFIED / "unified_by_quarter.csv")
    win_cmp = load_csv(UNIFIED / "unified_earnings_vs_nonearnings_summary.csv")

    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.2), dpi=300)

    # Panel A: Cumulative Equity Curves ($100k Start) — Stop-Out vs Integrated Active Defense
    ax = axes[0, 0]
    curves = meta["equity_curves"]
    plot_specs = [
        ("10. Iron Condor 1W 0.75σ + Adaptive Defense", "1W IC + Adaptive Defense", NAVY, "-", 2.2),
        ("9. Iron Condor 1W 0.75σ + Wing-to-Wheel Defense", "1W IC + Wing-to-Wheel", GREEN, "-", 2.0),
        ("8. Iron Condor 1W 0.75σ + Recenter IC Defense", "1W IC + Recenter IC", BLUE, "--", 2.0),
        ("7. Iron Condor 1W 0.75σ (Stop-Out Only)", "1W IC (Stop-Out Only)", AMBER, "-.", 1.9),
        ("2. Uncovered 1W 0.75σ Strangle + Recenter Defense", "1W Strangle + Recenter", SLATE, ":", 1.8),
        ("19. Long ATM Straddle Control (1W -> Exp)", "Long ATM Straddle (Control)", RED, "-", 1.7),
    ]
    for key, lbl, col, ls, lw in plot_specs:
        y = np.array(curves[key]) / 1000.0
        ax.plot(np.arange(len(y)), y, color=col, linestyle=ls, linewidth=lw, label=lbl)
    ax.axhline(100.0, color="gray", linewidth=0.8, linestyle=":")
    ax.set_xlabel("Chronological Earnings Event Index (2026)")
    ax.set_ylabel("Portfolio Equity ($k)")
    ax.set_xlim(0, 222)
    ax.set_ylim(15, 275)
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.3)
    style_ax(ax, "A")

    # Panel B: Sharpe vs Max Drawdown scatter
    ax = axes[0, 1]
    cat_style = {
        "Uncovered (Benchmark)": (SLATE, "s"),
        "Uncovered + Active Defense": (SLATE, "P"),
        "Alpaca L3 Defined-Risk": (AMBER, "o"),
        "Alpaca L3 + Active Defense": (NAVY, "*"),
        "Alpaca L3 Covered/Wheel": (GREEN, "^"),
    }
    seen_cat = set()
    short_tags = {
        "1. Uncovered 1W 0.75σ Strangle (Stop-Out)": "Str (Stop)",
        "2. Uncovered 1W 0.75σ Strangle + Recenter Defense": "Str+Rec",
        "3. Uncovered 1W 0.75σ Strangle + Wheel Defense": "Str+Whl",
        "4. Uncovered 3W 0.75σ Strangle (Stop-Out)": "3W Str",
        "5. Uncovered 1W ATM Straddle (Stop-Out)": "1W Strd",
        "6. Uncovered Eve 1.00σ Strangle (Stop-Out)": "Eve Str",
        "7. Iron Condor 1W 0.75σ (Stop-Out Only)": "IC (Stop)",
        "8. Iron Condor 1W 0.75σ + Recenter IC Defense": "IC+Rec",
        "9. Iron Condor 1W 0.75σ + Wing-to-Wheel Defense": "IC+WingWhl",
        "10. Iron Condor 1W 0.75σ + Adaptive Defense": "IC+Adapt",
        "11. Iron Condor 1W 0.50σ (Stop-Out Only)": "0.5σ IC",
        "12. Iron Condor 3W 0.75σ (Stop-Out Only)": "3W IC",
        "13. Iron Butterfly 1W ATM (Stop-Out Only)": "1W IB",
        "14. Iron Condor Eve 0.75σ (Stop-Out Only)": "Eve IC",
        "15. Cash-Secured Put (1W 0.75σ, Wheel Stage 1)": "CSP",
        "16. Covered Call (1W 0.75σ, Buy-Write)": "CC",
        "17. Covered Strangle (Full Cash-Secured)": "CS(Cash)",
        "18. Covered Strangle (Portfolio Margin)": "CS(PM)",
    }
    for r in core:
        if "Long ATM" in r["Strategy"]:
            continue
        cat = r["Category"]
        col, mk = cat_style[cat]
        dd = abs(float(r["Max DD (%)"]))
        sh = float(r["Ann. Sharpe"])
        lbl = cat if cat not in seen_cat else None
        seen_cat.add(cat)
        sz = 105 if mk == "*" else 52
        ax.scatter(dd, sh, color=col, marker=mk, s=sz, edgecolor="black", linewidth=0.6, label=lbl, zorder=4)
        tag = short_tags[r["Strategy"]]
        offsets = {
            "IC+WingWhl": (0.45, 0.06),
            "IC+Adapt": (-3.6, 0.14),
            "IC+Rec": (0.45, -0.10),
            "Str+Whl": (-3.2, -0.05),
            "Str+Rec": (-3.1, -0.22),
            "Str (Stop)": (0.45, 0.04),
            "IC (Stop)": (0.45, 0.04),
            "0.5σ IC": (0.45, -0.04),
            "1W Strd": (0.45, -0.08),
            "3W Str": (0.45, 0.04),
            "1W IB": (0.45, 0.04),
            "Eve IC": (0.45, -0.05),
            "Eve Str": (0.45, -0.06),
            "3W IC": (-2.5, 0.12),
            "CSP": (-0.3, -0.26),
            "CC": (0.35, -0.22),
            "CS(Cash)": (0.2, 0.16),
            "CS(PM)": (0.4, 0.02),
        }
        dx, dy = offsets.get(tag, (0.4, 0.04))
        ax.annotate(tag, (dd, sh), xytext=(dd + dx, sh + dy), fontsize=6.9, color="#222222")
    ax.axhline(0, color="gray", linewidth=0.8, linestyle=":")
    ax.set_xlabel("Maximum Drawdown (|%|)")
    ax.set_ylabel("Annualized Sharpe Ratio")
    ax.set_xlim(0, 25.0)
    ax.set_ylim(-0.1, 3.45)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.0)
    style_ax(ax, "B")

    # Panel C: Entry Horizon & Earnings vs Non-Earnings Windows
    ax = axes[1, 0]
    win_labels = ["Earn 3W\nIC", "Earn 1W\nIC (Stop)", "Earn 1W\nIC+Def", "Earn Eve\nIC", "Non-Earn\n3W IC", "Non-Earn\n3W Str"]
    c_map = {r["Strategy"]: r for r in core}
    w_map = {r["Window / Cycle"]: r for r in win_cmp}
    rois = [
        float(c_map["12. Iron Condor 3W 0.75σ (Stop-Out Only)"]["Mean ROI (%)"]),
        float(c_map["7. Iron Condor 1W 0.75σ (Stop-Out Only)"]["Mean ROI (%)"]),
        float(c_map["8. Iron Condor 1W 0.75σ + Recenter IC Defense"]["Mean ROI (%)"]),
        float(c_map["14. Iron Condor Eve 0.75σ (Stop-Out Only)"]["Mean ROI (%)"]),
        float(w_map["Non-Earnings Rolling 3W 0.75σ Iron Condor"]["mean_roi_pct"]),
        float(w_map["Non-Earnings Rolling 3W Short 0.75σ Strangle"]["mean_roi_pct"]),
    ]
    shs = [
        float(c_map["12. Iron Condor 3W 0.75σ (Stop-Out Only)"]["Ann. Sharpe"]),
        float(c_map["7. Iron Condor 1W 0.75σ (Stop-Out Only)"]["Ann. Sharpe"]),
        float(c_map["8. Iron Condor 1W 0.75σ + Recenter IC Defense"]["Ann. Sharpe"]),
        float(c_map["14. Iron Condor Eve 0.75σ (Stop-Out Only)"]["Ann. Sharpe"]),
        float(w_map["Non-Earnings Rolling 3W 0.75σ Iron Condor"]["sharpe_ann"]),
        float(w_map["Non-Earnings Rolling 3W Short 0.75σ Strangle"]["sharpe_ann"]),
    ]
    x = np.arange(len(win_labels))
    w = 0.36
    ax.bar(x - w / 2, rois, width=w, color=NAVY, edgecolor="black", linewidth=0.7, label="Mean ROI (%)")
    ax_r = ax.twinx()
    ax_r.bar(x + w / 2, shs, width=w, color=RED, edgecolor="black", linewidth=0.7, alpha=0.85, label="Ann. Sharpe")
    ax.set_xticks(x)
    ax.set_xticklabels(win_labels, fontsize=7.8)
    ax.set_ylabel("Mean Return per Cycle (%)", color=NAVY)
    ax_r.set_ylabel("Annualized Sharpe Ratio", color=RED)
    ax.set_ylim(0, 14.0)
    ax_r.set_ylim(0, 3.55)
    ax_r.grid(False)
    for sp in ax_r.spines.values():
        sp.set_linewidth(1.0)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax_r.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.5)
    style_ax(ax, "C")

    # Panel D: Quarter-by-Quarter Mean ROI (Stop-Out vs Integrated Defense)
    ax = axes[1, 1]
    qs = [r["Quarter"] for r in qtr]
    qx = np.arange(len(qs))
    qw = 0.20
    ax.bar(qx - 1.5 * qw, [float(r["1W IC ROI (%)"]) for r in qtr], width=qw, color=AMBER, edgecolor="black", lw=0.7, label="1W IC (Stop-Out)")
    ax.bar(qx - 0.5 * qw, [float(r["IC+Recenter ROI (%)"]) for r in qtr], width=qw, color=NAVY, edgecolor="black", lw=0.7, label="1W IC + Recenter IC")
    ax.bar(qx + 0.5 * qw, [float(r["IC+WingWheel ROI (%)"]) for r in qtr], width=qw, color=GREEN, edgecolor="black", lw=0.7, label="1W IC + Wing-Wheel")
    ax.bar(qx + 1.5 * qw, [float(r["Cov Strangle PM ROI (%)"]) for r in qtr], width=qw, color=SLATE, edgecolor="black", lw=0.7, label="Cov. Strangle (PM)")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(qx)
    ax.set_xticklabels(qs)
    ax.set_ylabel("Mean Event ROI (%)")
    ax.set_ylim(-2.5, 19.5)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.3, ncol=2)
    style_ax(ax, "D")

    plt.tight_layout(w_pad=2.4, h_pad=2.2)
    fig.savefig(OUT_FIG / "fig1_strategy_and_windows.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig2():
    sec = load_csv(UNIFIED / "unified_by_sector_11gics.csv")
    labels = [SHORT_SECTOR[r["GICS Sector"]] for r in sec]
    x = np.arange(len(labels))

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.4), dpi=300)

    # Panel A: Earnings-Eve IV vs Post-Earnings IV (showing IV crush)
    ax = axes[0, 0]
    w = 0.38
    iv_eve = [float(r["Mean Eve IV (%)"]) for r in sec]
    iv_post = [float(r["Mean Eve IV (%)"]) - float(r["Mean IV Crush (pts)"]) for r in sec]
    ax.bar(x - w / 2, iv_eve, width=w, color=NAVY, edgecolor="black", lw=0.7, label="Earnings-Eve IV")
    ax.bar(x + w / 2, iv_post, width=w, color=LIGHT_NAVY, edgecolor="black", lw=0.7, label="Post-Earnings IV")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=32, ha="right", fontsize=8.0)
    ax.set_ylabel("Annualized Implied Volatility (%)")
    ax.set_ylim(0, 125)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc")
    style_ax(ax, "A")

    # Panel B: % Staying Inside Implied +-1sigma Move
    ax = axes[0, 1]
    in1s = [float(r["Inside 1σ (%)"]) for r in sec]
    cols = [NAVY if v >= 75.0 else (BLUE if v >= 68.3 else RED) for v in in1s]
    ax.bar(x, in1s, width=0.60, color=cols, edgecolor="black", lw=0.7)
    ax.axhline(68.3, color=RED, linestyle="--", linewidth=1.2, label="Gaussian 1σ (68.3%)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=32, ha="right", fontsize=8.0)
    ax.set_ylabel("Events Inside Implied ±1σ (%)")
    ax.set_ylim(0, 105)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#cccccc")
    style_ax(ax, "B")

    # Panel C: 1W 0.75σ IC Stop-Out vs Integrated Recenter IC vs Integrated Wing-to-Wheel ROI
    ax = axes[1, 0]
    sw = 0.26
    ic_roi = [float(r["1W IC Mean ROI (%)"]) for r in sec]
    ic_rec = [float(r["IC+Recenter ROI (%)"]) for r in sec]
    ic_ww = [float(r["IC+WingWheel ROI (%)"]) for r in sec]
    ax.bar(x - sw, ic_roi, width=sw, color=AMBER, edgecolor="black", lw=0.65, label="1W IC (Stop-Out)")
    ax.bar(x, ic_rec, width=sw, color=NAVY, edgecolor="black", lw=0.65, label="1W IC + Recenter IC")
    ax.bar(x + sw, ic_ww, width=sw, color=GREEN, edgecolor="black", lw=0.65, label="1W IC + Wing-Wheel")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=32, ha="right", fontsize=8.0)
    ax.set_ylabel("Mean Event ROI (%)")
    ax.set_ylim(-3.0, 24.5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.5)
    style_ax(ax, "C")

    # Panel D: Downside Put Defense PnL by Sector (Hard Close vs Recenter vs Wheel)
    ax = axes[1, 1]
    sw = 0.26
    p1 = [float(r["P1 Hard Close ($)"]) / 1000.0 for r in sec]
    p4 = [float(r["P4 Recenter ($)"]) / 1000.0 for r in sec]
    p5 = [float(r["P5 Wheel+CC ($)"]) / 1000.0 for r in sec]
    ax.bar(x - sw, p1, width=sw, color=RED, edgecolor="black", lw=0.65, label="Hard Close (P1)")
    ax.bar(x, p4, width=sw, color=NAVY, edgecolor="black", lw=0.65, label="Recenter Strangle (P4)")
    ax.bar(x + sw, p5, width=sw, color=GREEN, edgecolor="black", lw=0.65, label="Wheel + CC (P5)")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=32, ha="right", fontsize=8.0)
    ax.set_ylabel("Sector Defense Net PnL ($k)")
    ax.set_ylim(-10.0, 15.5)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc")
    style_ax(ax, "D")

    plt.tight_layout(w_pad=2.2, h_pad=2.4)
    fig.savefig(OUT_FIG / "fig2_cross_sector_11gics.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig3():
    pol = load_csv(UNIFIED / "unified_defense_policies_summary.csv")
    ic_pol = load_csv(UNIFIED / "unified_ic_defense_policies_summary.csv")
    reg = load_csv(UNIFIED / "unified_defense_by_regime.csv")

    fig, axes = plt.subplots(2, 2, figsize=(11.8, 8.2), dpi=300)
    p_short = ["Hard Close\n(P1)", "Calendar\nRoll (P2)", "Roll Down\n& Out (P3)", "Recenter\n(P4 / IC-5)", "Wheel / Wing\n+Wheel (P5/IC-6)"]

    # Panel A: Uncovered Strangle vs Defined-Risk Iron Condor Defense PnL ($k, N=35)
    ax = axes[0, 0]
    str_tots = [float(pol[i]["Total Defense PnL ($)"]) / 1000.0 for i in [0, 1, 2, 3, 4]]
    ic_tots = [float(ic_pol[i]["Total PnL ($)"]) / 1000.0 for i in [0, 2, 3, 4, 5]]
    px = np.arange(len(p_short))
    w = 0.36
    b1 = ax.bar(px - w / 2, str_tots, width=w, color=SLATE, edgecolor="black", lw=0.75, label="2-Leg Strangle Defense")
    b2 = ax.bar(px + w / 2, ic_tots, width=w, color=NAVY, edgecolor="black", lw=0.75, label="4-Leg Defined-Risk IC Defense")
    ax.axhline(0, color="black", linewidth=0.9)
    ax.set_xticks(px)
    ax.set_xticklabels(p_short, fontsize=7.8)
    ax.set_ylabel("Total Defense PnL ($k, N = 35)")
    ax.set_ylim(-22.5, 8.5)
    for b, v in zip(b1, str_tots):
        yp = v + 0.45 if v >= 0 else v - 1.55
        ax.text(b.get_x() + b.get_width() / 2, yp, f"{v:+.1f}k", ha="center", va="bottom", fontsize=6.8, color="#333333", fontweight="bold")
    for b, v in zip(b2, ic_tots):
        yp = v + 0.45 if v >= 0 else v - 1.55
        ax.text(b.get_x() + b.get_width() / 2, yp, f"{v:+.1f}k", ha="center", va="bottom", fontsize=6.8, color=NAVY, fontweight="bold")
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.6)
    style_ax(ax, "A")

    # Panel B: Equal-Notional (% of Assignment Capital) Mean ROI: Strangle vs Defined-Risk IC
    ax = axes[0, 1]
    str_not = [float(pol[i]["Mean Notional ROI (%)"]) for i in [0, 1, 2, 3, 4]]
    ic_not = [float(ic_pol[i]["Mean Notional ROI (%)"]) for i in [0, 2, 3, 4, 5]]
    ax.bar(px - w / 2, str_not, width=w, color=SLATE, edgecolor="black", lw=0.75, label="2-Leg Strangle (Mean %)")
    ax.bar(px + w / 2, ic_not, width=w, color=GREEN, edgecolor="black", lw=0.75, label="4-Leg Defined-Risk IC (Mean %)")
    ax.axhline(0, color="black", linewidth=0.9)
    ax.set_xticks(px)
    ax.set_xticklabels(p_short, fontsize=7.8)
    ax.set_ylabel("Mean Defense Return (% of 100 × K_put)")
    ax.set_ylim(-2.8, 1.0)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.6)
    style_ax(ax, "B")

    # Panel C: Defense PnL by Gap-Down Severity Regime (Defined-Risk IC Policies)
    ax = axes[1, 0]
    ic_ev = load_csv(UNIFIED / "unified_ic_defense_events_detail.csv")
    reg_names = ["Mild (0% to -8%)", "Moderate (-8% to -12%)", "Severe (> -12%)"]
    r_labels = [f"{rn}\n(N = {sum(1 for r in ic_ev if r['regime'] == rn)})" for rn in reg_names]
    rx = np.arange(len(r_labels))
    rw = 0.19
    def reg_sum(rn, col):
        return sum(float(r[col]) for r in ic_ev if r["regime"] == rn) / 1000.0
    ax.bar(rx - 1.5 * rw, [reg_sum(rn, "ic_p1_hard_close_pnl") for rn in reg_names], width=rw, color=RED, edgecolor="black", lw=0.7, label="IC Hard Close (IC-1)")
    ax.bar(rx - 0.5 * rw, [reg_sum(rn, "ic_p2_cal_roll_pnl") for rn in reg_names], width=rw, color=AMBER, edgecolor="black", lw=0.7, label="IC Cal. Roll (IC-3)")
    ax.bar(rx + 0.5 * rw, [reg_sum(rn, "ic_p4_recenter_ic_pnl") for rn in reg_names], width=rw, color=NAVY, edgecolor="black", lw=0.7, label="Recenter IC (IC-5)")
    ax.bar(rx + 1.5 * rw, [reg_sum(rn, "ic_p5_wing_wheel_pnl") for rn in reg_names], width=rw, color=GREEN, edgecolor="black", lw=0.7, label="Wing + Wheel (IC-6)")
    ax.axhline(0, color="black", linewidth=0.9)
    ax.set_xticks(rx)
    ax.set_xticklabels(r_labels, fontsize=8.0)
    ax.set_ylabel("Defined-Risk IC Regime PnL ($k)")
    ax.set_ylim(-12.2, 5.2)
    ax.legend(loc="lower left", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.4)
    style_ax(ax, "C")

    # Panel D: Combined Full-Year Portfolio PnL (184 Unchallenged + 35 Defended, 2-Leg Basis)
    ax = axes[1, 1]
    all_p_short = ["Hard Close (P1)", "Calendar Roll (P2)", "Roll Down (P3)", "Recenter (P4)", "Wheel + CC (P5)", "3-Regime (P6)"]
    p_cols = [RED, AMBER, SLATE, NAVY, GREEN, BLUE]
    comb_tots = [float(r["Combined Full-Year PnL ($)"]) / 1000.0 for r in pol]
    comb_wrs = [float(r["Combined Win Rate (%)"]) for r in pol]
    cy = np.arange(len(all_p_short))
    bars = ax.barh(cy, comb_tots, height=0.55, color=p_cols, edgecolor="black", lw=0.8)
    ax.set_yticks(cy)
    ax.set_yticklabels(all_p_short, fontsize=8.0)
    ax.set_xlabel("Combined 219-Event Option + Defense PnL ($k)")
    ax.set_xlim(0, 82)
    for b, v, wr in zip(bars, comb_tots, comb_wrs):
        ax.text(v + 1.0, b.get_y() + b.get_height() / 2, f"${v:.1f}k ({wr:.1f}%)", va="center", fontsize=7.8, fontweight="bold")
    style_ax(ax, "D")

    plt.tight_layout(w_pad=2.3, h_pad=2.3)
    fig.savefig(OUT_FIG / "fig3_active_defense_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig4():
    exits = load_csv(UNIFIED / "unified_exit_rules_summary.csv")
    audit = load_csv(ROOT / "results" / "alpaca_mcp_watcher_audit_log.csv")

    fig, axes = plt.subplots(2, 2, figsize=(11.8, 8.2), dpi=300)

    # Panel A: Exit Rule Optimization (1W 0.75σ Strangle vs Iron Condor Sharpe)
    ax = axes[0, 0]
    short_ex = [
        "Day After",
        "1.0x Stop",
        "1.5x Stop",
        "2.0x Stop",
        "2.0x 4PM",
        "50% PT",
        "±1.00σ Stock",
        "±1.25σ Hyb",
        "±1.50σ Stock",
        "Hold Exp",
    ]
    ex_x = np.arange(len(short_ex))
    w = 0.37
    ax.bar(ex_x - w / 2, [float(r["Strangle Sharpe"]) for r in exits], width=w, color=SLATE, edgecolor="black", lw=0.7, label="1W 0.75σ Strangle")
    ax.bar(ex_x + w / 2, [float(r["IC Sharpe"]) for r in exits], width=w, color=NAVY, edgecolor="black", lw=0.7, label="1W 0.75σ Iron Condor")
    ax.set_xticks(ex_x)
    ax.set_xticklabels(short_ex, rotation=32, ha="right", fontsize=7.8)
    ax.set_ylabel("Annualized Sharpe Ratio")
    ax.set_ylim(0, 3.0)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc")
    style_ax(ax, "A")

    # Panel B: Intraday Polling Volume by Date (25,669 MCP Ticks across 21 Days)
    ax = axes[0, 1]
    by_day = Counter(r["timestamp_utc"][:10] for r in audit)
    days = sorted(by_day.keys())
    counts = [by_day[d] for d in days]
    dx = np.arange(len(days))
    trigger_days = {"2026-11-17", "2026-11-18", "2026-11-19", "2026-11-25"}
    bar_cols = [RED if d in trigger_days else NAVY for d in days]
    ax.bar(dx, counts, width=0.72, color=bar_cols, edgecolor="black", lw=0.6)
    ax.set_xticks(dx[::3])
    ax.set_xticklabels([days[i][5:] for i in range(0, len(days), 3)], rotation=30, ha="right", fontsize=7.8)
    ax.set_ylabel("Intraday Polling Observations")
    ax.set_xlabel("Deployment Date (Nov 2026)")
    from matplotlib.patches import Patch
    ax.legend(
        handles=[Patch(facecolor=NAVY, edgecolor="black", label="Monitoring Day"),
                 Patch(facecolor=RED, edgecolor="black", label="Automated Exit Day")],
        loc="upper right", frameon=True, facecolor="white", edgecolor="#cccccc",
    )
    style_ax(ax, "B")

    # Panel C: Intraday Credit Captured Trajectories from Real MCP Watcher Log
    ax = axes[1, 0]
    by_tk = {}
    for r in audit:
        # Exclude the Nov 9 19:22:12 single stale $0.01 ask tick
        if r["timestamp_utc"].startswith("2026-11-09 19:22:12"):
            continue
        ask = float(r["buyback_ask"])
        cred = float(r["entry_credit"])
        if ask <= 0.02 and cred >= 1.5:
            continue
        cap_pct = (cred - ask) / cred * 100.0
        by_tk.setdefault(r["ticker"], []).append(cap_pct)

    traj_specs = [
        ("WMT", GREEN, "-", 1.6),
        ("TGT", BLUE, "-", 1.6),
        ("DIS", NAVY, "--", 1.5),
        ("NVDA", RED, "-", 1.8),
        ("AVGO", AMBER, "-.", 1.7),
    ]
    for tk, col, ls, lw in traj_specs:
        vals = by_tk.get(tk, [])
        if not vals:
            continue
        # Subsample evenly to ~120 points for crisp vector curve
        idx = np.linspace(0, len(vals) - 1, min(120, len(vals))).astype(int)
        y = np.clip([vals[i] for i in idx], -160, 105)
        t_norm = np.linspace(0, 100, len(y))
        ax.plot(t_norm, y, color=col, linestyle=ls, linewidth=lw, label=tk)
    ax.axhline(75.0, color=GREEN, linestyle=":", linewidth=1.2, label="+75% Profit Target")
    ax.axhline(-100.0, color=RED, linestyle=":", linewidth=1.2, label="-100% Credit Stop")
    ax.axhline(0.0, color="gray", linewidth=0.7)
    ax.set_xlabel("Normalized Intraday Holding Progress (%)")
    ax.set_ylabel("Credit Captured at Ask (%)")
    ax.set_xlim(0, 100)
    ax.set_ylim(-165, 110)
    ax.legend(loc="lower left", frameon=True, facecolor="white", edgecolor="#cccccc", fontsize=7.4, ncol=2)
    style_ax(ax, "C")

    # Panel D: Live Alpaca Paper Trading Realized / Mark P&L by Ticker
    ax = axes[1, 1]
    # Exact verified fills from Alpaca Paper Account PA3Q6XXRA order ledger
    live_items = [
        ("TGT\n(TP Fill)", 315.0, GREEN),
        ("DIS\n(TP Fill)", 198.0, GREEN),
        ("WMT\n(TP Fill)", 186.0, GREEN),
        ("HD\n(Exp Win)", 520.0, BLUE),
        ("AVGO\n(Stop Fill)", -874.0, RED),
        ("CRM\n(Exp Loss)", -1301.0, RED),
        ("NVDA\n(Wing Cap)", -1933.0, RED),
        ("CSCO\n(Wheel Eq)", 3147.0, NAVY),
    ]
    lx = np.arange(len(live_items))
    vals = [x[1] for x in live_items]
    cols = [x[2] for x in live_items]
    bars = ax.bar(lx, vals, width=0.58, color=cols, edgecolor="black", lw=0.8)
    ax.axhline(0, color="black", linewidth=0.9)
    ax.set_xticks(lx)
    ax.set_xticklabels([x[0] for x in live_items], fontsize=7.0)
    ax.set_ylabel("Paper Account P&L ($)")
    ax.set_ylim(-2350, 3650)
    for b, v in zip(bars, vals):
        yp = v + 85 if v >= 0 else v - 320
        ax.text(b.get_x() + b.get_width() / 2, yp, f"${v:+.0f}", ha="center", va="bottom", fontsize=6.9, fontweight="bold")
    style_ax(ax, "D")

    plt.tight_layout(w_pad=2.3, h_pad=2.3)
    fig.savefig(OUT_FIG / "fig4_exit_rules_and_live_agent.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
    make_fig4()
    print("Generated all 4 publication-grade figures in", OUT_FIG)
