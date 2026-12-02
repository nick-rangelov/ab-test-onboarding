"""Generate a SYNTHETIC onboarding experiment for a fictional neobank.

Everything here is simulated. No real customer data is used.

Scenario
--------
Control:   standard onboarding (profile -> KYC -> card order -> first top-up)
Treatment: "card-first" onboarding (virtual card is shown right after KYC and
           the first top-up is offered inside the card-activation screen).

Primary metric : activated_7d  = user made a first card payment within 7 days
Guardrails     : support_ticket_7d (should not rise), d30_retained (should not fall)

Planted ground truth (so the analysis can be checked against it):
  - baseline activation 38 %, true overall lift about +2 pp
  - lift is larger on Android (+3.2 pp) than on iOS (+0.8 pp)
  - treatment slightly raises support tickets (+0.5 pp)
  - ~1.5 % of rows are duplicated (logging bug) and must be removed
"""
import numpy as np
import pandas as pd

SEED = 42
N_USERS = 36_000
rng = np.random.default_rng(SEED)

dates = pd.date_range("2026-10-05", periods=14, freq="D")
users = pd.DataFrame({
    "user_id": np.arange(1, N_USERS + 1),
    "signup_date": rng.choice(dates, N_USERS),
    "platform": rng.choice(["iOS", "Android"], N_USERS, p=[0.55, 0.45]),
    "channel": rng.choice(["organic", "paid", "referral"], N_USERS, p=[0.5, 0.3, 0.2]),
    "country": rng.choice(["DE", "NL", "FR", "ES", "IT"], N_USERS, p=[0.3, 0.2, 0.2, 0.15, 0.15]),
})
# 50/50 randomisation at user level
users["variant"] = rng.choice(["control", "treatment"], N_USERS)

# baseline activation depends on channel (a nuisance factor)
base = users["channel"].map({"organic": 0.40, "paid": 0.32, "referral": 0.46}).to_numpy()
base = base + (users["platform"].eq("iOS").to_numpy() * 0.01)

lift = np.where(users["platform"].eq("Android"), 0.032, 0.008)
p_act = base + np.where(users["variant"].eq("treatment"), lift, 0.0)
users["activated_7d"] = (rng.random(N_USERS) < p_act).astype(int)

# payments in first 7 days (only for activated users)
users["card_payments_7d"] = np.where(users["activated_7d"] == 1, rng.poisson(3.2, N_USERS) + 1, 0)

# guardrails
p_ticket = 0.060 + np.where(users["variant"].eq("treatment"), 0.005, 0.0)
users["support_ticket_7d"] = (rng.random(N_USERS) < p_ticket).astype(int)
p_ret = 0.28 + 0.25 * users["activated_7d"].to_numpy()
users["d30_retained"] = (rng.random(N_USERS) < p_ret).astype(int)

# logging bug: ~1.5 % duplicated rows
dups = users.sample(frac=0.015, random_state=SEED)
raw = pd.concat([users, dups]).sample(frac=1, random_state=SEED).reset_index(drop=True)
raw["signup_date"] = raw["signup_date"].dt.strftime("%Y-%m-%d")

raw.to_csv("data/experiment_raw.csv", index=False)
print(f"wrote data/experiment_raw.csv rows={len(raw):,} unique_users={raw.user_id.nunique():,}")
