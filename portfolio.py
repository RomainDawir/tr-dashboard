import pandas as pd


def _current_isin(group):
    """ISIN courant d'un actif = symbole du trade réel le plus récent.

    Après une fusion (MERGER), l'ISIN change : prendre le premier symbole
    donnerait l'ancien ISIN radié. On privilégie donc le dernier BUY/SELL,
    puis à défaut le dernier symbole non nul disponible.
    """
    real = group[group["type"].isin(["BUY", "SELL"])].sort_values("datetime")
    symbols = real["symbol"].dropna()
    if len(symbols):
        return symbols.iloc[-1]
    fallback = group.sort_values("datetime")["symbol"].dropna()
    return fallback.iloc[-1] if len(fallback) else None


def compute_holdings(df):
    """Calcule les positions ouvertes à partir des BUY, SELL et MERGER."""
    trades = df[df["type"].isin(["BUY", "SELL", "MERGER"])].copy()
    if trades.empty:
        return pd.DataFrame(
            columns=["name", "isin", "shares", "total_cost", "avg_cost"]
        )

    holdings = []

    for asset_name, group in trades.groupby("name"):
        total_shares = 0.0
        total_cost = 0.0

        for _, row in group.sort_values("datetime").iterrows():
            if row["type"] == "BUY":
                total_shares += row["shares"]
                total_cost += -row["net_amount"]

            elif row["type"] == "SELL" and total_shares > 0:
                avg_cost = total_cost / total_shares
                # Borner à ce qu'on détient : un export partiel (achats manquants)
                # pourrait sinon faire passer les parts et le coût en négatif.
                sold_shares = min(abs(row["shares"]), total_shares)
                total_shares -= sold_shares
                total_cost -= sold_shares * avg_cost

            elif row["type"] == "MERGER":
                # Le merger ajuste le nombre de parts sans changer le coût
                # shares négatif = anciennes parts retirées
                # shares positif = nouvelles parts ajoutées
                total_shares += row["shares"]

        if total_shares > 0.001:
            holdings.append({
                "name": asset_name,
                "isin": _current_isin(group),
                "shares": round(total_shares, 6),
                "total_cost": round(total_cost, 2),
                "avg_cost": round(total_cost / total_shares, 2),
            })

    if not holdings:
        return pd.DataFrame(
            columns=["name", "isin", "shares", "total_cost", "avg_cost"]
        )

    return pd.DataFrame(holdings)


def compute_traded_names(df):
    """Toutes les positions JAMAIS négociées (ouvertes ET revendues).

    Comme `compute_holdings` mais sans le filtre « parts > 0 » : on garde aussi
    les positions entièrement soldées. Sert à reconstruire la valeur historique
    du portefeuille — sinon une position revendue (ex. un ETF arbitré) disparaît
    du graphique et sa vente crée un faux saut. Retourne un DataFrame [name, isin].
    """
    trades = df[df["type"].isin(["BUY", "SELL", "MERGER"])].copy()
    if trades.empty:
        return pd.DataFrame(columns=["name", "isin"])

    rows = [
        {"name": name, "isin": _current_isin(group)}
        for name, group in trades.groupby("name")
    ]
    return pd.DataFrame(rows)


def compute_cashflow_summary(df):
    """Réconcilie tous les flux pour un rendement total honnête.

    Reproduit la logique de Trade Republic :
    - net investi = Σ achats − Σ ventes (le cash récupéré en vendant réduit
      le capital immobilisé)
    - plus-value réalisée = pour chaque vente, produit − coût moyen des parts
      vendues (méthode du coût moyen pondéré, comme les positions ouvertes)

    Retourne un dict avec toutes les briques du rendement total.
    """
    trades = df[df["type"].isin(["BUY", "SELL", "MERGER"])].copy()

    total_buys = -df.loc[df["type"] == "BUY", "net_amount"].sum()
    total_sells = df.loc[df["type"] == "SELL", "net_amount"].sum()

    # Plus-value réalisée : rejouer les ventes actif par actif au coût moyen
    realized_pnl = 0.0
    for _, group in trades.groupby("name"):
        shares = 0.0
        cost = 0.0
        for _, row in group.sort_values("datetime").iterrows():
            if row["type"] == "BUY":
                shares += row["shares"]
                cost += -row["net_amount"]
            elif row["type"] == "SELL" and shares > 0:
                avg = cost / shares
                sold = abs(row["shares"])
                sold = min(sold, shares)
                realized_pnl += row["net_amount"] - sold * avg
                shares -= sold
                cost -= sold * avg
            elif row["type"] == "MERGER":
                shares += row["shares"]

    dividends = df.loc[df["type"] == "DIVIDEND", "amount"].sum()
    interests = df.loc[df["type"] == "INTEREST_PAYMENT", "amount"].sum()
    fees = -df["fee"].sum()
    taxes = -df["tax"].sum()

    return {
        "total_buys": round(total_buys, 2),
        "total_sells": round(total_sells, 2),
        "net_invested": round(total_buys - total_sells, 2),
        "realized_pnl": round(realized_pnl, 2),
        "dividends": round(dividends, 2),
        "interests": round(interests, 2),
        "fees": round(fees, 2),
        "taxes": round(taxes, 2),
    }


