import io
import pandas as pd

# Colonnes minimales attendues dans un export Trade Republic
REQUIRED_COLUMNS = ["datetime", "type", "name", "symbol", "shares", "amount"]


def load_csv(filepath):
    """Lit et nettoie l'export CSV de transactions Trade Republic.

    Le séparateur est détecté automatiquement : Trade Republic exporte tantôt
    avec des virgules, tantôt avec des points-virgules selon la région/version.
    Lève ValueError avec un message clair si le fichier est vide, illisible
    ou ne ressemble pas à un export Trade Republic (colonnes manquantes).
    """
    # Lire le texte brut une seule fois pour pouvoir essayer plusieurs
    # séparateurs sans reconsommer un flux (BytesIO) ni rouvrir le fichier.
    try:
        raw = filepath.read() if hasattr(filepath, "read") else open(filepath, "rb").read()
    except Exception as e:
        raise ValueError(f"Impossible de lire le CSV : {e}")

    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig", errors="replace")
    if not raw.strip():
        raise ValueError("Le fichier CSV est vide.")

    # Garder le séparateur qui produit réellement les colonnes attendues.
    df = None
    for sep in (",", ";", "\t"):
        try:
            candidate = pd.read_csv(io.StringIO(raw), sep=sep)
        except Exception:
            continue
        if set(REQUIRED_COLUMNS).issubset(candidate.columns):
            df = candidate
            break
        if df is None:
            df = candidate  # premier format lisible : sert au message d'erreur clair

    if df is None:
        raise ValueError("Impossible de lire le CSV : format non reconnu.")

    if df.empty:
        raise ValueError("Le fichier CSV ne contient aucune transaction.")

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            "Colonnes manquantes : "
            + ", ".join(missing)
            + ". S'agit-il bien d'un export de transactions Trade Republic ?"
        )

    df["datetime"] = pd.to_datetime(df["datetime"], utc=True, errors="coerce")
    df = df.dropna(subset=["datetime"])

    for col in ["shares", "price", "amount", "fee", "tax"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Un champ de trésorerie vide = aucun mouvement (0), pas une valeur inconnue.
    # Trade Republic laisse parfois `amount`/`fee`/`tax` vides sur des micro-lignes
    # (fractions de part sous le centime). Sans ce garde-fou, un seul NaN se
    # propage et fausse des calculs entiers : coût total NaN, XIRR qui diverge
    # jusqu'à afficher un MWR annualisé de +1000%.
    for col in ["amount", "fee", "tax"]:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = df[col].fillna(0.0)

    # Trésorerie réellement engagée par ligne : montant + frais + taxe (les deux
    # derniers sont déjà négatifs). Pour un achat, c'est le vrai coût
    # d'acquisition (frais de courtage et taxe sur les opérations de bourse
    # compris) ; pour une vente, le produit net. Tous les calculs de capital
    # investi, de coût et de plus-value s'appuient dessus, pour rester cohérents.
    df["net_amount"] = df["amount"] + df["fee"] + df["tax"]

    return df


if __name__ == "__main__":
    df = load_csv("transactions_export.csv")
    print(f"✓ {len(df)} transactions chargées ({df['datetime'].min().date()} → {df['datetime'].max().date()})")
