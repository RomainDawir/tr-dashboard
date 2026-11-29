import numpy as np
import pandas as pd


# Un mouvement de ±50% sur la valeur TOTALE du portefeuille en une seule journée
# n'existe pas dans la vraie vie : c'est un prix Yahoo aberrant (tick pourri,
# ligne mal résolue). On écarte ces rendements pour qu'un seul point de données
# ne fasse pas exploser le TWR (qui est un produit) ni le Sharpe/vol qui en dérivent.
MAX_DAILY_RETURN = 0.5


def weekly_returns(daily_returns):
    """Compose des rendements journaliers en rendements hebdomadaires.

    Pour les mesures de co-mouvement (bêta, corrélations) entre titres cotés
    sur des places aux heures de clôture différentes (Europe 17h30, US 22h).
    """
    weekly = (1 + daily_returns).resample("W").prod() - 1
    return weekly.iloc[1:-1] if len(weekly) > 2 else weekly.iloc[0:0]


def compute_daily_value(df, positions, prices_eur):
    """Reconstruit la valeur quotidienne et les rendements TWR du portefeuille.

    `positions` doit couvrir TOUTES les positions jamais négociées (ouvertes ET
    revendues), pas seulement les positions ouvertes : on n'y lit que la
    correspondance nom → ticker. Si une position soldée en est absente, sa vente
    n'est jamais retranchée de la courbe et crée un faux saut le jour de la vente
    (le cash rentre sans que la valeur du portefeuille ne baisse).

    TWR : r_t = Σ(parts_hier × prix_aujourd'hui) / Σ(parts_hier × prix_hier) - 1
    Isole le rendement de marché sans contamination par les flux DCA.

    Consolidations d'ETF : certains fonds regroupent leurs parts (ex. 7 anciennes
    parts → 1 nouvelle). Trade Republic l'enregistre en MERGER : une ligne retire
    les anciennes parts, une ligne ajoute les nouvelles. Yahoo Finance ne publie
    que les prix de la NOUVELLE base ; il faut donc réexprimer les parts d'AVANT
    la consolidation dans cette base (× nouvelles/anciennes), sinon la valeur
    passée est surévaluée (~×7 ici) et le graphique montre une falaise artificielle
    le jour du regroupement.

    Retourne (portfolio_value, portfolio_returns, asset_values).
    """
    def norm_day(ts):
        d = pd.Timestamp(ts).normalize()
        return d.tz_localize(None) if d.tz is not None else d

    events = df[df["type"].isin(["BUY", "SELL", "MERGER"])].copy()
    events["ticker"] = events["name"].map(
        dict(zip(positions["name"], positions["ticker"]))
    )
    events = events.dropna(subset=["ticker"])

    tickers = sorted(set(events["ticker"]) & set(prices_eur.columns))
    if not tickers:
        return pd.Series(dtype=float), pd.Series(dtype=float), pd.DataFrame()

    trading_days = prices_eur.index

    # Détecter les consolidations : même position, même jour, une ligne qui
    # retire R parts (ancienne base) + une qui ajoute A parts (nouvelle base).
    consolidations = {}          # ticker -> [(jour, ratio = A / R)]
    consolidation_keys = set()   # (ticker, jour) traités par le rescale
    mergers = events[events["type"] == "MERGER"]
    for tk in mergers["ticker"].unique():
        m = mergers[mergers["ticker"] == tk]
        for day, grp in m.groupby(m["datetime"].map(norm_day)):
            added = grp.loc[grp["shares"] > 0, "shares"].sum()
            removed = -grp.loc[grp["shares"] < 0, "shares"].sum()
            if added > 0 and removed > 0:
                consolidations.setdefault(tk, []).append((day, added / removed))
                consolidation_keys.add((tk, day))

    def future_factor(tk, trade_day):
        """Produit des ratios de consolidation POSTÉRIEURS à la transaction.

        Exprime une transaction ancienne dans la base de parts actuelle.
        """
        factor = 1.0
        for cons_day, ratio in consolidations.get(tk, []):
            if cons_day > trade_day:
                factor *= ratio
        return factor

    # Construire le nombre de parts détenues chaque jour (base actuelle)
    share_changes = pd.DataFrame(0.0, index=trading_days, columns=tickers)

    for _, row in events.iterrows():
        tk = row["ticker"]
        if tk not in tickers:
            continue
        trade_date = norm_day(row["datetime"])

        future = trading_days[trading_days >= trade_date]
        if len(future) == 0:
            continue
        day = future[0]

        if row["type"] == "MERGER":
            # Consolidation : déjà prise en compte via le rescale des parts
            # passées. Les autres MERGER (fusion de fonds) restent additifs.
            if (tk, trade_date) not in consolidation_keys:
                share_changes.loc[day, tk] += row["shares"]
            continue

        delta = abs(row["shares"]) if row["type"] == "BUY" else -abs(row["shares"])
        share_changes.loc[day, tk] += delta * future_factor(tk, trade_date)

    # Cumul → position détenue chaque jour
    shares = share_changes.cumsum()

    # Valeur du portefeuille
    port_value = (shares * prices_eur[tickers]).sum(axis=1)

    first_positive = port_value[port_value > 0].index
    if len(first_positive) == 0:
        return pd.Series(dtype=float), pd.Series(dtype=float), pd.DataFrame()
    port_value = port_value.loc[first_positive[0]:]

    # TWR : rendement basé sur les positions de la veille
    shares_prev = shares.shift(1).reindex(port_value.index)
    prices_today = prices_eur[tickers].reindex(port_value.index)
    prices_yesterday = prices_eur[tickers].shift(1).reindex(port_value.index)

    value_today = (shares_prev * prices_today).sum(axis=1)
    value_yesterday = (shares_prev * prices_yesterday).sum(axis=1)

    returns = value_today / value_yesterday - 1
    returns = returns.replace([np.inf, -np.inf], np.nan)
    returns.iloc[0] = np.nan
    returns[value_yesterday.abs() < 1e-6] = np.nan  # pas encore de positions
    returns = returns.dropna()

    # Garde-fou anti-donnée-aberrante : un rendement quotidien > ±50% sur le
    # portefeuille entier trahit un prix faussé, pas un vrai mouvement de marché.
    returns = returns[returns.abs() <= MAX_DAILY_RETURN]

    # Valeurs quotidiennes par actif (pour l'allocation dans le temps)
    asset_values = (shares * prices_eur[tickers]).loc[port_value.index]

    return port_value, returns, asset_values


