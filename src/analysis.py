"""A/B test analysis: onboarding "card-first" vs control (synthetic data).

Steps: data quality -> SRM -> balance -> primary metric -> guardrails ->
segments (multiple-comparison aware) -> power -> peeking simulation.
Writes results.md and figures/.
"""
import duckdb
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ALPHA = 0.05
rng = np.random.default_rng(7)

con = duckdb.connect()
con.execute("CREATE TABLE experiment_raw AS SELECT * FROM read_csv_auto('data/experiment_raw.csv')")
con.execute(open("sql/metrics.sql").read())

out = []          # lines for results.md
def say(s=""):
    print(s); out.append(s)

# ---------- helpers ----------
def two_prop(x1, n1, x0, n0):
    """Return diff (T-C), 95% CI (unpooled), z, two-sided p (pooled z-test)."""
    p1, p0 = x1 / n1, x0 / n0
    diff = p1 - p0
    se_u = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    ci = (diff - 1.96 * se_u, diff + 1.96 * se_u)
    pp = (x1 + x0) / (n1 + n0)
    se_p = np.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n0))
    z = diff / se_p
    p = 2 * (1 - stats.norm.cdf(abs(z)))
    return diff, ci, z, p

def sample_size_per_arm(p0, mde_abs, alpha=0.05, power=0.8):
    p1 = p0 + mde_abs
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    pbar = (p0 + p1) / 2
    num = (za * np.sqrt(2 * pbar * (1 - pbar)) + zb * np.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2
    return int(np.ceil(num / mde_abs ** 2))

# ---------- 1. data quality ----------
raw_rows = con.execute("SELECT COUNT(*) FROM experiment_raw").fetchone()[0]
users_n = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
say("# Results (synthetic data)\n")
say("## 1. Data quality")
say(f"- Raw rows: {raw_rows:,}; unique users after de-duplication: {users_n:,}; "
    f"duplicates removed: {raw_rows - users_n:,} ({(raw_rows - users_n) / raw_rows:.1%}).\n")

# ---------- 2. SRM ----------
srm = con.execute("SELECT * FROM srm_counts ORDER BY variant").df().set_index("variant")["n"]
chi2, p_srm = stats.chisquare(srm.values)          # expected 50/50
say("## 2. Sample ratio mismatch (SRM)")
say(f"- control {srm['control']:,} / treatment {srm['treatment']:,}; chi-square p = {p_srm:.3f} "
    f"-> {'SRM detected, STOP and investigate' if p_srm < 0.001 else 'no SRM (threshold p < 0.001)'}.\n")

# ---------- 3. balance ----------
bal = con.execute("SELECT * FROM balance_channel").df()
chi2b, p_bal, _, _ = stats.chi2_contingency(bal[["control_n", "treatment_n"]].values)
say("## 3. Randomisation balance (channel)")
say(f"- chi-square p = {p_bal:.3f} -> {'imbalance' if p_bal < 0.01 else 'balanced'}.\n")

# ---------- 4. primary metric ----------
m = con.execute("SELECT * FROM metrics_by_variant").df().set_index("variant")
c, t = m.loc["control"], m.loc["treatment"]
d, ci, z, p = two_prop(t.activated, t.n, c.activated, c.n)
say("## 4. Primary metric: 7-day activation")
say(f"- control {c.activation_rate:.2%} (n={int(c.n):,}), treatment {t.activation_rate:.2%} (n={int(t.n):,})")
say(f"- absolute lift {d * 100:+.2f} pp, 95% CI [{ci[0] * 100:+.2f}, {ci[1] * 100:+.2f}] pp; "
    f"relative lift {d / c.activation_rate:+.1%}; z = {z:.2f}; p = {p:.4f}\n")

# ---------- 5. guardrails ----------
say("## 5. Guardrail metrics")
guard_rows = []
for name, xc, xt in [("support ticket in 7d", "tickets", "tickets"), ("30-day retention", "retained", "retained")]:
    dd, cc, zz, pp = two_prop(t[xt], t.n, c[xc], c.n)
    guard_rows.append((name, dd, cc, pp))
    say(f"- {name}: {dd * 100:+.2f} pp, 95% CI [{cc[0] * 100:+.2f}, {cc[1] * 100:+.2f}] pp, p = {pp:.3f}")
say("")

# ---------- 6. segments ----------
seg = con.execute("SELECT * FROM metrics_by_platform").df()
say("## 6. Segment lift by platform (Bonferroni, 2 tests)")
seg_res = []
for plat, g in seg.groupby("platform"):
    gc, gt = g[g.variant == "control"].iloc[0], g[g.variant == "treatment"].iloc[0]
    dd, cc, zz, pp = two_prop(gt.activated, gt.n, gc.activated, gc.n)
    p_adj = min(1.0, pp * 2)
    seg_res.append((plat, dd, cc, p_adj))
    say(f"- {plat}: {dd * 100:+.2f} pp, 95% CI [{cc[0] * 100:+.2f}, {cc[1] * 100:+.2f}] pp, adjusted p = {p_adj:.4f}")
# interaction test: difference of lifts
(_, d_a, ci_a, _), (_, d_i, ci_i, _) = seg_res
se_a, se_i = (ci_a[1] - ci_a[0]) / 3.92, (ci_i[1] - ci_i[0]) / 3.92
z_int = (d_a - d_i) / np.sqrt(se_a ** 2 + se_i ** 2)
p_int = 2 * (1 - stats.norm.cdf(abs(z_int)))
say(f"- Android vs iOS lift difference: {(d_a - d_i) * 100:+.2f} pp, p = {p_int:.3f}\n")

# ---------- 7. power ----------
say("## 7. Power and planning")
base = c.activation_rate
for mde in (0.01, 0.02, 0.03):
    say(f"- baseline {base:.1%}, MDE {mde * 100:.0f} pp, 80% power: {sample_size_per_arm(base, mde):,} users per arm")
say(f"- Experiment had {int(c.n):,} control users per arm, so it was "
    f"{'adequately' if int(c.n) >= sample_size_per_arm(base, 0.02) else 'under'}-powered for a 2 pp effect.\n")

# ---------- 8. peeking simulation ----------
say("## 8. Why not stop at the first p < 0.05? (A/A simulation)")
SIMS, LOOKS, CHUNK, P0 = 2000, 10, 1000, 0.38
xa = rng.binomial(CHUNK, P0, size=(SIMS, LOOKS)).cumsum(axis=1)
xb = rng.binomial(CHUNK, P0, size=(SIMS, LOOKS)).cumsum(axis=1)
n_cum = CHUNK * np.arange(1, LOOKS + 1)
pp_ = (xa + xb) / (2 * n_cum)
z_ = (xb / n_cum - xa / n_cum) / np.sqrt(pp_ * (1 - pp_) * 2 / n_cum)
sig = np.abs(z_) > 1.96
fp_final = sig[:, -1].mean()
fp_peek = sig.any(axis=1).mean()
say(f"- {SIMS:,} experiments with NO true effect, {LOOKS} looks each: "
    f"false-positive rate {fp_final:.1%} with one final look vs {fp_peek:.1%} if stopping at the first significant look.\n")

# ---------- 9. daily drift ----------
daily = con.execute("SELECT * FROM daily_rate").df()

# ---------- charts ----------
BLUE, GREY, INK = "#2a6fdb", "#8a8f98", "#222222"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#bbbbbb", "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK})

# fig 1: activation by variant, point + 95% CI (no truncated bars)
fig, ax = plt.subplots(figsize=(5.5, 2.8))
for i, (lab, row, col) in enumerate([("Treatment", t, BLUE), ("Control", c, GREY)]):
    p_ = row.activation_rate
    se = np.sqrt(p_ * (1 - p_) / row.n)
    ax.plot([(p_ - 1.96 * se) * 100, (p_ + 1.96 * se) * 100], [i, i], color=col, lw=2)
    ax.plot(p_ * 100, i, "o", color=col, ms=8)
    ax.text((p_ + 1.96 * se) * 100 + 0.15, i, f"{p_:.1%}", va="center", fontsize=10)
ax.set_yticks([0, 1]); ax.set_yticklabels(["Treatment", "Control"]); ax.set_ylim(-0.6, 1.6)
ax.set_xlim(37.5, 43); ax.set_xlabel("7-day activation (%), 95% CI")
ax.set_title(f"Lift {d * 100:+.1f} pp (95% CI {ci[0] * 100:+.1f} to {ci[1] * 100:+.1f})", loc="left", fontsize=11)
fig.tight_layout(); fig.savefig("figures/activation_by_variant.png", dpi=160); plt.close(fig)

# fig 2: segment lift forest
fig, ax = plt.subplots(figsize=(5.5, 2.8))
rows = [("Overall", d, ci)] + [(p_, dd, cc) for p_, dd, cc, _ in seg_res]
for i, (lab, dd, cc) in enumerate(rows[::-1]):
    ax.plot(cc, [i, i], color=BLUE, lw=2)
    ax.plot(dd, i, "o", color=BLUE, ms=8)
    ax.text(cc[1] + 0.002, i, f"{dd * 100:+.1f} pp", va="center", fontsize=9)
ax.axvline(0, color="#999999", lw=1, ls="--")
ax.set_yticks(range(len(rows))); ax.set_yticklabels([r[0] for r in rows[::-1]])
ax.set_xlim(-0.025, 0.075)
ax.set_xticks([0, 0.02, 0.04, 0.06]); ax.set_xticklabels(["0", "2", "4", "6"])
ax.set_xlabel("Lift in 7-day activation (percentage points, 95% CI)")
ax.set_title("Lift by platform", loc="left", fontsize=11)
fig.tight_layout(); fig.savefig("figures/segment_lift.png", dpi=160); plt.close(fig)

# fig 3: peeking
fig, ax = plt.subplots(figsize=(5.5, 3.4))
ax.bar([0, 1], [fp_final * 100, fp_peek * 100], width=0.45, color=[GREY, BLUE]); ax.set_xlim(-0.5, 1.5)
for i, v in enumerate([fp_final, fp_peek]):
    ax.text(i, v * 100 + 0.5, f"{v:.1%}", ha="center")
ax.axhline(5, color="#999999", lw=1, ls="--"); ax.text(-0.3, 5.4, "5% target", fontsize=8, ha="left", color="#666666")
ax.set_xticks([0, 1]); ax.set_xticklabels(["One look at the end", f"Stop at first p<0.05\n({LOOKS} looks)"])
ax.set_ylabel("False positives in A/A tests (%)"); ax.set_ylim(0, max(25, fp_peek * 100 + 4))
ax.set_title("Peeking inflates false positives", loc="left", fontsize=11)
fig.tight_layout(); fig.savefig("figures/peeking.png", dpi=160); plt.close(fig)

# fig 4: daily activation drift (novelty check)
fig, ax = plt.subplots(figsize=(6.2, 3.2))
for v, col, lab in [("control", GREY, "Control"), ("treatment", BLUE, "Treatment")]:
    g = daily[daily.variant == v]
    ax.plot(pd.to_datetime(g.signup_date), g.activation_rate * 100, color=col, lw=2)
    ax.text(pd.to_datetime(g.signup_date).iloc[-1], g.activation_rate.iloc[-1] * 100, f"  {lab}", va="center", color=INK, fontsize=9)
ax.set_ylabel("7-day activation (%)"); ax.set_title("Daily activation by signup date", loc="left", fontsize=11)
fig.autofmt_xdate(); fig.tight_layout(); fig.savefig("figures/daily_activation.png", dpi=160); plt.close(fig)

open("results.md", "w").write("\n".join(out) + "\n")
