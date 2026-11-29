"""Audit indépendant des chiffres du dashboard.

Reproduit le pipeline de l'app puis vérifie :
- les identités comptables (coût des positions = net investi + PV réalisée),
- la cohérence MWR / TWR / gain en capital,
- la propriété définissant le XIRR (VAN ≈ 0 au taux trouvé),
- un recalcul indépendant des métriques de risque.
Chaque test affiche OK / ÉCART.
"""
import numpy as np
import pandas as pd
from pathlib import Path

from parser import load_csv
from portfolio import (compute_holdings, compute_traded_names,
                       compute_cashflow_summary)
from market import (resolve_tickers, fetch_prices, convert_to_eur,
                    fetch_history, convert_history_to_eur, get_currencies,
                    flag_price_mismatches)
from metrics import (compute_daily_value, compute_total_return,
                     compute_return_summary, compute_metrics, compute_xirr,
                     compute_asset_risk_return)

BENCH = "IWDA.AS"
TOL = 0.01          # tolérance absolue en € pour les identités
PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  {'✓' if cond else '✗'} {name}" + (f"  — {detail}" if detail else ""))


print("→ Chargement + prix (réseau)…")
# Charge le CSV local comme l'app (EN ou FR, le plus récent).
_csvs = sorted(Path(".").glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
_named = [p for p in _csvs if "transaction" in p.name.lower()]
CSV = str((_named or _csvs or ["transactions_export.csv"])[0])
df = load_csv(CSV)
print(f"  fichier : {CSV}")

# ── Pipeline IDENTIQUE à load_all (app.py) : sinon l'audit validerait un
#    calcul différent de celui affiché. Univers complet (positions vendues
#    incluses) + conversion pence + filet anti-prix-faux.
universe = fetch_prices(resolve_tickers(compute_traded_names(df)))
holdings = compute_holdings(df).merge(
    universe[["name", "ticker", "current_price", "currency"]], on="name", how="left")
holdings = convert_to_eur(holdings)

start = df["datetime"].min().strftime("%Y-%m-%d")
tickers = sorted(set(universe["ticker"].dropna())) + [BENCH]
prices = fetch_history(tickers, start)
ccy = get_currencies(universe); ccy[BENCH] = "EUR"
prices_eur = convert_history_to_eur(prices, ccy, start)

suspicious = [tk for tk, (_, _, ok)
              in flag_price_mismatches(df, universe, prices_eur).items() if not ok]
if suspicious:
    prices_eur = prices_eur.drop(columns=[t for t in suspicious if t in prices_eur.columns])
    holdings.loc[holdings["ticker"].isin(suspicious),
                 ["current_price", "price_eur", "value_eur"]] = np.nan
    print(f"  ⚠ tickers écartés (prix douteux) : {suspicious}")

holdings["pnl_eur"] = holdings["value_eur"] - holdings["total_cost"]
total_val = holdings["value_eur"].sum()
holdings["weight"] = holdings["value_eur"] / total_val * 100 if total_val else np.nan
port_value, returns, asset_values = compute_daily_value(df, universe, prices_eur)

cf = compute_cashflow_summary(df)
current_value = holdings.loc[holdings["value_eur"].notna(), "value_eur"].sum()
end_date = port_value.index[-1] if len(port_value) else None
tr = compute_total_return(cf, current_value)
rs = compute_return_summary(df, current_value, returns, end_date)
has_b = BENCH in prices_eur.columns
bench_ret = prices_eur[BENCH].pct_change().dropna() if has_b else None
metrics = compute_metrics(returns, bench_ret)

print("\n================  CHIFFRES  ================")
print(f"  net investi        : {cf['net_invested']:>12,.2f} €")
print(f"  valeur actuelle    : {current_value:>12,.2f} €")
print(f"  gain en capital    : {tr['capital_gain']:>12,.2f} €")
print(f"  PV réalisée        : {cf['realized_pnl']:>12,.2f} €")
print(f"  dividendes+intérêts: {tr['income']:>12,.2f} €")
print(f"  Rendement simple   : {rs['simple_return']:>12.4%}")
print(f"  MWR (XIRR, annuel) : {rs['mwr']:>12.4%}")
print(f"  TWR total          : {rs['twr_total']:>12.4%}")
print(f"  TWR annualisé      : {rs['twr_annual']:>12.4%}")
print(f"  jours de rendement : {len(returns):>12d}")

print("\n================  TESTS  ================")

# 1. Réconciliation des flux : net investi = achats − ventes
buys = -df.loc[df["type"] == "BUY", "net_amount"].sum()
sells = df.loc[df["type"] == "SELL", "net_amount"].sum()
check("net_invested = Σbuys − Σsells",
      abs(cf["net_invested"] - (buys - sells)) < TOL,
      f"{cf['net_invested']:.2f} vs {buys - sells:.2f}")

# 2. Identité comptable clé : coût des positions ouvertes = net investi + PV réalisée
#    (dérivée du coût moyen ; ignore l'effet des MERGER sur le coût, d'où tolérance élargie)
cost_held = holdings["total_cost"].sum()
identity = cf["net_invested"] + cf["realized_pnl"]
check("Σ coût positions = net_investi + PV_réalisée",
      abs(cost_held - identity) < 1.0,
      f"{cost_held:.2f} vs {identity:.2f} (écart {cost_held - identity:+.2f})")

# 3. Gain en capital = valeur actuelle − net investi
check("capital_gain = valeur − net_investi",
      abs(tr["capital_gain"] - (current_value - cf["net_invested"])) < TOL)

# 4. capital_gain = PV réalisée + PV latente (décomposition)
check("capital_gain = réalisé + latent",
      abs(tr["capital_gain"] - (tr["realized_pnl"] + tr["unrealized_pnl"])) < TOL)

# 5. MWR total = gain en capital / net investi (chiffre Trade Republic)
check("Rendement simple = capital_gain / net_investi",
      abs(rs["simple_return"] - tr["capital_gain"] / cf["net_invested"]) < 1e-9,
      f"{rs['simple_return']:.4%}")

# 6. XIRR : la VAN des flux au taux trouvé doit être ≈ 0 (propriété définissante)
trades = df[df["type"].isin(["BUY", "SELL"])]
dts = [pd.Timestamp(d).tz_localize(None).normalize() for d in trades["datetime"]]
amts = list(trades["net_amount"].astype(float))   # mêmes flux que l'app : frais inclus
dts.append(pd.Timestamp(end_date).normalize()); amts.append(float(current_value))
r = rs["mwr"]
t0 = min(dts)
years = np.array([(d - t0).days / 365.0 for d in dts])
npv = np.sum(np.array(amts) / (1 + r) ** years)
check("XIRR : VAN(taux) ≈ 0", abs(npv) < 1.0, f"VAN = {npv:+.4f} €")

# 7. MWR annualisé cohérent avec le total (même signe, ordre de grandeur plausible)
span_years = (end_date - df["datetime"].min().tz_localize(None)).days / 365.0
implied = (1 + rs["simple_return"]) ** (1 / span_years) - 1
check("MWR (XIRR) plausible vs rendement simple",
      np.sign(r) == np.sign(rs["simple_return"]) and abs(r - implied) < 0.15,
      f"annualisé {r:.2%}, borne naïve {implied:.2%} sur {span_years:.2f} ans")

# 8. TWR total recalculé indépendamment
twr_indep = float((1 + returns).prod() - 1)
check("TWR total = Π(1+r) − 1",
      abs(rs["twr_total"] - twr_indep) < 1e-9, f"{twr_indep:.4%}")

# 9. TWR annualisé recalculé
twr_ann_indep = float((1 + returns).prod() ** (252 / len(returns)) - 1)
check("TWR annualisé = growth^(252/n) − 1",
      abs(rs["twr_annual"] - twr_ann_indep) < 1e-9)

# 10. Volatilité recalculée
vol_indep = float(returns.std() * np.sqrt(252))
check("Volatilité = σ·√252",
      abs(float(metrics["Volatility"].strip("%")) / 100 - vol_indep) < 5e-4,
      f"{vol_indep:.2%}")

# 11. Max drawdown recalculé
cum = (1 + returns).cumprod()
dd_indep = float(((cum - cum.cummax()) / cum.cummax()).min())
check("Max drawdown recalculé",
      abs(float(metrics["Max drawdown"].strip("%")) / 100 - dd_indep) < 5e-4,
      f"{dd_indep:.2%}")

# 12. Beta hebdomadaire recalculé indépendamment : autre méthode que l'app
#     (indice de richesse relevé en fin de semaine, au lieu de composer les
#     rendements journaliers), puis régression cov/var.
if bench_ret is not None and "Beta" in metrics:
    common = returns.index.intersection(bench_ret.index)
    def _weekly(r):
        w = (1 + r.loc[common]).cumprod().resample("W").last().pct_change().dropna()
        return w.iloc[:-1]                       # semaine en cours incomplète
    p, b = _weekly(returns), _weekly(bench_ret)
    beta_indep = float(np.cov(p, b)[0, 1] / np.var(b, ddof=1))
    check("Beta (hebdo) = cov(p,b)/var(b)",
          abs(float(metrics["Beta"]) - beta_indep) < 5e-3, f"{beta_indep:.3f}")

# 13. Valeur du portefeuille = somme des positions valorisées
check("valeur = Σ value_eur des positions",
      abs(current_value - total_val) < 1.0 if holdings["value_eur"].notna().all()
      else True,
      f"{current_value:.2f}")

# 14. Positions sans prix (fausseraient MWR : coût compté, valeur absente)
unpriced = holdings["value_eur"].isna().sum()
check("toutes les positions ont un prix", unpriced == 0,
      f"{unpriced} sans prix" if unpriced else "0 sans prix")

# 15. asset_risk : cohérence des points affichés
ar = compute_asset_risk_return(holdings, prices_eur)
if ar is not None:
    ok_vol = (ar["volatility"] >= 0).all()
    check("scatter : volatilités ≥ 0 et finies",
          ok_vol and np.isfinite(ar[["volatility", "annual_return"]].values).all(),
          f"{len(ar)} actifs affichés")

print("\n================  RÉSUMÉ  ================")
print(f"  {len(PASS)} tests OK, {len(FAIL)} écart(s)")
if FAIL:
    print("  ⚠ à revoir :", ", ".join(FAIL))
else:
    print("  ✓ tous les chiffres sont cohérents entre eux.")
