# ISIN → Yahoo Finance ticker
#
# This map is checked FIRST before searching Yahoo Finance.
# It covers the most common ETFs and stocks available on Trade Republic
# in Europe. If your asset is missing or incorrect, add a line below.
#
# Format: "ISIN": "YAHOO_TICKER",
# To find the right ticker: search your ISIN on finance.yahoo.com

ISIN_TO_TICKER = {

    # ─── MSCI World ──────────────────────────────────────────────────
    "IE00B4L5Y983": "IWDA.AS",     # iShares Core MSCI World (Acc)
    "LU1781541179": "MWRD.PA",     # Amundi MSCI World (LU)
    "IE00BJ0KDQ92": "SUSW.L",     # iShares MSCI World SRI
    "LU2572257124": "LCUW.DE",    # Amundi MSCI World V (Acc)
    "IE00B0M62Q58": "IWRD.L",     # iShares MSCI World (Dist)
    "IE00BFY0GT14": "SWRD.L",     # SPDR MSCI World
    "FR0010315770": "CW8.PA",     # Amundi MSCI World (FR)
    "LU0392494562": "XDWD.DE",    # Xtrackers MSCI World
    "IE000BI8OT95": "MWRD.PA",    # Amundi MSCI World (IE, post-fusion)
    "LU1437016972": "AUEM.PA",    # Amundi MSCI World ex Europe

    # ─── S&P 500 ─────────────────────────────────────────────────────
    "IE00B5BMR087": "CSPX.L",     # iShares Core S&P 500 (Acc)
    "IE00BFMXXD54": "VUAA.AS",    # Vanguard S&P 500 (Acc)
    "IE0031442068": "IUSA.L",     # iShares S&P 500 (Dist)
    "IE00B3XXRP09": "VUSA.L",     # Vanguard S&P 500 (Dist)
    "LU0496786574": "XSPX.DE",    # Xtrackers S&P 500
    "IE000XZSV718": "SPXS.L",     # Invesco S&P 500
    "LU1681048804": "500.PA",     # Amundi S&P 500

    # ─── Europe ──────────────────────────────────────────────────────
    "LU0908500753": "MEUD.PA",    # Amundi Core STOXX Europe 600 (Acc)
    "DE0002635307": "EXSA.DE",    # iShares STOXX Europe 600
    "LU0378434582": "XMEU.DE",    # Xtrackers MSCI Europe
    "IE00B4K48X80": "SMEA.L",     # iShares Core MSCI Europe
    "LU1681042609": "CEU.PA",     # Amundi MSCI Europe
    "IE00BFNM3D14": "VWCG.DE",   # Vanguard FTSE Dev Europe
    "LU0846194776": "VEUR.AS",    # Vanguard FTSE Dev Europe (Dist)

    # ─── Emerging Markets ────────────────────────────────────────────
    "LU1681045370": "AEEM.PA",    # Amundi MSCI Emerging Markets (Acc)
    "IE00BKM4GZ66": "EIMI.L",    # iShares Core MSCI EM IMI (Acc)
    "IE00B4L5YC18": "IEMA.L",    # iShares MSCI EM (Dist)
    "LU0635178014": "XMME.DE",   # Xtrackers MSCI EM
    "IE00BZ163L38": "VFEA.AS",   # Vanguard FTSE EM

    # ─── Nasdaq 100 ──────────────────────────────────────────────────
    "IE00B53SZB19": "CNDX.L",    # iShares Nasdaq 100 (Acc)
    "IE00BFMNHK08": "EQQQ.L",   # Invesco Nasdaq 100
    "LU1681038243": "ANX.PA",    # Amundi Nasdaq 100

    # ─── Gold ────────────────────────────────────────────────────────
    "IE00B4ND3602": "IGLN.L",    # iShares Physical Gold
    "JE00B1VS3770": "SGLN.L",    # WisdomTree Physical Gold
    "DE000A0S9GB0": "EUWX.DE",   # Xetra-Gold
    "JE00B588CD74": "PHAU.L",    # WisdomTree Physical Gold (USD)
    "IE00B579F325": "SGLD.L",    # Invesco Physical Gold

    # ─── Bonds ───────────────────────────────────────────────────────
    "IE00BYXYYK40": "IBTA.L",    # iShares USD Treasury 1-3y
    "LU1681046691": "AFBB.PA",   # Amundi US Treasury 1-3y
    "IE00B1FZSC47": "IEAC.L",    # iShares EUR Corp Bond
    "LU0290355717": "XBLE.DE",   # Xtrackers EUR Corp Bond
    "IE00B3F81R35": "IBCX.L",    # iShares Core EUR Corp Bond
    "IE0032895942": "IGLT.L",    # iShares Core UK Gilts
    "LU1437016204": "AFRN.PA",   # Amundi Floating Rate EUR

    # ─── Momentum / Factor ───────────────────────────────────────────
    "IE00BL25JP72": "IWMO.L",    # iShares MSCI World Momentum
    "IE00BP3QZ825": "IWVL.L",    # iShares MSCI World Value
    "IE00BL25JN58": "IWQU.L",    # iShares MSCI World Quality
    "IE00BL25JM42": "IFSW.L",    # iShares MSCI World Size

    # ─── Health Care ─────────────────────────────────────────────────
    "IE00BYTRRD19": "IUHC.L",    # iShares MSCI World Health Care

    # ─── Clean Energy / Thematic ─────────────────────────────────────
    "IE00B1XNHC34": "INRG.L",    # iShares Global Clean Energy
    "IE00BFYN8Y92": "IUIT.L",    # iShares MSCI World IT
    "IE000U58J0M1": "DGTL.L",    # iShares Digitalisation

    # ─── All World / FTSE ────────────────────────────────────────────
    "IE00BK5BQT80": "VWCE.DE",   # Vanguard FTSE All-World (Acc)
    "IE00B3RBWM25": "VWRL.AS",   # Vanguard FTSE All-World (Dist)

    # ═══ ACTIONS — Mega Caps ═════════════════════════════════════════

    # ─── US Tech ─────────────────────────────────────────────────────
    "US02079K3059": "GOOGL",      # Alphabet Class A
    "US02079K1079": "GOOG",       # Alphabet Class C
    "US0378331005": "AAPL",       # Apple
    "US5949181045": "MSFT",       # Microsoft
    "US0231351067": "AMZN",       # Amazon
    "US67066G1040": "NVDA",       # NVIDIA
    "US30303M1027": "META",       # Meta Platforms
    "US88160R1014": "TSLA",       # Tesla
    "US79466L3024": "CRM",        # Salesforce
    "US00724F1012": "ADBE",       # Adobe
    "US46625H1005": "JPM",        # JPMorgan Chase
    "US92826C8394": "V",          # Visa
    "US5801351017": "MCD",        # McDonald's
    "US7427181091": "PG",         # Procter & Gamble
    "US4781601046": "JNJ",        # Johnson & Johnson
    "US91324P1021": "UNH",        # UnitedHealth
    "US2546871060": "DIS",        # Walt Disney
    "US17275R1023": "CSCO",       # Cisco
    "US4592001014": "IBM",        # IBM
    "US7170811035": "PFE",        # Pfizer
    "US0846707026": "BRK-B",      # Berkshire Hathaway B
    "US6541061031": "NKE",        # Nike
    "US1912161007": "KO",         # Coca-Cola
    "US7134481081": "PEP",        # PepsiCo
    "US4370761029": "HD",         # Home Depot
    "US2605661048": "DHR",        # Danaher
    "US22160K1051": "COST",       # Costco
    "US64110L1061": "NFLX",       # Netflix
    "US4612021034": "INTC",       # Intel
    "US0079031078": "AMD",        # AMD
    "US0382221051": "AMAT",       # Applied Materials
    "US09075V1026": "BKNG",       # Booking Holdings
    "US70450Y1038": "PYPL",       # PayPal
    "US8552441094": "SBUX",       # Starbucks
    "US01609W1027": "BABA",       # Alibaba (US ADR)
    "US87612E1064": "TER",        # Teradyne

    # ─── US Defence / Industrial ─────────────────────────────────────
    "US5024311095": "LHX",        # L3Harris
    "US6974351057": "PM",         # Philip Morris
    "US9128291004": "RTX",        # RTX (Raytheon)
    "US5398301094": "LMT",        # Lockheed Martin
    "US0970231058": "BA",         # Boeing

    # ─── US Small / Thematic ─────────────────────────────────────────
    "US46222L1089": "IONQ",       # IonQ
    "US5533681012": "MP",         # MP Materials
    "US7731211089": "RKLB",       # Rocket Lab
    "US46125A1007": "LUNR",       # Intuitive Machines
    "US36467W1099": "QBTS",       # D-Wave Quantum

    # ─── US Uranium / Energy ─────────────────────────────────────────
    "CA13321L1085": "CCJ",        # Cameco (NYSE)
    "US8816242098": "TDG",        # TransDigm
    "US8740391003": "TSM",        # TSMC (US ADR)

    # ─── Europe ──────────────────────────────────────────────────────
    "NL0010273215": "ASML.AS",    # ASML
    "DE0007030009": "RHM.DE",     # Rheinmetall
    "FR0000121972": "SU.PA",      # Schneider Electric
    "NL0000235190": "AIR.PA",     # Airbus
    "FR0000121014": "MC.PA",      # LVMH
    "DE0007164600": "SAP.DE",     # SAP
    "DE0007100000": "MBG.DE",     # Mercedes-Benz
    "NL0011821202": "ING.AS",     # ING Group
    "DE000DTR0CK8": "DTG.DE",     # Daimler Truck
    "FI0009000681": "NOKIA.HE",   # Nokia
    "FR0000131104": "BNP.PA",     # BNP Paribas
    "DE0005557508": "DTE.DE",     # Deutsche Telekom
    "CH0038863350": "NESN.SW",    # Nestlé
    "CH0012032048": "ROG.SW",     # Roche
    "CH0012005267": "NOVN.SW",    # Novartis
    "DK0062498333": "NOVO-B.CO",  # Novo Nordisk
    "DE0008430026": "MUV2.DE",    # Munich Re
    "DE0005140008": "DBK.DE",     # Deutsche Bank
    "FR0000120271": "TTE.PA",     # TotalEnergies
    "IT0003128367": "ENEL.MI",    # Enel
    "ES0113900J37": "SAN.MC",     # Banco Santander
    "GB0002374006": "DGE.L",      # Diageo
    "GB0005405286": "HSBA.L",     # HSBC
    "GB00BP6MXD84": "SHEL.L",     # Shell
    "GB0007188757": "RIO.L",      # Rio Tinto
}