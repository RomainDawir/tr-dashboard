import io
import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path

import theme
from parser import load_csv
from portfolio import (
    compute_holdings,
    compute_traded_names,
    compute_monthly_history,
    compute_cashflow_summary,
    compute_cash_balance,
)
from metrics import (
    compute_daily_value,
    compute_networth_history,
    compute_benchmark_value_history,
    compute_performance,
    compute_metrics,
    compute_total_return,
    compute_return_summary,
    compute_portfolio_correlation,
    compute_asset_risk_return,
    compute_dca_vs_lump_sum,
    compute_allocation_history,
    compute_contribution,
    compute_return_windows,
)
from market import (
    resolve_tickers,
    fetch_prices,
    convert_to_eur,
    fetch_history,
    convert_history_to_eur,
    get_currencies,
    flag_price_mismatches,
)
from geography import compute_geo_allocation, compute_region_allocation

st.set_page_config(page_title="tr-portfolio", layout="wide", page_icon="📈")
theme.register()

BENCHMARK_TICKER = "IWDA.AS"   # iShares Core MSCI World (Acc), en EUR
BENCHMARK_NAME = "MSCI World"
APP_DIR = Path(__file__).parent

# Hauteurs de graphique communes : des blocs de tailles alignées d'un onglet à
# l'autre donnent un rendu nettement plus net qu'une hauteur choisie au cas par cas.
CHART_H = 340        # graphique standard (séries temporelles, barres)
CHART_H_SQUARE = 420  # graphiques « carrés » (camemberts, nuage, heatmap)


