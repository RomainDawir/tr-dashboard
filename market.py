import yfinance as yf
import re
from ticker_map import ISIN_TO_TICKER
import pandas as pd


def clean_name(name):
    """Nettoie le nom Trade Republic pour la recherche Yahoo."""
    name = re.sub(r"\(.*?\)", "", name)
    noise_words = ["USD", "EUR", "GBP", "Acc", "Dist", "Core"]
    for word in noise_words:
        name = name.replace(word, "")
    return name.strip()


# Yahoo cote certaines Bourses en SOUS-UNITÉ : Londres en pence (GBp/GBX),
# = 1/100 de livre. Sans correction, la valeur est surévaluée ×100 (on prend
# le taux de la livre et on oublie de diviser par 100). Table : devise Yahoo →
# (devise réelle pour le change, facteur d'échelle).
_SUBUNIT = {"GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01)}


def _fx_base(currency):
    """(devise de change, facteur d'échelle) pour une devise cotée par Yahoo.

    Ex. « GBp » (pence) → (« GBP », 0.01) : convertir en livres puis appliquer
    le taux GBP→EUR. Une devise normale se convertit telle quelle (facteur 1).
    """
    return _SUBUNIT.get(currency, (currency, 1.0))


def resolve_tickers(holdings):
    """Convertit les ISINs en tickers Yahoo Finance.

    Stratégie en 3 étapes :
    1. Chercher dans la map ISIN_TO_TICKER (fiable)
    2. Chercher par ISIN sur Yahoo Finance
    3. Chercher par nom nettoyé sur Yahoo Finance
    """
    tickers = []

    for _, row in holdings.iterrows():
        isin = row["isin"]
        name = row["name"]
        ticker = None
        source = ""

        # Essai 1 : map locale
        if isin in ISIN_TO_TICKER:
            ticker = ISIN_TO_TICKER[isin]
            source = "map"

        # Essai 2 : recherche Yahoo par ISIN
        if ticker is None:
            try:
                results = yf.Search(isin)
                if results.quotes:
                    ticker = results.quotes[0]["symbol"]
                    source = "yahoo/isin"
            except Exception:
                pass

        # Essai 3 : recherche Yahoo par nom nettoyé
        if ticker is None:
            try:
                results = yf.Search(clean_name(name))
                if results.quotes:
                    ticker = results.quotes[0]["symbol"]
                    source = "yahoo/name"
            except Exception:
                pass

        if ticker:
            print(f"  ✓ {name} → {ticker} ({source})")
        else:
            print(f"  ✗ {name} ({isin}) → pas trouvé")

        tickers.append(ticker)

    holdings = holdings.copy()
    holdings["ticker"] = tickers
    return holdings


def _price_of(ticker):
    """Prix de clôture le plus récent + devise, ou (None, None) si indisponible.

    On prend la dernière clôture NON nulle sur ~1 mois : Yahoo renvoie souvent
    un NaN sur le dernier jour (marché encore ouvert, décalage horaire — fréquent
    pour les places asiatiques comme Hong Kong). Sans ce filtre, ce NaN était
    pris pour un prix et contaminait la valeur de la position (« sans prix »),
    tout en contournant le repli par ISIN (qui ne se déclenche que sur None).
    """
    try:
        info = yf.Ticker(ticker)
        data = info.history(period="1mo")
        if not data.empty and "Close" in data:
            close = data["Close"].dropna()
            if len(close):
                return float(close.iloc[-1]), info.fast_info.get("currency", "EUR")
    except Exception:
        pass
    return None, None


def _search_ticker(isin):
    """Cherche un ticker Yahoo à partir d'un ISIN."""
    try:
        results = yf.Search(isin)
        if results.quotes:
            return results.quotes[0]["symbol"]
    except Exception:
        pass
    return None


def fetch_prices(holdings):
    """Télécharge le prix actuel de chaque actif via Yahoo Finance.

    Si le ticker connu ne renvoie aucun prix (map obsolète, ETF radié…),
    tente un repli via recherche par ISIN et corrige le ticker en place.

    Retourne holdings avec les colonnes ajoutées :
    - current_price : prix actuel en devise locale
    - currency : devise du prix (USD, EUR, GBP, ...)
    (la colonne ticker est mise à jour si un repli a réussi.)
    """
    tickers = list(holdings["ticker"])
    prices = []
    currencies = []

    for i, (_, row) in enumerate(holdings.iterrows()):
        ticker = tickers[i]
        name = row["name"]
        isin = row["isin"] if "isin" in holdings.columns else None

        if ticker is None:
            prices.append(None)
            currencies.append(None)
            continue

        price, currency = _price_of(ticker)

        # Repli : le ticker connu ne donne rien → re-chercher via l'ISIN
        if price is None and isin:
            alt = _search_ticker(isin)
            if alt and alt != ticker:
                alt_price, alt_ccy = _price_of(alt)
                if alt_price is not None:
                    print(f"  ↻ {name} : {ticker} sans prix → repli sur {alt}")
                    ticker, price, currency = alt, alt_price, alt_ccy
                    tickers[i] = alt

        if price is not None:
            print(f"  ✓ {name} ({ticker}) : {price:.2f} {currency}")
        else:
            print(f"  ✗ {name} ({ticker}) : pas de données")

        prices.append(price)
        currencies.append(currency)

    holdings = holdings.copy()
    holdings["ticker"] = tickers
    holdings["current_price"] = prices
    holdings["currency"] = currencies
    return holdings


def convert_to_eur(holdings):
    """Convertit tous les prix en EUR.

    Pour les actifs cotés en USD, GBP, GBp (pence), etc., télécharge le taux de
    change et calcule la valeur en EUR. Les cotations en sous-unité (Londres en
    pence GBp/GBX) sont d'abord ramenées à l'unité principale via `_fx_base`,
    sinon la valeur serait surévaluée ×100.
    """
    holdings = holdings.copy()

    # Devises présentes → bases de change à télécharger (pence → GBP, etc.)
    bases = set()
    for ccy in holdings["currency"].dropna().unique():
        base, _ = _fx_base(ccy)
        if base != "EUR":
            bases.add(base)

    fx_rates = {"EUR": 1.0}
    for base in bases:
        try:
            data = yf.download(f"{base}EUR=X", period="1d", progress=False)
            if not data.empty:
                close = data["Close"]
                if isinstance(close, pd.DataFrame):
                    close = close.iloc[:, 0]
                fx_rates[base] = float(close.iloc[-1])
                print(f"  ✓ 1 {base} = {fx_rates[base]:.4f} EUR")
        except Exception as e:
            print(f"  ✗ {base}→EUR : erreur - {e}")
            fx_rates[base] = 1.0  # fallback : pas de conversion

    def _to_eur(row):
        price = row["current_price"]
        if price is None or pd.isna(price):
            return None
        base, scale = _fx_base(row["currency"]) if pd.notna(row["currency"]) else ("EUR", 1.0)
        return price * scale * fx_rates.get(base, 1.0)

    holdings["price_eur"] = holdings.apply(_to_eur, axis=1)
    holdings["value_eur"] = holdings["price_eur"] * holdings["shares"]
    return holdings

def fetch_history(tickers, start_date):
    """Télécharge l'historique des prix pour une liste de tickers.
    
    Retourne un DataFrame : index = date, colonnes = tickers, valeurs = prix de clôture.
    """
    prices = {}

    for ticker in tickers:
        if ticker is None:
            continue
        try:
            data = yf.download(ticker, start=start_date, progress=False, auto_adjust=True)
            if data.empty:
                print(f"  ✗ {ticker} : pas de données")
                continue
            close = data["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            prices[ticker] = close
            print(f"  ✓ {ticker} : {len(close)} jours")
        except Exception as e:
            print(f"  ✗ {ticker} : {e}")

    if not prices:
        return pd.DataFrame()

    df = pd.DataFrame(prices)
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    return df.ffill()

def convert_history_to_eur(prices, tickers_currencies, start_date):
    """Convertit les prix historiques en EUR."""
    if prices.empty:
        return prices

    # Bases de change nécessaires (pence → GBP, etc.), hors EUR
    bases = set()
    for ccy in tickers_currencies.values():
        base, _ = _fx_base(ccy)
        if base != "EUR":
            bases.add(base)
    if not bases:
        return prices

    fx = {}
    for base in bases:
        try:
            data = yf.download(f"{base}EUR=X", start=start_date, progress=False, auto_adjust=True)
            if not data.empty:
                close = data["Close"]
                if isinstance(close, pd.DataFrame):
                    close = close.iloc[:, 0]
                fx[base] = close
                print(f"  ✓ {base}→EUR : {len(close)} jours")
        except Exception as e:
            print(f"  ✗ {base}→EUR : {e}")

    if not fx:
        return prices

    fx_df = pd.DataFrame(fx)
    if fx_df.index.tz is not None:
        fx_df.index = fx_df.index.tz_localize(None)
    fx_df = fx_df.reindex(prices.index, method="ffill").bfill()

    result = prices.copy()
    for ticker, ccy in tickers_currencies.items():
        base, scale = _fx_base(ccy)
        if ticker in result.columns and base != "EUR" and base in fx_df.columns:
            result[ticker] = result[ticker] * scale * fx_df[base]

    return result


def get_currencies(holdings):
    """Retourne un dict ticker → devise pour chaque position."""
    currencies = {}
    for _, row in holdings.iterrows():
        if row["ticker"] and row["currency"]:
            currencies[row["ticker"]] = row["currency"]
    return currencies


# Un ticker correct affiche un prix Yahoo ≈ au prix réellement payé (à la MÊME
# date). Au-delà de ce facteur, c'est probablement un autre titre (résolution
# ISIN/nom tombée à côté). On compare à la même date, donc la volatilité de
# l'actif n'entre pas en jeu : un facteur fixe suffit (inutile de l'indexer sur
# la volatilité). On garde une marge large pour tolérer bruit FX, dividendes et
# splits modérés — le but est d'attraper les erreurs grossières (×10 et plus).
PRICE_MISMATCH_FACTOR = 8


def flag_price_mismatches(df, positions, prices_eur, factor=PRICE_MISMATCH_FACTOR):
    """Repère les tickers dont le prix Yahoo ne colle pas aux transactions.

    Pour chaque BUY/SELL, le prix réellement payé en EUR = |amount| / |shares|
    (déjà en EUR, hors frais qui sont dans une colonne à part). On le compare au
    prix Yahoo EUR du même jour et on prend la MÉDIANE des rapports sur toutes
    les transactions de l'actif — robuste au bruit de change, aux dividendes et
    à un tick isolé. Retourne dict ticker → (rapport_médian, n_trades, ok).
    """
    name_to_ticker = dict(zip(positions["name"], positions["ticker"]))
    trades = df[df["type"].isin(["BUY", "SELL"])].copy()
    trades["ticker"] = trades["name"].map(name_to_ticker)

    verdicts = {}
    for tk, group in trades.groupby("ticker"):
        if tk is None or tk not in prices_eur.columns:
            continue
        series = prices_eur[tk].dropna()
        if series.empty:
            continue
        ratios = []
        for _, row in group.iterrows():
            shares = abs(row["shares"]) if pd.notna(row["shares"]) else 0.0
            amount = abs(row["amount"]) if pd.notna(row["amount"]) else 0.0
            if shares <= 0 or amount <= 0:
                continue
            day = pd.Timestamp(row["datetime"])
            day = (day.tz_localize(None) if day.tz is not None else day).normalize()
            yahoo = series.asof(day)
            if pd.notna(yahoo) and yahoo > 0:
                ratios.append(yahoo / (amount / shares))
        if not ratios:
            continue
        median_ratio = float(pd.Series(ratios).median())
        ok = (1 / factor) <= median_ratio <= factor
        verdicts[tk] = (median_ratio, len(ratios), ok)
    return verdicts


if __name__ == "__main__":
    from parser import load_csv
    from portfolio import compute_holdings

    df = load_csv("transactions_export.csv")
    holdings = compute_holdings(df)

    print(f"→ Résolution des tickers ({len(holdings)} positions)...\n")
    holdings = resolve_tickers(holdings)

    print(f"\n→ Téléchargement des prix...\n")
    holdings = fetch_prices(holdings)

    print(f"\n→ Conversion en EUR...\n")
    holdings = convert_to_eur(holdings)

    print(f"\n✓ Portefeuille :")
    cols = ["name", "ticker", "shares", "total_cost", "value_eur"]
    print(holdings[cols].to_string(index=False))

    total_cost = holdings["total_cost"].sum()
    total_value = holdings["value_eur"].sum()
    pnl = total_value - total_cost
    print(f"\n  Investi  : {total_cost:,.2f} €")
    print(f"  Valeur   : {total_value:,.2f} €")
    print(f"  P&L      : {pnl:+,.2f} € ({pnl/total_cost:+.1%})")