def compute_cash_balance(df):
    """Solde de cash disponible sur le compte.

    Chaque transaction déplace du cash via la colonne `amount` (signée :
    négatif = sortie, positif = entrée). Les frais et taxes sont stockés à
    part (colonnes `fee`/`tax`, déjà négatifs) et réduisent le cash en plus
    du montant. Le solde est donc simplement la somme des trois colonnes sur
    tout l'historique du compte.
    """
    return round(
        float(df["amount"].sum() + df["fee"].sum() + df["tax"].sum()), 2
    )


# Types de dépenses (argent qui sort, hors investissement)
CARD_TYPES = ["CARD_TRANSACTION", "CARD_TRANSACTION_INTERNATIONAL"]
TRANSFER_OUT_TYPES = ["TRANSFER_INSTANT_OUTBOUND", "CUSTOMER_OUTBOUND_REQUEST"]
# Types de dépôts (argent qui entre, hors ventes/dividendes)
TRANSFER_IN_TYPES = ["TRANSFER_INBOUND", "TRANSFER_INSTANT_INBOUND",
                     "CUSTOMER_INBOUND", "CUSTOMER_INPAYMENT"]
# Récompenses Trade Republic : « Saveback » (1 %/arrondis de la carte, crédités
# en cash PUIS investis via un plan). Montant positif, sans parts — les parts
# arrivent par des BUY séparés déjà comptés. C'est de l'argent offert (un revenu).
REWARD_TYPES = ["BENEFITS_SAVEBACK"]


def compute_monthly_history(df):
    """Agrège les flux par mois : investi, dividendes, intérêts, ventes, dépenses."""
    df = df.copy()
    df["year"] = df["datetime"].dt.year
    df["month"] = df["datetime"].dt.month

    rows = []
    for (year, month), group in df.groupby(["year", "month"]):
        invested = -group.loc[group["type"] == "BUY", "net_amount"].sum()
        dividends = group.loc[group["type"] == "DIVIDEND", "amount"].sum()
        interests = group.loc[group["type"] == "INTEREST_PAYMENT", "amount"].sum()
        sells = group.loc[group["type"] == "SELL", "net_amount"].sum()
        fees = -group["fee"].sum()
        taxes = -group["tax"].sum()
        # Dépenses : montants négatifs dans le CSV → négation pour un total positif
        card = -group.loc[group["type"].isin(CARD_TYPES), "amount"].sum()
        transfers_out = -group.loc[group["type"].isin(TRANSFER_OUT_TYPES), "amount"].sum()
        # Dépôts : montants positifs dans le CSV → total positif directement
        deposits = group.loc[group["type"].isin(TRANSFER_IN_TYPES), "amount"].sum()
        # Saveback : récompense carte créditée (positive), un revenu
        saveback = group.loc[group["type"].isin(REWARD_TYPES), "amount"].sum()

        rows.append({
            "year": year,
            "month": month,
            "invested": round(invested, 2),
            "dividends": round(dividends, 2),
            "interests": round(interests, 2),
            "sells": round(sells, 2),
            "fees": round(fees, 2),
            "taxes": round(taxes, 2),
            "card": round(card, 2),
            "transfers_out": round(transfers_out, 2),
            "deposits": round(deposits, 2),
            "saveback": round(saveback, 2),
        })

    result = pd.DataFrame(rows).sort_values(["year", "month"]).reset_index(drop=True)
    result["date"] = pd.to_datetime(result["year"].astype(str) + "-" + result["month"].astype(str) + "-01")
    result["cum_invested"] = result["invested"].cumsum()
    return result


if __name__ == "__main__":
    from parser import load_csv

    df = load_csv("transactions_export.csv")

    holdings = compute_holdings(df)
    print(f"✓ {len(holdings)} positions ouvertes\n")
    print(holdings.to_string(index=False))

    print("\n")
    history = compute_monthly_history(df)
    print(f"✓ {len(history)} mois d'historique\n")
    print(history.to_string(index=False))