def find_local_csv():
    """Trouve un export Trade Republic dans le dossier de l'app.

    Trade Republic nomme chaque export différemment selon la langue et la date :
    « transactions_export.csv » (EN), « Exportation de transactions.csv » (FR),
    parfois daté. Plutôt que d'exiger un nom précis, on repère le bon fichier
    par son nom (il contient « transaction » dans les deux langues) et, à défaut,
    on prend simplement le .csv le plus récent. Il suffit d'y déposer l'export.
    """
    csvs = sorted(APP_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not csvs:
        return None
    # Priorité aux fichiers dont le nom ressemble à un export TR (EN ou FR),
    # le plus récent d'abord ; sinon le .csv le plus récent du dossier.
    named = [p for p in csvs if "transaction" in p.name.lower()]
    return named[0] if named else csvs[0]


PERIODS = ["1M", "3M", "6M", "YTD", "1Y", "All"]


def _period_start(last_date, label):
    """Date de début d'une fenêtre de période (glissante depuis la dernière date).

    Sert aux boutons de zoom : on filtre les données côté Python pour que l'axe
    Y se recadre sur la fenêtre visible (le rangeselector natif de Plotly ne
    rescale que X et laisserait la courbe écrasée en haut). Retourne None pour
    « All » (pas de filtre).
    """
    offsets = {
        "1M": pd.DateOffset(months=1),
        "3M": pd.DateOffset(months=3),
        "6M": pd.DateOffset(months=6),
        "1Y": pd.DateOffset(years=1),
    }
    if label in offsets:
        return last_date - offsets[label]
    if label == "YTD":
        return pd.Timestamp(last_date.year, 1, 1)
    return None  # "All"


# ─── Chargement + calculs (cachés, rafraîchis toutes les heures) ─
# Le cache est indexé sur le CONTENU du CSV (csv_bytes) : déposer un autre
# fichier recalcule tout, sans écraser les résultats du précédent.
@st.cache_data(ttl=3600, show_spinner="Loading portfolio…")
def load_all(csv_bytes):
    df = load_csv(io.BytesIO(csv_bytes))
    holdings = compute_holdings(df)
    if holdings.empty:
        raise ValueError("No open positions found in this CSV.")

    history = compute_monthly_history(df)

    # Univers complet = toutes les positions jamais négociées (ouvertes ET
    # revendues). On résout tickers + devises sur cet univers, car la courbe de
    # valeur historique doit inclure les positions déjà soldées : sinon leur
    # vente fait rentrer du cash sans que la valeur baisse → faux saut. On
    # fusionne ensuite ces colonnes de marché dans `holdings` (positions
    # ouvertes uniquement, une ligne par nom → jointure 1:1 sûre).
    universe = compute_traded_names(df)
    universe = resolve_tickers(universe)
    universe = fetch_prices(universe)

    holdings = holdings.merge(
        universe[["name", "ticker", "current_price", "currency"]],
        on="name", how="left",
    )
    holdings = convert_to_eur(holdings)

    # Prix historiques (univers complet + benchmark) + conversion EUR
    start = df["datetime"].min().strftime("%Y-%m-%d")
    tickers = sorted(set(universe["ticker"].dropna())) + [BENCHMARK_TICKER]
    prices = fetch_history(tickers, start)

    ticker_currencies = get_currencies(universe)
    ticker_currencies[BENCHMARK_TICKER] = "EUR"
    prices_eur = convert_history_to_eur(prices, ticker_currencies, start)

    # Filet de sécurité : si le prix Yahoo d'une position ne colle pas aux prix
    # réellement payés (résolution ISIN/nom tombée sur un autre titre), on écarte
    # ce ticker plutôt que d'afficher une valeur et des métriques fausses.
    price_flags = flag_price_mismatches(df, universe, prices_eur)
    suspicious = sorted(tk for tk, (_, _, ok) in price_flags.items() if not ok)
    if suspicious:
        prices_eur = prices_eur.drop(columns=[t for t in suspicious if t in prices_eur.columns])
        holdings.loc[holdings["ticker"].isin(suspicious),
                     ["current_price", "price_eur", "value_eur"]] = np.nan

    holdings["pnl_eur"] = holdings["value_eur"] - holdings["total_cost"]
    holdings["pnl_pct"] = holdings["pnl_eur"] / holdings["total_cost"] * 100
    holdings["pnl_pct"] = holdings["pnl_pct"].replace([np.inf, -np.inf], np.nan)
    total_val = holdings["value_eur"].sum()
    holdings["weight"] = holdings["value_eur"] / total_val * 100 if total_val else np.nan

    # `universe` (et non `holdings`) pour que les ventes soient retranchées.
    port_value, returns, asset_values = compute_daily_value(df, universe, prices_eur)
    networth = compute_networth_history(df, port_value)

    cashflow = compute_cashflow_summary(df)
    total_value_now = holdings.loc[holdings["value_eur"].notna(), "value_eur"].sum()
    total_return = compute_total_return(cashflow, total_value_now)

    cash = compute_cash_balance(df)
    net_worth = total_value_now + cash

    end_date = port_value.index[-1] if len(port_value) else None
    ret_summary = compute_return_summary(df, total_value_now, returns, end_date)

    has_bench = BENCHMARK_TICKER in prices_eur.columns
    benchmark_returns = prices_eur[BENCHMARK_TICKER].pct_change().dropna() if has_bench else None
    benchmark_prices = prices_eur[BENCHMARK_TICKER] if has_bench else None

    enough = len(returns) > 30
    perf = compute_performance(port_value, returns, benchmark_prices) if enough else None
    metrics = compute_metrics(returns, benchmark_returns) if enough else {}
    corr_data = compute_portfolio_correlation(returns, holdings, prices_eur)
    asset_risk = compute_asset_risk_return(holdings, prices_eur)
    dca = compute_dca_vs_lump_sum(df, holdings, benchmark_prices)
    bench_value = compute_benchmark_value_history(
        df, benchmark_prices, index=port_value.index if len(port_value) else None)

    geo, geo_infos = compute_geo_allocation(holdings)
    # `holdings` et non `geo` : les régions doivent s'agréger sur la répartition
    # COMPLÈTE (le regroupement des petits pays de `geo` masquerait Inde,
    # Taïwan… et sous-estimerait les émergents).
    regions = compute_region_allocation(holdings)

    ticker_to_name = dict(zip(universe["ticker"], universe["name"]))
    alloc_history = compute_allocation_history(asset_values, ticker_to_name)
    contribution = compute_contribution(asset_values, prices_eur, ticker_to_name)
    return_windows = compute_return_windows(returns) if enough else {}

    return {
        "df": df, "holdings": holdings, "history": history, "perf": perf,
        "metrics": metrics, "corr_data": corr_data, "dca": dca,
        "alloc_history": alloc_history, "contribution": contribution,
        "return_windows": return_windows,
        "cashflow": cashflow, "total_return": total_return, "networth": networth,
        "ret_summary": ret_summary, "bench_value": bench_value,
        "asset_risk": asset_risk, "cash": cash, "net_worth": net_worth,
        "suspicious": set(suspicious),
        "geo": geo, "geo_infos": geo_infos, "regions": regions,
    }


# ─── Source des données : upload prioritaire, sinon fichier local ─
with st.sidebar:
    st.title("📈 tr-portfolio")
    st.caption("Analyse your Trade Republic portfolio")
    uploaded = st.file_uploader("Your Trade Republic export (.csv)", type="csv")

local_csv = find_local_csv()
if uploaded is not None:
    csv_bytes = uploaded.getvalue()
    source_name = uploaded.name
elif local_csv is not None:
    csv_bytes = local_csv.read_bytes()
    source_name = local_csv.name
else:
    with st.sidebar:
        st.info("Drop your Trade Republic CSV export to get started.")
    st.caption("Profile → Activity → Export → CSV, then drop the file in the sidebar.")
    st.stop()

try:
    data = load_all(csv_bytes)
except ValueError as e:
    st.error(str(e))
    st.info("Make sure the file is the **Transactions** export from Trade Republic (Profile → Activity → Export → CSV).")
    st.stop()
except Exception as e:  # réseau, Yahoo indisponible, etc.
    st.error(f"Couldn't compute the portfolio: {e}")
    st.info("An internet connection is required to fetch prices (Yahoo Finance). Please try again later.")
    st.stop()

df = data["df"]
holdings = data["holdings"]
history = data["history"]
perf = data["perf"]
metrics = data["metrics"]
corr_data = data["corr_data"]
dca = data["dca"]
alloc_history = data["alloc_history"]
contribution = data["contribution"]
return_windows = data["return_windows"]
cashflow = data["cashflow"]
total_return = data["total_return"]
networth = data["networth"]
ret_summary = data["ret_summary"]
bench_value = data["bench_value"]
asset_risk = data["asset_risk"]
cash = data["cash"]
net_worth = data["net_worth"]
suspicious = data["suspicious"]
geo = data["geo"]
geo_infos = data["geo_infos"]
regions = data["regions"]

priced = holdings["value_eur"].notna()
total_value = holdings.loc[priced, "value_eur"].sum()
total_cost = holdings.loc[priced, "total_cost"].sum()
total_pnl = total_value - total_cost
total_dividends = history["dividends"].sum()
total_interests = history["interests"].sum()
total_saveback = history["saveback"].sum()
total_fees = history["fees"].sum()
total_taxes = history["taxes"].sum()

unresolved = holdings[holdings["ticker"].isna()]
unpriced = holdings[holdings["ticker"].notna() & holdings["value_eur"].isna()]


# ─── Sidebar (métriques + méta) ──────────────────────────────────
with st.sidebar:
    # Un seul chiffre sur toute la largeur (deux colonnes tronquaient les
    # montants), la décomposition en texte compact juste dessous. Le détail
    # complet est dans l'onglet Overview : inutile de le dupliquer ici.
    st.metric("Net worth", f"{net_worth:,.2f} €")
    st.caption(f"Investments **{total_value:,.2f} €** · Cash **{cash:,.2f} €**")
    st.divider()
    rng = f"{df['datetime'].min().date()} → {df['datetime'].max().date()}"
    st.caption(f"Source: {source_name}")
    st.caption(f"**{len(holdings)}** positions · **{len(df)}** transactions")
    st.caption(f"Period: {rng}")
    st.caption(f"Benchmark: {BENCHMARK_NAME} ({BENCHMARK_TICKER})")
    if st.button("↻ Refresh prices", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    if len(unresolved) or len(unpriced):
        with st.expander(f"⚠️ {len(unresolved) + len(unpriced)} asset(s) without a price"):
            for _, r in unresolved.iterrows():
                st.caption(f"✗ {r['name']} ({r['isin']}) — ISIN not resolved")
            for _, r in unpriced.iterrows():
                if r["ticker"] in suspicious:
                    st.caption(f"✗ {r['name']} ({r['ticker']}) — price doesn't match your trades (likely wrong ticker), excluded")
                else:
                    st.caption(f"✗ {r['name']} ({r['ticker']}) — price unavailable")
            st.caption("Add the ISIN in `ticker_map.py` to fix it.")


# ─── Onglets ─────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(["Overview", "Positions", "Cash flow", "Analysis"])

# ─── TAB 1 : Vue d'ensemble ─────────────────────────────────────
with tab1:
    if total_return:
        c1, c2, c3 = st.columns(3)
        c1.metric("Net worth", f"{net_worth:,.2f} €")
        c2.metric("Investments", f"{total_value:,.2f} €")
        c3.metric("Cash", f"{cash:,.2f} €")

        c4, c5, c6 = st.columns(3)
        c4.metric("Net invested", f"{total_return['net_invested']:,.2f} €")
        simple_ret = ret_summary.get("simple_return")
        twr = ret_summary.get("twr_total")
        c5.metric("Return (TR method)",
                  f"{simple_ret:+.2%}" if simple_ret is not None else "—",
                  delta=f"{total_return['capital_gain']:+,.2f} €", delta_color="off")
        c6.metric("TWR (market)", f"{twr:+.2%}" if twr is not None else "—")

    if networth is not None and not networth.empty:
        st.subheader("Portfolio value vs invested capital")

        # Boutons de période : filtre la fenêtre visible côté Python pour que
        # l'axe Y se recadre (cf. _period_start). Défaut = « All ».
        period = st.radio("Period", PERIODS, index=len(PERIODS) - 1,
                          horizontal=True, label_visibility="collapsed")
        start = _period_start(networth.index[-1], period)
        view = networth if start is None else networth[networth.index >= start]

        value, invested, x = view["value"], view["invested"], view.index

        # Remplissage vert quand la valeur dépasse le capital investi (gain),
        # rouge quand elle passe en dessous (perte). Deux bandes « tonexty »
        # masquées au niveau de la ligne investie : là où le signe ne s'applique
        # pas, la bande se colle à « invested » et disparaît.
        gain_upper = value.where(value >= invested, invested)
        loss_lower = value.where(value < invested, invested)

        fig_nw = go.Figure()
        # Bande verte (gain) : base invisible sur « invested » + zone jusqu'à la valeur
        fig_nw.add_trace(go.Scatter(x=x, y=invested, line=dict(width=0),
                                    hoverinfo="skip", showlegend=False))
        fig_nw.add_trace(go.Scatter(x=x, y=gain_upper, fill="tonexty",
                                    fillcolor="rgba(34,197,94,0.18)", line=dict(width=0),
                                    hoverinfo="skip", showlegend=False))
        # Bande rouge (perte) : même principe, sous la ligne investie
        fig_nw.add_trace(go.Scatter(x=x, y=invested, line=dict(width=0),
                                    hoverinfo="skip", showlegend=False))
        fig_nw.add_trace(go.Scatter(x=x, y=loss_lower, fill="tonexty",
                                    fillcolor="rgba(239,68,68,0.18)", line=dict(width=0),
                                    hoverinfo="skip", showlegend=False))
        # Lignes réelles par-dessus les bandes
        fig_nw.add_trace(go.Scatter(x=x, y=invested, name="Net invested",
                                    line=dict(width=1.5, color=theme.NEUTRAL),
                                    hovertemplate="%{y:,.2f} €<extra>Net invested</extra>"))
        fig_nw.add_trace(go.Scatter(x=x, y=value, name="Value",
                                    line=dict(width=2.5, color=theme.ACCENT),
                                    hovertemplate="%{y:,.2f} €<extra>Value</extra>"))
        fig_nw.update_layout(xaxis_title="", yaxis_title="€", height=CHART_H,
                             hovermode="x unified")
        st.plotly_chart(fig_nw, use_container_width=True)

    left, right = st.columns(2)

    with left:
        st.subheader("Allocation")
        alloc = holdings.loc[priced, ["name", "value_eur", "weight"]].copy()
        small = alloc[alloc["weight"] < 2]
        if len(small) > 1:
            others = pd.DataFrame([{
                "name": f"Others ({len(small)})",
                "value_eur": small["value_eur"].sum(),
                "weight": small["weight"].sum(),
            }])
            alloc = pd.concat([alloc[alloc["weight"] >= 2], others], ignore_index=True)

        fig_alloc = px.pie(alloc, values="value_eur", names="name", hole=0.55,
                           color_discrete_sequence=theme.COLORWAY)
        fig_alloc.update_traces(textinfo="label+percent", textposition="outside")
        fig_alloc.update_layout(showlegend=False, height=CHART_H_SQUARE)
        st.plotly_chart(fig_alloc, use_container_width=True)

    with right:
        st.subheader("P&L by asset")
        hs = holdings.loc[priced].sort_values("pnl_eur")
        fig_pnl = px.bar(hs, x="pnl_eur", y="name", orientation="h",
                         color="pnl_eur", color_continuous_scale=theme.PNL_SCALE,
                         color_continuous_midpoint=0)
        fig_pnl.update_layout(yaxis_title="", xaxis_title="P&L (€)",
                              coloraxis_showscale=False, height=CHART_H_SQUARE)
        st.plotly_chart(fig_pnl, use_container_width=True)

# ─── TAB 2 : Positions ──────────────────────────────────────────
with tab2:
    valid = holdings.loc[priced].dropna(subset=["pnl_pct"])
    if len(valid):
        best = valid.loc[valid["pnl_pct"].idxmax()]
        worst = valid.loc[valid["pnl_pct"].idxmin()]
        largest = valid.loc[valid["weight"].idxmax()]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Positions", len(holdings))
        c2.metric("Best", best["name"][:20], delta=f"{best['pnl_pct']:+.2f}%")
        c3.metric("Worst", worst["name"][:20], delta=f"{worst['pnl_pct']:+.2f}%")
        c4.metric("Largest position", largest["name"][:20],
                  delta=f"{largest['weight']:.2f}%", delta_color="off")
        st.divider()

    display = holdings[
        ["name", "ticker", "shares", "avg_cost",
         "value_eur", "pnl_eur", "pnl_pct", "weight"]
    ].copy().sort_values("value_eur", ascending=False)

    wmax = display["weight"].max()
    st.dataframe(
        display, use_container_width=True, hide_index=True,
        column_config={
            "name": "Asset",
            "ticker": "Ticker",
            "shares": st.column_config.NumberColumn("Shares", format="%.4f"),
            "avg_cost": st.column_config.NumberColumn("Avg cost", format="%.2f €"),
            "value_eur": st.column_config.NumberColumn("Value", format="%.2f €"),
            "pnl_eur": st.column_config.NumberColumn("P&L", format="%+.2f €"),
            "pnl_pct": st.column_config.NumberColumn("P&L %", format="%+.2f%%"),
            "weight": st.column_config.ProgressColumn(
                "Weight", format="%.2f%%", min_value=0,
                max_value=float(wmax) if pd.notna(wmax) else 100.0),
        },
    )

# ─── TAB 3 : Flux ───────────────────────────────────────────────
with tab3:
    # ─── Patrimoine total dans le temps (placements + cash) ───
    if networth is not None and not networth.empty and "networth" in networth.columns:
        st.subheader("Net worth over time")
        st.caption("Investments + cash, stacked.")
        fig_nwt = go.Figure()
        fig_nwt.add_trace(go.Scatter(
            x=networth.index, y=networth["value"], name="Investments",
            mode="lines", line=dict(width=0), stackgroup="nw",
            fillcolor="rgba(59,130,246,0.5)",
            hovertemplate="%{y:,.2f} €<extra>Investments</extra>"))
        fig_nwt.add_trace(go.Scatter(
            x=networth.index, y=networth["cash"], name="Cash",
            mode="lines", line=dict(width=0), stackgroup="nw",
            fillcolor="rgba(45,212,191,0.5)",
            hovertemplate="%{y:,.2f} €<extra>Cash</extra>"))
        fig_nwt.update_layout(xaxis_title="", yaxis_title="€", height=CHART_H,
                              hovermode="x unified")
        st.plotly_chart(fig_nwt, use_container_width=True)
        st.divider()

    # Ordre = trajet de l'argent : entrées/sorties du compte → investi →
    # gagné (div/intérêts) → cumuls → coûts (frais/taxes) tout en bas.
    total_card = history["card"].sum()
    total_transfers_out = history["transfers_out"].sum()
    total_expenses = total_card + total_transfers_out
    total_deposits = history["deposits"].sum()
    if total_expenses > 0 or total_deposits > 0:
        st.subheader("Deposits & expenses")
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Deposits", f"{total_deposits:,.2f} €")
        e2.metric("Total expenses", f"{total_expenses:,.2f} €")
        e3.metric("Card payments", f"{total_card:,.2f} €")
        e4.metric("Outbound transfers", f"{total_transfers_out:,.2f} €")
        # Dépôts vers le haut (positif), dépenses vers le bas (négatif),
        # empilées autour de zéro avec barmode="relative".
        fig_exp = go.Figure()
        fig_exp.add_trace(go.Bar(x=history["date"], y=history["deposits"],
                                 name="Deposits", marker_color=theme.PROFIT))
        fig_exp.add_trace(go.Bar(x=history["date"], y=-history["card"],
                                 name="Card payments", marker_color=theme.LOSS))
        fig_exp.add_trace(go.Bar(x=history["date"], y=-history["transfers_out"],
                                 name="Outbound transfers", marker_color="#fb923c"))
        fig_exp.add_hline(y=0, line_width=1, line_color=theme.NEUTRAL)
        fig_exp.update_layout(barmode="relative", xaxis_title="", yaxis_title="€", height=CHART_H)
        st.plotly_chart(fig_exp, use_container_width=True)
        st.divider()

    st.subheader("Monthly investment")
    fig_inv = px.bar(history, x="date", y="invested", color_discrete_sequence=[theme.ACCENT])
    fig_inv.update_layout(xaxis_title="", yaxis_title="€", height=CHART_H)
    st.plotly_chart(fig_inv, use_container_width=True)

    st.subheader("Dividends, interest & Saveback")
    if total_saveback > 0:
        st.caption(f"Saveback rewards: **{total_saveback:,.2f} €** — card cashback "
                   "credited to your cash, then auto-invested (already in net worth).")
    fig_income = go.Figure()
    fig_income.add_trace(go.Bar(x=history["date"], y=history["dividends"],
                                name="Dividends", marker_color=theme.PROFIT))
    fig_income.add_trace(go.Bar(x=history["date"], y=history["interests"],
                                name="Interest", marker_color=theme.BENCHMARK))
    fig_income.add_trace(go.Bar(x=history["date"], y=history["saveback"],
                                name="Saveback", marker_color="#2dd4bf"))
    fig_income.update_layout(barmode="stack", xaxis_title="", yaxis_title="€", height=CHART_H)
    st.plotly_chart(fig_income, use_container_width=True)

    st.divider()
    st.subheader("Cumulative totals")
    # Un onglet par courbe cumulée : investi, dividendes, intérêts, saveback, et
    # le « revenu total » = revenu cumulé (dividendes + intérêts + saveback).
    # Plus clair qu'un slider : tous les choix sont visibles d'emblée.
    cum_invested = history["cum_invested"]
    cum_div = history["dividends"].cumsum()
    cum_int = history["interests"].cumsum()
    cum_saveback = history["saveback"].cumsum()
    cum_cash = cum_div + cum_int + cum_saveback
    income_views = [
        ("Invested", cum_invested, theme.ACCENT, "rgba(59,130,246,0.15)"),
        ("Dividends", cum_div, theme.PROFIT, "rgba(34,197,94,0.15)"),
        ("Interest", cum_int, theme.BENCHMARK, "rgba(251,191,36,0.15)"),
        ("Saveback", cum_saveback, "#2dd4bf", "rgba(45,212,191,0.15)"),
        ("Total income", cum_cash, "#a78bfa", "rgba(167,139,250,0.15)"),
    ]
    inc_tabs = st.tabs([v[0] for v in income_views])
    for inc_tab, (label, series, line_color, fill_color) in zip(inc_tabs, income_views):
        with inc_tab:
            total = float(series.iloc[-1]) if len(series) else 0.0
            st.metric(f"{label} — cumulative total", f"{total:,.2f} €")
            fig_ci = go.Figure()
            fig_ci.add_trace(go.Scatter(
                x=history["date"], y=series, mode="lines", name=label,
                line=dict(width=2.5, color=line_color),
                fill="tozeroy", fillcolor=fill_color))
            fig_ci.update_layout(xaxis_title="", yaxis_title="€", height=CHART_H)
            st.plotly_chart(fig_ci, use_container_width=True, key=f"cum_income_{label}")

    st.divider()
    st.subheader("Fees & taxes")
    c1, c2 = st.columns(2)
    c1.metric("Total fees", f"{total_fees:,.2f} €")
    c2.metric("Total taxes", f"{total_taxes:,.2f} €")

# ─── TAB 4 : Analyse ────────────────────────────────────────────
with tab4:
    if perf is None or not metrics:
        st.warning("Not enough price history for the analysis (need > 30 days of data).")
    else:
        sub_perf, sub_bench, sub_div = st.tabs(
            ["Performance & Risk", f"{BENCHMARK_NAME} comparison", "Diversification"]
        )

        # ── Sous-onglet 1 : Performance & Risque ──
        with sub_perf:
            rs = ret_summary

            def _pct(v):
                return f"{v:+.2%}" if v is not None else "—"

            # Le total « méthode TR » est un rendement simple (gain ÷ net
            # investi) ; le vrai rendement pondéré par les flux est le XIRR.
            st.markdown("**Return on the money you invested**")
            m1, m2 = st.columns(2)
            m1.metric("Total — Trade Republic method", _pct(rs.get("simple_return")))
            m2.metric("Annualised — MWR (XIRR)", _pct(rs.get("mwr")))

            st.markdown("**TWR — Time-Weighted Return** (market performance, "
                        "independent of when you invested)")
            t1, t2 = st.columns(2)
            t1.metric("Total", _pct(rs.get("twr_total")))
            t2.metric("Annualised", _pct(rs.get("twr_annual")))

            st.divider()
            # Grille de 3 : les 6 métriques remplissent exactement 2 rangées.
            # Sur 4 colonnes, les 2 dernières restaient orphelines et la grille
            # paraissait cassée.
            items = [(k, v) for k, v in metrics.items() if k != "Annualised return"]
            for i in range(0, len(items), 3):
                cols = st.columns(3)
                for col, (key, val) in zip(cols, items[i:i + 3]):
                    col.metric(key, val)

            if asset_risk is not None and not asset_risk.empty:
                st.divider()
                st.subheader("Risk / return by asset")
                fig_rr = px.scatter(
                    asset_risk, x="volatility", y="annual_return",
                    size="weight", color="pnl_eur",
                    color_continuous_scale=theme.PNL_SCALE,
                    color_continuous_midpoint=0,
                    hover_name="name", size_max=42,
                    custom_data=["weight", "pnl_eur"],
                    labels={"volatility": "Annualised volatility (%)",
                            "annual_return": "Annualised return (%)",
                            "pnl_eur": "P&L (€)"})
                fig_rr.update_traces(marker=dict(opacity=0.8,
                                                 line=dict(width=1, color="#0f0f0f")))
                fig_rr.update_traces(hovertemplate=(
                    "<b>%{hovertext}</b><br>"
                    "Volatility: %{x:.2f} %<br>"
                    "Return: %{y:.2f} %<br>"
                    "Weight: %{customdata[0]:.2f} %<br>"
                    "P&L: %{customdata[1]:+,.2f} €<extra></extra>"))
                fig_rr.add_hline(y=0, line_dash="dot", line_color=theme.NEUTRAL)
                fig_rr.update_layout(height=CHART_H_SQUARE)
                st.plotly_chart(fig_rr, use_container_width=True)
                # Transparence : dire quels actifs manquent, plutôt que de les taire.
                not_shown = holdings.loc[priced & ~holdings["ticker"].isin(asset_risk["ticker"]),
                                         "name"].tolist()
                if not_shown:
                    st.caption("Not shown (less than ~6 months of price history, too short "
                               "to annualise): " + ", ".join(not_shown))

            if contribution is not None and len(contribution) > 0:
                st.divider()
                st.subheader("Contribution to total gain")
                fig_c = px.bar(x=contribution.values, y=contribution.index,
                               orientation="h", color=contribution.values,
                               color_continuous_scale=theme.PNL_SCALE,
                               color_continuous_midpoint=0)
                fig_c.update_layout(xaxis_title="Gain (€)", yaxis_title="",
                                    coloraxis_showscale=False, height=CHART_H_SQUARE)
                st.plotly_chart(fig_c, use_container_width=True)

            st.divider()
            st.subheader("Drawdown")
            fig_dd = px.area(perf, x=perf.index, y="drawdown")
            fig_dd.update_traces(line_color=theme.LOSS, fillcolor="rgba(239,68,68,0.15)")
            fig_dd.update_layout(xaxis_title="", yaxis_title="Drawdown (%)", height=CHART_H)
            st.plotly_chart(fig_dd, use_container_width=True)

        # ── Sous-onglet 2 : Comparaison benchmark ──
        with sub_bench:
            # Chiffres d'abord, graphique ensuite — même ordre que les autres onglets.
            if dca:
                c1, c2, c3 = st.columns(3)
                c1.metric("Portfolio", f"{dca['real_value']:,.2f} €",
                          delta=f"{dca['real_return']:+.2%}")
                if "dca_bench_value" in dca:
                    c2.metric(f"Same flows ({BENCHMARK_NAME})",
                              f"{dca['dca_bench_value']:,.2f} €",
                              delta=f"{dca['dca_bench_return']:+.2%}")
                if "lump_sum_value" in dca:
                    c3.metric(f"Single upfront investment ({BENCHMARK_NAME})",
                              f"{dca['lump_sum_value']:,.2f} €",
                              delta=f"{dca['lump_sum_return']:+.2%}")
            else:
                st.info("Comparison unavailable (no benchmark data).")

            if perf is not None:
                st.subheader(f"Performance vs {BENCHMARK_NAME} (base 100)")
                fig_perf = go.Figure()
                fig_perf.add_trace(go.Scatter(x=perf.index, y=perf["portfolio"],
                                              name="Portfolio",
                                              line=dict(width=2.5, color=theme.ACCENT)))
                if "benchmark" in perf.columns:
                    fig_perf.add_trace(go.Scatter(x=perf.index, y=perf["benchmark"],
                                                  name=BENCHMARK_NAME,
                                                  line=dict(width=1.5,
                                                            color=theme.BENCHMARK)))
                fig_perf.update_layout(xaxis_title="", yaxis_title="Base 100", height=CHART_H)
                st.plotly_chart(fig_perf, use_container_width=True)

        # ── Sous-onglet 3 : Diversification ──
        with sub_div:
            if geo is not None and not geo.empty:
                st.subheader("Geographic exposure")
                st.caption("ETFs are broken down into their underlying countries "
                           "(an MSCI World is ~71% US), so this shows your **real** "
                           "country exposure — not just where each fund is listed. "
                           "Index weights are approximate.")
                geo_view = st.radio("Breakdown", ["Countries", "Regions"],
                                    horizontal=True, label_visibility="collapsed")
                gdf = geo if geo_view == "Countries" else regions
                label_col = "country" if geo_view == "Countries" else "region"

                g1, g2 = st.columns([3, 2])
                with g1:
                    fig_geo = px.pie(gdf, values="value_eur", names=label_col, hole=0.55,
                                     color_discrete_sequence=theme.COLORWAY)
                    fig_geo.update_traces(
                        textinfo="label+percent", textposition="outside",
                        hovertemplate="<b>%{label}</b><br>%{value:,.2f} €"
                                      "<br>%{percent}<extra></extra>")
                    fig_geo.update_layout(showlegend=False, height=CHART_H_SQUARE)
                    st.plotly_chart(fig_geo, use_container_width=True)
                with g2:
                    top = gdf.iloc[0]
                    st.metric(f"Largest exposure — {top[label_col]}",
                              f"{top['weight']:.2f} %", f"{top['value_eur']:,.2f} €",
                              delta_color="off")
                    st.dataframe(
                        gdf[[label_col, "value_eur", "weight"]],
                        use_container_width=True, hide_index=True,
                        column_config={
                            label_col: "Area",
                            "value_eur": st.column_config.NumberColumn("Value", format="%.2f €"),
                            "weight": st.column_config.NumberColumn("Weight", format="%.2f%%"),
                        })
                if geo_infos.get("unallocated_value", 0) > 0:
                    names = ", ".join(geo_infos.get("unallocated_names", [])[:5])
                    st.caption(f"⚠️ {geo_infos['unallocated_value']:,.2f} € couldn't be "
                               f"mapped to a country ({names}) — shown as “Non ventilé”. "
                               "Add its ISIN in `geography.py` to fix it.")
                st.divider()

            if corr_data:
                avg = corr_data["avg_correlation"]
                level = ("Excellent" if avg < 0.3 else "Good" if avg < 0.5
                         else "Average" if avg < 0.7 else "Poor")
                st.metric("Weighted average correlation", f"{avg:.2f}",
                          delta=level, delta_color="off")

                matrix = corr_data["matrix"].copy()
                mask = np.triu(np.ones_like(matrix, dtype=bool), k=1)
                matrix_display = matrix.where(mask)
                fig_corr = px.imshow(matrix_display, text_auto=".2f",
                                     color_continuous_scale=theme.CORR_SCALE,
                                     zmin=-1, zmax=1, aspect="auto")
                fig_corr.update_layout(height=CHART_H_SQUARE)
                st.plotly_chart(fig_corr, use_container_width=True)
                st.divider()

            if alloc_history is not None and not alloc_history.empty:
                st.subheader("Allocation over time")
                fig_at = px.area(alloc_history, x=alloc_history.index,
                                 y=alloc_history.columns,
                                 color_discrete_sequence=theme.COLORWAY)
                fig_at.update_layout(xaxis_title="", yaxis_title="Weight (%)", height=CHART_H,
                                     legend=dict(orientation="h", y=-0.2))
                st.plotly_chart(fig_at, use_container_width=True)
