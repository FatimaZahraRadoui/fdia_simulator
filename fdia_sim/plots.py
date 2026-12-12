"""Matplotlib figures (thread-safe: Figure objects, no pyplot state)."""
import base64
import io
import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure

matplotlib.rcParams.update({"figure.facecolor": "#172235", "axes.facecolor": "#0F1A2B", "savefig.facecolor": "#172235",
    "axes.edgecolor": "#475569", "axes.labelcolor": "#CBD5E1", "text.color": "#E2E8F0", "xtick.color": "#94A3B8",
    "ytick.color": "#94A3B8", "axes.grid": True, "grid.color": "#334155", "grid.alpha": 0.5,
    "legend.facecolor": "#1E293B", "legend.edgecolor": "#334155"})
C_TRUE, C_ATT, C_MIT, C_REF = "#cbd5e1", "#ef4444", "#38bdf8", "#22c55e"


def fig_to_b64(fig, dpi=110):
    """Render a figure as a base64 PNG string."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _window(res, cfg, before_days=2.0, after_days=4.0):
    a = res["attack"]
    return max(0, int(a.onset - before_days * 144)), min(cfg.steps, int(a.end + after_days * 144))


def fig_timeline(res, cfg, use_mitigated=False):
    """Moisture, received readings, alarms and valve around the attack."""
    use = use_mitigated and res.get("mit") is not None
    ep = res["mit"] if use else res["att"]
    lo, hi = _window(res, cfg)
    x = np.arange(lo, hi) / 144.0
    fig = Figure(figsize=(9, 5))
    ax, axv = fig.subplots(2, 1, sharex=True, gridspec_kw=dict(height_ratios=[4, 1], hspace=0.08))
    a = res["attack"]
    fused = ep.received[lo:hi].mean(axis=1)
    ax.axvspan(a.onset / 144.0, a.end / 144.0, color="#ef4444", alpha=0.2, label="fenêtre d'attaque")
    alarm = ep.alarm[lo:hi]
    if alarm.any():
        ax.fill_between(x, 8, 45, where=alarm, color="#f39c12", alpha=0.25, step="mid", label="alarme")
    ax.plot(x, res["ref"].theta[lo:hi], color=C_REF, lw=1.2, ls="--", label="fonctionnement sain")
    ax.plot(x, ep.honest[lo:hi].mean(axis=1), color="#a78bfa", lw=0.8, label="mesure réelle des capteurs")
    ax.plot(x, ep.theta[lo:hi], color=C_TRUE, lw=1.8, label="humidité réelle du sol")
    ax.plot(x, fused, color=C_ATT, lw=1.0, label="mesure reçue (fusion)")
    if use:
        ax.plot(x, ep.ctrl_in[lo:hi], color=C_MIT, lw=1.0, ls="--", label="entrée du contrôleur")
    ax.axhline(cfg.theta_low, color="#38bdf8", ls=":", lw=1, label="seuil d'irrigation")
    ax.axhline(cfg.theta_high, color="#38bdf8", ls=":", lw=0.8)
    ax.set_ylim(max(8, min(ep.theta[lo:hi].min(), fused.min()) - 3), min(45, max(ep.theta[lo:hi].max(), fused.max()) + 3))
    hit = np.flatnonzero(res["att"].alarm[a.onset:a.end])
    marks = [(a.onset, "début attaque", "#ef4444"), (a.end, "fin attaque", "#f59e0b")]
    if len(hit):
        marks.append((a.onset + int(hit[0]), "1ère alarme", "#fbbf24"))
    for s, txt, c in marks:
        if lo <= s < hi:
            ax.axvline(s / 144.0, color=c, lw=1.2)
            ax.text(s / 144.0, ax.get_ylim()[1], " " + txt, color=c, fontsize=7, va="top", rotation=90)
    ax.set_ylabel("humidité du sol (%)")
    ax.legend(loc="upper right", fontsize=7, ncol=3, framealpha=0.9)
    ax.set_title("Humidité, mesures reçues et alarmes" + (" (mitigation active)" if use else ""), fontsize=10)
    axv.fill_between(x, 0, ep.valve[lo:hi], color=C_MIT, step="mid")
    axv.set_yticks([0, 1]); axv.set_yticklabels(["fermée", "ouverte"], fontsize=7)
    axv.set_ylabel("vanne", fontsize=8); axv.set_xlabel("temps (jours)")
    return fig


def fig_compare(res, cfg):
    """True moisture and cumulative water of the runs."""
    runs = [("référence saine", res["ref"], C_REF), ("attaque, sans détection", res["att"], C_ATT)]
    if res.get("mit") is not None:
        runs.append(("attaque + mitigation", res["mit"], C_MIT))
    a = res["attack"]
    lo, hi = _window(res, cfg)
    x = np.arange(lo, hi) / 144.0
    fig = Figure(figsize=(11, 3.6))
    ax1, ax2 = fig.subplots(1, 2)
    for name, ep, col in runs:
        ax1.plot(x, ep.theta[lo:hi], color=col, lw=1.4, label=name)
    ax1.axvspan(a.onset / 144.0, a.end / 144.0, color="#ef4444", alpha=0.2)
    ax1.axhline(cfg.stress_below, color="#94a3b8", ls=":", lw=0.8)
    ax1.axhline(cfg.waste_above, color="#94a3b8", ls=":", lw=0.8)
    ax1.set_xlabel("temps (jours)"); ax1.set_ylabel("humidité réelle (%)")
    ax1.set_title("Effet sur l'humidité réelle du sol", fontsize=10)
    ax1.legend(fontsize=7)
    for name, ep, col in runs:
        cum = np.cumsum(ep.valve) * 10 * cfg.flow_l_per_min / 1000.0
        ax2.plot(np.arange(cfg.steps) / 144.0, cum, color=col, lw=1.4, label=name)
    ax2.set_xlabel("temps (jours)"); ax2.set_ylabel("eau cumulée (m$^3$)")
    ax2.set_title("Eau d'irrigation cumulée", fontsize=10)
    fig.tight_layout()
    return fig


def fig_importance(det, top=10):
    """Bar chart of the most important Random Forest features."""
    fig = Figure(figsize=(5, 3.2))
    ax = fig.subplots()
    imp = det.importances()[:top][::-1]
    ax.barh([n for n, _ in imp], [v for _, v in imp], color="#38bdf8")
    ax.set_xlabel("importance (baisse moyenne d'impureté)")
    ax.set_title("Importance des variables (Random Forest)", fontsize=10)
    fig.tight_layout()
    return fig
