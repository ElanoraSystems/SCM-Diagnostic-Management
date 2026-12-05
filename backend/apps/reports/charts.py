"""Honest charts (RP-03): no 3D, values printed on the marks, accessible labels in addition to colour,
unavailable data shown explicitly, missing periods never interpolated. Each returns PNG bytes."""

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NAVY, BLUE, SKY, GREY = "#102038", "#305890", "#5b94cf", "#8a94a3"
BAND_COLOURS = {"Critical": "#b3261e", "Vulnerable": "#d9822b", "Developing": "#e0b84a", "Established": "#6aa56e",
                "Advanced": "#3a8a5c", "Transformational": "#1f6b4a"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})


def _png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _empty(msg="No data available for this period"):
    fig, ax = plt.subplots(figsize=(6.2, 1.6))
    ax.axis("off")
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=GREY, fontsize=11)
    return _png(fig)


def band_of(score):
    for lo, name in ((90, "Transformational"), (80, "Advanced"), (60, "Established"), (40, "Developing"),
                     (20, "Vulnerable"), (0, "Critical")):
        if score >= lo:
            return name


def domain_bars(domains):
    """domains: list of (label, score or None, coverage)."""
    if not domains:
        return _empty()
    fig, ax = plt.subplots(figsize=(6.4, 0.38 * len(domains) + 0.8))
    labels = [d[0] for d in domains][::-1]
    for i, (name, score, cov) in enumerate(domains[::-1]):
        if score is None:
            ax.text(1, i, "Not assessed", va="center", color=GREY)
            continue
        ax.barh(i, score, color=BAND_COLOURS[band_of(score)])
        ax.text(score + 1, i, f"{score:.1f}  ({band_of(score)}, coverage {cov * 100:.0f}%)", va="center", fontsize=8)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels)
    ax.set_xlim(0, 125)
    ax.set_xlabel("Domain score (0–100)")
    for x in (20, 40, 60, 80):
        ax.axvline(x, color="#d7dee8", lw=0.8, zorder=0)
    return _png(fig)


def heatmap(rows, dims):
    """rows: list of (domain label, [ (score or None, critical, na) per dimension ])."""
    if not rows:
        return _empty()
    fig, ax = plt.subplots(figsize=(6.4, 0.42 * len(rows) + 1.1))
    shades = ["#f6d6d3", "#f9e3c8", "#fbf0c9", "#dcedc8", "#bfe0c8", "#9fd1b4"]
    for r, (label, cells) in enumerate(rows):
        for c, (score, crit, na) in enumerate(cells):
            colour = "#eeeeee" if score is None else shades[score]
            ax.add_patch(plt.Rectangle((c, len(rows) - 1 - r), 1, 1, facecolor=colour, edgecolor="white", lw=2))
            text = "N/A" if na else "—" if score is None else f"{score}{'▲' if crit else ''}"
            ax.text(c + 0.5, len(rows) - 0.5 - r, text, ha="center", va="center", fontsize=9, color=NAVY)
    ax.set_xlim(0, len(dims))
    ax.set_ylim(0, len(rows))
    ax.set_xticks([i + 0.5 for i in range(len(dims))])
    ax.set_xticklabels(dims)
    ax.xaxis.tick_top()
    ax.set_yticks([len(rows) - 0.5 - i for i in range(len(rows))])
    ax.set_yticklabels([r[0] for r in rows])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    return _png(fig)


RISK_COLOURS = {"Critical": ("#b3261e", "white"), "High": ("#e08a2e", NAVY), "Medium": ("#f0cf5c", NAVY),
                "Low": ("#8cc29a", NAVY), "Not assessed": ("#e4e7ec", GREY), "N/A": ("#f4f5f7", GREY)}
RISK_SHORT = {"Critical": "Crit", "High": "High", "Medium": "Med", "Low": "Low", "Not assessed": "?", "N/A": "N/A"}


def risk_heatmap(rows, dims):
    """rows: list of (area label, [ (level, risk score or None, critical) per dimension ]). The level is
    printed in every cell, so the chart never relies on colour alone; a grey '?' means not assessed."""
    if not rows:
        return _empty()
    fig, ax = plt.subplots(figsize=(7.2, 0.5 * len(rows) + 1.5))
    for r, (label, cells) in enumerate(rows):
        for c, (level, risk, crit) in enumerate(cells):
            fill, ink = RISK_COLOURS.get(level, RISK_COLOURS["N/A"])
            ax.add_patch(plt.Rectangle((c, len(rows) - 1 - r), 1, 1, facecolor=fill, edgecolor="white", lw=2))
            txt = RISK_SHORT.get(level, "")
            if risk is not None:
                txt += f" {risk}"
            ax.text(c + 0.5, len(rows) - 0.5 - r, txt + ("*" if crit else ""), ha="center", va="center", fontsize=8,
                    color=ink, fontweight="bold" if level in ("Critical", "High") else "normal")
    ax.set_xlim(0, len(dims))
    ax.set_ylim(0, len(rows))
    ax.set_xticks([i + 0.5 for i in range(len(dims))])
    ax.set_xticklabels([d.replace(" ", "\n", 1) for d in dims], fontsize=8)
    ax.xaxis.tick_top()
    ax.set_yticks([len(rows) - 0.5 - i for i in range(len(rows))])
    ax.set_yticklabels([r[0] for r in rows], fontsize=8)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    return _png(fig)