def compute_networth_history(df, port_value):
    """Placements, capital net investi, cash et patrimoine total — jour par jour.

    Retourne un DataFrame aligné sur l'index de port_value :
    - value    : valeur de marché des placements
    - invested : capital net cumulé (achats − ventes) à cette date
    - cash     : solde de cash cumulé (tous les mouvements : amount + fee + tax)
    - networth : value + cash = patrimoine total
    L'écart value − invested = ta plus-value (réalisée + latente).
    """
    if port_value.empty:
        return pd.DataFrame()

    idx = port_value.index

    def cumulate(days, values):
        """Cumul par jour, ramené sur l'index de port_value (report en avant)."""
        return (values.groupby(days).sum().sort_index()
                .cumsum().reindex(idx, method="ffill").fillna(0.0))

    day = pd.to_datetime(df["datetime"]).dt.tz_localize(None).dt.normalize()

    # Capital net investi = Σ (achats − ventes)
    flows = df[df["type"].isin(["BUY", "SELL"])]
    invested = cumulate(day.loc[flows.index], -flows["net_amount"])

    # Cash = cumul de TOUS les mouvements de trésorerie (achats, dépôts, dépenses…)
    cash = cumulate(day, df["amount"] + df["fee"] + df["tax"])

    return pd.DataFrame({"value": port_value, "invested": invested,
                         "cash": cash, "networth": port_value + cash})


def compute_benchmark_value_history(df, benchmark_prices, index=None):
    """Valeur quotidienne des mêmes flux investis dans le benchmark.

    Rejoue chaque achat/vente dans l'indice (achat de parts au cours du jour)
    pour obtenir la courbe « et si j'avais tout mis dans le MSCI World ».
    Comparable directement à la valeur réelle du portefeuille.
    """
    if benchmark_prices is None or benchmark_prices.empty:
        return None

    bench = benchmark_prices.dropna()
    if len(bench) < 2:
        return None

    trades = df[df["type"].isin(["BUY", "SELL"])].copy()
    if trades.empty:
        return None

    idx = bench.index
    share_changes = pd.Series(0.0, index=idx)

    for _, row in trades.iterrows():
        d = pd.Timestamp(row["datetime"])
        if d.tz is not None:
            d = d.tz_localize(None)
        d = d.normalize()
        future = idx[idx >= d]
        if len(future) == 0:
            continue
        day = future[0]
        price = bench.loc[day]
        if price <= 0:
            continue
        # BUY : amount négatif → parts achetées ; SELL : amount positif → parts vendues
        share_changes.loc[day] += -row["net_amount"] / price

    shares = share_changes.cumsum()
    value = shares * bench

    positive = value[value > 0].index
    if len(positive):
        value = value.loc[positive[0]:]

    if index is not None:
        value = value.reindex(index, method="ffill")

    return value


def compute_performance(port_value, returns, benchmark_prices):
    """Calcule la performance base 100 à partir des rendements TWR."""
    cum = (1 + returns).cumprod() * 100
    result = pd.DataFrame({"portfolio": cum})

    if benchmark_prices is not None and not benchmark_prices.empty:
        bench = benchmark_prices.reindex(result.index, method="ffill")
        first_valid = bench.first_valid_index()
        if first_valid is not None:
            result["benchmark"] = bench / bench.loc[first_valid] * 100

    # Point de départ commun à 100 (la veille du premier rendement) pour que
    # les deux courbes partent exactement du même niveau.
    if len(returns):
        baseline = {"portfolio": 100.0}
        if "benchmark" in result.columns:
            baseline["benchmark"] = 100.0
        start = returns.index[0] - pd.Timedelta(days=1)
        result.loc[start] = baseline
        result = result.sort_index()

    running_max = result["portfolio"].cummax()
    result["drawdown"] = (result["portfolio"] - running_max) / running_max * 100

    return result


def compute_total_return(cashflow, current_value):
    """Rendement money-weighted, réconcilié avec la méthode Trade Republic.

    TR affiche : (valeur actuelle − net investi) / net investi.
    Le net investi (achats − ventes) est le capital réellement immobilisé ;
    le gain en capital (valeur − net investi) contient déjà les plus-values
    réalisées ET latentes. On expose en plus le rendement dividendes/intérêts
    inclus, qui est le rendement total le plus complet.

    Retourne un dict de briques prêtes à afficher.
    """
    net = cashflow["net_invested"]
    if not net:
        return {}

    capital_gain = current_value - net              # réalisé + latent
    income = cashflow["dividends"] + cashflow["interests"]

    return {
        "net_invested": net,
        "current_value": current_value,
        "capital_gain": capital_gain,
        "realized_pnl": cashflow["realized_pnl"],
        "unrealized_pnl": capital_gain - cashflow["realized_pnl"],
        "income": income,
        "tr_return": capital_gain / net,            # = chiffre Trade Republic
        "total_return": (capital_gain + income) / net,  # dividendes inclus
    }


def compute_xirr(dates, amounts):
    """Taux de rendement interne annualisé (résolution par bissection).

    Convention : flux sortants (achats) négatifs, entrants (ventes + valeur
    finale) positifs. Retourne le taux annuel r tel que la VAN soit nulle, ou
    None si le calcul n'aboutit pas (flux insuffisants, pas de changement de
    signe, ou non-convergence).
    """
    # Écarter les flux non numériques : un seul NaN fausserait toute la VAN et
    # ferait renvoyer la borne du solveur (le fameux +1000%).
    pairs = [(d, float(a)) for d, a in zip(dates, amounts)
             if pd.notna(a) and pd.notna(d) and np.isfinite(float(a))]
    if len(pairs) < 2:
        return None

    ds = [d for d, _ in pairs]
    cf = np.array([a for _, a in pairs], dtype=float)
    if not (np.any(cf > 0) and np.any(cf < 0)):
        return None

    t0 = min(ds)
    years = np.array([(d - t0).days / 365.0 for d in ds])

    def npv(r):
        return np.sum(cf / (1.0 + r) ** years)

    lo, hi = -0.9999, 10.0
    f_lo, f_hi = npv(lo), npv(hi)
    if not (np.isfinite(f_lo) and np.isfinite(f_hi)) or f_lo * f_hi > 0:
        return None

    root = (lo + hi) / 2.0
    for _ in range(200):
        root = (lo + hi) / 2.0
        f_mid = npv(root)
        if abs(f_mid) < 1e-7:
            break
        if f_lo * f_mid < 0:
            hi = root
        else:
            lo, f_lo = root, f_mid

    # Garde-fou : vérifier qu'on a bien trouvé un zéro et pas fini sur une borne.
    scale = float(np.abs(cf).sum())
    if scale == 0 or abs(npv(root)) > 1e-4 * scale:
        return None
    return root