def gap_chart(gaps):
    if not gaps or not sum(gaps.values()):
        return _empty("No maturity gaps against approved targets")
    items = sorted(gaps.items(), key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(6.2, 0.34 * len(items) + 0.8))
    ax.barh([k for k, _ in items], [v for _, v in items], color=BLUE)
    for i, (_, v) in enumerate(items):
        ax.text(v + 0.1, i, str(v), va="center", fontsize=8)
    ax.set_xlabel("Maturity levels below target (sum of indicator gaps)")
    return _png(fig)


def priority_bars(dist):
    keys = ["P1", "P2", "P3", "P4"]
    vals = [dist.get(k, 0) for k in keys]
    if not any(vals):
        return _empty("No approved interventions yet")
    fig, ax = plt.subplots(figsize=(4.6, 2.4))
    ax.bar(keys, vals, color=[BAND_COLOURS["Critical"], BAND_COLOURS["Vulnerable"], BAND_COLOURS["Developing"], BLUE])
    for i, v in enumerate(vals):
        ax.text(i, v + 0.05, str(v), ha="center")
    ax.set_ylabel("Interventions")
    return _png(fig)


def kpi_trend(name, series, unit):
    pts = [(p["period"], None if p["missing"] or p["actual"] is None else float(p["actual"])) for p in series]
    if not any(v is not None for _, v in pts):
        return _empty(f"No {name} data")
    fig, ax = plt.subplots(figsize=(6.2, 2.6))
    xs = list(range(len(pts)))
    runs, cur = [], []
    for x, (_, v) in zip(xs, pts):  # break the line at missing periods: never interpolate
        if v is None:
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append((x, v))
    if cur:
        runs.append(cur)
    for run in runs:
        ax.plot([a for a, _ in run], [b for _, b in run], marker="o", color=BLUE)
        for a, b in run:
            ax.annotate(f"{b:g}", (a, b), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8)
    for x, (_, v) in zip(xs, pts):
        if v is None:
            ax.text(x, ax.get_ylim()[0], "missing", rotation=90, va="bottom", color=GREY, fontsize=8)
    t = [p["target"] for p in series if p.get("target") not in (None, "None")]
    if t:
        ax.axhline(float(t[-1]), color=NAVY, ls="--", lw=1)
        ax.text(len(pts) - 1, float(t[-1]), " target", va="bottom", ha="right", color=NAVY, fontsize=8)
    ax.set_xticks(xs)
    ax.set_xticklabels([p for p, _ in pts], rotation=45, ha="right")
    ax.set_ylabel(unit)
    ax.set_title(name, loc="left", fontsize=10)
    return _png(fig)


def waterfall(flow):
    """flow: one summary row (opening, in, sold, residue, other, closing) in tonnes."""
    if not flow:
        return _empty("No material-flow records")
    f = {k: float(flow[k]) for k in ("stock_open", "tonnes_in", "tonnes_out", "residue", "other_out", "stock_close")}
    steps = [("Opening stock", f["stock_open"]), ("Received", f["tonnes_in"]), ("Sold / dispatched", -f["tonnes_out"]),
             ("Residue to landfill", -f["residue"]), ("Other out", -f["other_out"])]
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    run = 0.0
    for i, (label, v) in enumerate(steps):
        ax.bar(i, v, bottom=run if v < 0 else run, color=BLUE if v >= 0 else BAND_COLOURS["Vulnerable"])
        ax.text(i, run + v / 2, f"{v:+.1f}" if i else f"{v:.1f}", ha="center", va="center", color="white", fontsize=8)
        run += v
    ax.bar(len(steps), f["stock_close"], color=NAVY)
    ax.text(len(steps), f["stock_close"] / 2, f"{f['stock_close']:.1f}", ha="center", color="white", fontsize=8)
    gap = run - f["stock_close"]
    ax.set_xticks(range(len(steps) + 1))
    ax.set_xticklabels([s[0] for s in steps] + ["Closing (recorded)"], rotation=30, ha="right")
    ax.set_ylabel("Tonnes")
    ax.set_title(f"Unexplained difference: {gap:+.1f} t", loc="left", fontsize=10)
    return _png(fig)


def gantt(actions):
    """actions: list of (label, horizon '30'|'60'|'90'|'long', stage)."""
    if not actions:
        return _empty("No approved actions to schedule")
    span = {"30": (0, 30), "60": (30, 60), "90": (60, 90), "long": (90, 180)}
    colours = {2: SKY, 3: BLUE, 4: NAVY, 5: GREY}
    fig, ax = plt.subplots(figsize=(6.6, 0.32 * len(actions) + 1.0))
    for i, (label, hz, stage) in enumerate(actions[::-1]):
        a, b = span.get(hz, span["long"])
        ax.barh(i, b - a, left=a, color=colours.get(stage, BLUE))
        ax.text(b + 2, i, f"Stage {stage}", va="center", fontsize=7)
    ax.set_yticks(range(len(actions)))
    ax.set_yticklabels([a[0][:44] for a in actions[::-1]], fontsize=7)
    ax.set_xticks([0, 30, 60, 90, 180])
    ax.set_xticklabels(["Start", "30 d", "60 d", "90 d", "Longer term"])
    return _png(fig)