def compute_mwr_annualized(df, current_value, end_date=None):
    """MWR annualisé = XIRR des achats/ventes + valeur actuelle du portefeuille."""
    trades = df[df["type"].isin(["BUY", "SELL"])].copy()
    if trades.empty or not current_value:
        return None

    dates, amounts = [], []
    for _, row in trades.iterrows():
        d = pd.Timestamp(row["datetime"])
        if d.tz is not None:
            d = d.tz_localize(None)
        dates.append(d.normalize())
        amounts.append(float(row["net_amount"]))   # BUY < 0, SELL > 0 (frais inclus)

    end = end_date if end_date is not None else pd.Timestamp.now().normalize()
    dates.append(pd.Timestamp(end).normalize())
    amounts.append(float(current_value))

    return compute_xirr(dates, amounts)


def compute_return_summary(df, current_value, returns, end_date=None):
    """Réunit les trois mesures de rendement, prêtes à afficher.

    - simple_return : (valeur − net investi) / net investi. C'est le chiffre
      affiché par Trade Republic. Il ignore QUAND l'argent a été versé : ce
      n'est donc pas un rendement pondéré par les flux, malgré l'usage courant.
    - mwr : le vrai rendement pondéré par les flux (money-weighted), c.-à-d. le
      XIRR, annualisé par construction.
    - twr_total / twr_annual : performance de marché, indépendante des flux.
    """
    total_buys = -df.loc[df["type"] == "BUY", "net_amount"].sum()
    total_sells = df.loc[df["type"] == "SELL", "net_amount"].sum()
    net_invested = total_buys - total_sells

    simple_return = (current_value - net_invested) / net_invested if net_invested else None
    mwr = compute_mwr_annualized(df, current_value, end_date)

    twr_total = twr_annual = None
    if returns is not None and len(returns):
        growth = (1 + returns).prod()
        twr_total = growth - 1
        twr_annual = growth ** (252 / len(returns)) - 1

    return {
        "simple_return": simple_return,
        "mwr": mwr,
        "twr_total": twr_total,
        "twr_annual": twr_annual,
    }


def compute_metrics(returns, benchmark_returns=None, risk_free_rate=0.025):
    """Calcule les métriques clés à partir des rendements TWR."""
    if len(returns) < 30:
        return {}

    n_days = len(returns)
    vol = returns.std() * np.sqrt(252)
    annual_return = (1 + returns).prod() ** (252 / n_days) - 1
    sharpe = (annual_return - risk_free_rate) / vol if vol > 0 else None

    downside = returns[returns < 0]
    # std exige ≥ 2 points (sinon NaN) ; downside_vol nul → Sortino indéfini
    downside_vol = downside.std() * np.sqrt(252) if len(downside) > 1 else None
    sortino = ((annual_return - risk_free_rate) / downside_vol
               if downside_vol and np.isfinite(downside_vol) and downside_vol > 0
               else None)

    cum = (1 + returns).cumprod()
    max_dd = ((cum - cum.cummax()) / cum.cummax()).min()

    result = {
        "Annualised return": f"{annual_return:.2%}",
        "Volatility": f"{vol:.2%}",
        "Sharpe": f"{sharpe:.2f}" if sharpe is not None else "N/A",
        "Sortino": f"{sortino:.2f}" if sortino is not None else "N/A",
        "Max drawdown": f"{max_dd:.2%}",
    }

    # Beta et Alpha (nécessitent le benchmark)
    if benchmark_returns is not None:
        common = returns.index.intersection(benchmark_returns.index)
        if len(common) >= 30:
            port = returns.loc[common]
            bench = benchmark_returns.loc[common]

            # Bêta sur rendements HEBDOMADAIRES : les actions US clôturent à
            # 22h, les ETF européens à 17h30. En journalier, une partie des
            # nouvelles n'apparaît que le lendemain d'un côté, ce qui sous-estime
            # le lien (bêta biaisé vers le bas). Sur une semaine, ce décalage
            # devient négligeable.
            port_w = weekly_returns(port)
            bench_w = weekly_returns(bench)
            common_w = port_w.index.intersection(bench_w.index)
            beta = None
            if len(common_w) >= 20:
                # Même ddof pour covariance et variance (matrice de covariance)
                cov_matrix = np.cov(port_w.loc[common_w], bench_w.loc[common_w])
                var_bench = cov_matrix[1, 1]
                beta = cov_matrix[0, 1] / var_bench if var_bench > 0 else None

            if beta is not None:
                bench_annual = (1 + bench).prod() ** (252 / len(bench)) - 1
                alpha = annual_return - (risk_free_rate + beta * (bench_annual - risk_free_rate))
                result["Beta"] = f"{beta:.2f}"
                result["Alpha"] = f"{alpha:+.2%}"

    return result

def compute_portfolio_correlation(returns, holdings, prices_eur):
    """Calcule la corrélation moyenne pondérée du portefeuille."""
    tickers = holdings["ticker"].dropna().tolist()
    available = [tk for tk in tickers if tk in prices_eur.columns]

    if len(available) < 2:
        return None

    # Hebdomadaire, pour la même raison que le bêta : en journalier, une action
    # US et un ETF européen ne « voient » pas les mêmes nouvelles le même jour
    # (clôtures à 22h vs 17h30), ce qui sous-estime leur corrélation.
    asset_returns = weekly_returns(prices_eur[available].pct_change().dropna())
    if len(asset_returns) < 26:
        return None

    corr_matrix = asset_returns.corr()

    # Calculer les poids depuis value_eur si disponible, sinon parts égales
    weights = {}
    if "value_eur" in holdings.columns:
        total = holdings["value_eur"].sum()
        for _, row in holdings.iterrows():
            if row["ticker"] in available and total > 0:
                weights[row["ticker"]] = row["value_eur"] / total
    else:
        for tk in available:
            weights[tk] = 1.0 / len(available)

    # Corrélation moyenne pondérée
    weighted_corr = 0.0
    weight_sum = 0.0

    for i, tk_i in enumerate(available):
        for j, tk_j in enumerate(available):
            if i >= j:
                continue
            wi = weights.get(tk_i, 0)
            wj = weights.get(tk_j, 0)
            rho = corr_matrix.loc[tk_i, tk_j]
            weighted_corr += wi * wj * rho
            weight_sum += wi * wj

    avg_corr = weighted_corr / weight_sum if weight_sum > 0 else 0

    ticker_to_name = dict(zip(holdings["ticker"], holdings["name"]))
    corr_display = corr_matrix.copy()
    corr_display.columns = [ticker_to_name.get(tk, tk) for tk in corr_display.columns]
    corr_display.index = corr_display.columns

    return {
        "avg_correlation": avg_corr,
        "matrix": corr_display,
    }

def compute_asset_risk_return(holdings, prices_eur, trading_days=252, min_days=120):
    """Profil risque/rendement de chaque position (pour un scatter).

    Pour chaque actif détenu, calcule à partir de son historique de prix EUR :
    - volatility : volatilité annualisée (%)
    - annual_return : rendement annualisé du prix (%)
    Y ajoute le poids dans le portefeuille et le P&L en €.

    `min_days` : historique minimum (jours de bourse) requis pour annualiser.
    En dessous, l'annualisation extrapole trop violemment (ex. un actif
    récent qui a doublé afficherait un rendement annualisé aberrant) — la
    position est alors ignorée plutôt que d'écraser l'échelle du graphe.

    Retourne un DataFrame (une ligne par actif) ou None si données insuffisantes.
    """
    if prices_eur is None or prices_eur.empty:
        return None

    rows = []
    for _, h in holdings.iterrows():
        tk = h.get("ticker")
        if not tk or tk not in prices_eur.columns:
            continue

        series = prices_eur[tk].dropna()
        rets = series.pct_change().dropna()
        if len(rets) < min_days:
            continue

        vol = rets.std() * np.sqrt(trading_days) * 100
        growth = (1 + rets).prod()
        ann_ret = (growth ** (trading_days / len(rets)) - 1) * 100

        rows.append({
            "name": h.get("name", tk),
            "ticker": tk,
            "volatility": vol,
            "annual_return": ann_ret,
            "weight": h.get("weight", np.nan),
            "pnl_eur": h.get("pnl_eur", np.nan),
            "value_eur": h.get("value_eur", np.nan),
        })

    if not rows:
        return None
    # Tous les actifs sont conservés, y compris les plus extrêmes : ce sont
    # précisément ceux qu'on veut voir. (Un ancien filtre statistique les
    # retirait sans prévenir.) Seul `min_days` exclut, et l'app le signale.
    return pd.DataFrame(rows)


def compute_dca_vs_lump_sum(df, holdings, benchmark_prices):
    """Compare la stratégie réelle à un investissement dans le benchmark.

    Simule TOUS les flux (achats ET ventes) dans le benchmark pour une
    comparaison équitable : même argent, mêmes dates, seul le support change.

    Scénarios :
    1. Réel : ton portefeuille actuel
    2. Lump sum benchmark : l'argent net investi, tout mis le jour 1
    3. Flux benchmark : mêmes achats/ventes, mais dans le MSCI World
    """
    trades = df[df["type"].isin(["BUY", "SELL"])].copy()
    if trades.empty or benchmark_prices is None or benchmark_prices.empty:
        return None

    bench = benchmark_prices.dropna()
    if len(bench) < 2:
        return None

    end_price = bench.iloc[-1]

    # Argent frais réel = achats - ventes (le cash recyclé s'annule)
    total_buys = -trades.loc[trades["type"] == "BUY", "net_amount"].sum()
    total_sells = trades.loc[trades["type"] == "SELL", "net_amount"].sum()
    net_invested = total_buys - total_sells

    # Sans capital net positif (achats = ventes, ou export partiel), la
    # comparaison DCA/lump-sum n'a pas de sens et diviserait par zéro.
    if net_invested <= 0:
        return None

    current_value = holdings["value_eur"].sum()
    real_return = (current_value - net_invested) / net_invested

    result = {
        "net_invested": net_invested,
        "real_value": current_value,
        "real_return": real_return,
    }

    # Lump sum : l'argent net investi le premier jour dans le benchmark
    start_price = bench.iloc[0]
    ls_value = net_invested * (end_price / start_price)
    result["lump_sum_value"] = ls_value
    result["lump_sum_return"] = (ls_value - net_invested) / net_invested

    # Flux benchmark : rejouer chaque achat/vente dans le benchmark
    bench_shares = 0.0
    for _, row in trades.sort_values("datetime").iterrows():
        trade_date = pd.Timestamp(row["datetime"]).normalize()
        if trade_date.tz is not None:
            trade_date = trade_date.tz_localize(None)

        future = bench.index[bench.index >= trade_date]
        if len(future) == 0:
            continue
        price = bench.loc[future[0]]

        if row["type"] == "BUY":
            bench_shares += -row["net_amount"] / price
        elif row["type"] == "SELL":
            bench_shares -= row["net_amount"] / price  # positif pour un SELL

    dca_bench_value = bench_shares * end_price
    result["dca_bench_value"] = dca_bench_value
    result["dca_bench_return"] = (dca_bench_value - net_invested) / net_invested

    return result

def compute_allocation_history(asset_values, ticker_to_name=None):
    """Évolution de l'allocation (%) dans le temps.

    Retourne un DataFrame : index = date, colonnes = actifs, valeurs = poids en %.
    Resample hebdomadaire pour alléger le graphique.
    """
    total = asset_values.sum(axis=1)
    weights = asset_values.div(total, axis=0) * 100

    # Resample hebdo pour un graphique plus léger
    weights = weights.resample("W").last().dropna(how="all")

    if ticker_to_name:
        weights.columns = [ticker_to_name.get(tk, tk) for tk in weights.columns]

    return weights


def compute_contribution(asset_values, prices_eur, ticker_to_name=None):
    """Contribution de chaque actif au gain total, en euros.

    Pour chaque jour : gain de l'actif = parts de la veille × variation du prix.
    La somme sur toute la période = gain de marché total apporté par cet actif,
    y compris les actifs vendus depuis.
    """
    tickers = asset_values.columns.tolist()
    prices = prices_eur[tickers].reindex(asset_values.index)

    # Parts détenues = valeur / prix
    shares = asset_values / prices

    # Gain quotidien par actif : parts de la veille × variation du prix
    price_changes = prices.diff()
    daily_gains = shares.shift(1) * price_changes

    contribution = daily_gains.sum().sort_values()

    if ticker_to_name:
        contribution.index = [ticker_to_name.get(tk, tk) for tk in contribution.index]

    return contribution


def compute_return_windows(returns):
    """Rendement TWR sur différentes fenêtres."""
    if len(returns) < 2:
        return {}

    cum = (1 + returns).cumprod()
    now = cum.index[-1]
    current = cum.iloc[-1]

    windows = {
        "1M": now - pd.DateOffset(months=1),
        "3M": now - pd.DateOffset(months=3),
        "6M": now - pd.DateOffset(months=6),
        "YTD": pd.Timestamp(now.year, 1, 1),
        "1Y": now - pd.DateOffset(years=1),
    }

    result = {}
    for label, start_date in windows.items():
        past = cum[cum.index >= start_date]
        if len(past) > 1:
            result[label] = current / past.iloc[0] - 1

    result["ALL"] = current / cum.iloc[0] - 1
    return result

if __name__ == "__main__":
    from parser import load_csv
    from portfolio import compute_holdings
    from market import resolve_tickers, fetch_prices, convert_to_eur, fetch_history, convert_history_to_eur, get_currencies

    df = load_csv("transactions_export.csv")
    holdings = compute_holdings(df)
    holdings = resolve_tickers(holdings)
    holdings = fetch_prices(holdings)
    holdings = convert_to_eur(holdings)

    start = df["datetime"].min().strftime("%Y-%m-%d")
    tickers = holdings["ticker"].dropna().tolist() + ["IWDA.AS"]
    print(f"\n→ Téléchargement historique ({len(tickers)} tickers)...\n")
    prices = fetch_history(tickers, start)

    print(f"\n→ Conversion historique en EUR...")
    ticker_currencies = get_currencies(holdings)
    ticker_currencies["IWDA.AS"] = "EUR"
    prices_eur = convert_history_to_eur(prices, ticker_currencies, start)

    print(f"\n→ Reconstruction de la valeur quotidienne...")
    port_value, returns, asset_values = compute_daily_value(df, holdings, prices_eur)
    print(f"  ✓ {len(port_value)} jours, {len(returns)} rendements TWR")

    benchmark_returns = prices_eur["IWDA.AS"].pct_change().dropna() if "IWDA.AS" in prices_eur.columns else None

    print(f"\n→ Métriques :")
    metrics = compute_metrics(returns, benchmark_returns) if len(returns) > 30 else {}
    for k, v in metrics.items():
        print(f"  {k} : {v}")

    print(f"\n→ Corrélation :")
    corr = compute_portfolio_correlation(returns, holdings, prices_eur)
    if corr:
        print(f"  Corrélation moyenne pondérée : {corr['avg_correlation']:.2f}")

    print(f"\n→ DCA vs Lump Sum :")
    benchmark_prices = prices_eur["IWDA.AS"] if "IWDA.AS" in prices_eur.columns else None
    dca = compute_dca_vs_lump_sum(df, holdings, benchmark_prices)
    if dca:
        print(f"  Argent net investi : {dca['net_invested']:,.0f} €")
        print(f"  Mon portefeuille   : {dca['real_value']:,.0f} € ({dca['real_return']:+.1%})")
        if "lump_sum_value" in dca:
            print(f"  Lump sum World     : {dca['lump_sum_value']:,.0f} € ({dca['lump_sum_return']:+.1%})")
        if "dca_bench_value" in dca:
            print(f"  Mêmes flux World   : {dca['dca_bench_value']:,.0f} € ({dca['dca_bench_return']:+.1%})")