"""Fichier réunissant nos scénarios : en ajouter un = ajouter un dictionnaire, sans toucher au package."""

# identifiants CoinGecko de grandes cryptos cotées contre USDT sur Binance, sans les stablecoins
GRANDES_CRYPTOS = [
    "bitcoin", "ethereum", "binancecoin", "ripple", "solana", "tron", "hyperliquid", "zcash",
    "dogecoin", "chainlink", "cardano", "stellar", "bitcoin-cash", "litecoin", "near", "uniswap",
    "avalanche-2", "sui", "hedera-hashgraph", "bittensor", "shiba-inu", "pepe", "aave",
    "polkadot", "internet-computer",
]

COMMUN = {
    "start": "2026-02-01",
    "end": "2026-11-30",
    "rebalancing": "monthly",
    "initial_value": 100,
    "fees_bps": 10,  # 0,10 % du montant négocié, tarif de base de Binance au comptant
    "source": "csv",
}

# le thème DeFi de CoinGecko contient aussi un stablecoin (DAI) et du SOL staké (BNSOL)
DEFI = {"theme": "decentralized-finance-defi", "exclude": ["dai", "binance-staked-sol"]}

# même règle pour tous les thèmes : seule la composition de l'univers change
INDICE_THEMATIQUE = {
    "selection": [{"name": "market_cap", "top_n": 10}],
    "weighting": "market_cap",
    "constraints": [{"name": "max_weight", "limit": 0.25}],
}

SCENARIOS = {
    # Référence : acheter du bitcoin et ne plus y toucher
    "reference_bitcoin": {
        **COMMUN,
        "universe": {"coins": ["bitcoin"]},
        "strategy": {"weighting": "equal"},
    },
    # Famille 1 : indice de marché, puis le même sans poids maximal
    "indice_marche": {
        **COMMUN,
        "universe": {"coins": GRANDES_CRYPTOS},
        "strategy": {
            "selection": [{"name": "market_cap", "top_n": 10}],
            "weighting": "market_cap",
            "constraints": [{"name": "max_weight", "limit": 0.30}],
        },
    },
    "indice_marche_sans_plafond": {
        **COMMUN,
        "universe": {"coins": GRANDES_CRYPTOS},
        "strategy": {
            "selection": [{"name": "market_cap", "top_n": 10}],
            "weighting": "market_cap",
        },
    },
    # Famille 2 : indices thématiques, et la variante équipondérée de la DeFi
    "indice_defi": {**COMMUN, "universe": DEFI, "strategy": INDICE_THEMATIQUE},
    "indice_layer1": {**COMMUN, "universe": {"theme": "layer-1"}, "strategy": INDICE_THEMATIQUE},
    "indice_ia": {**COMMUN, "universe": {"theme": "artificial-intelligence"}, "strategy": INDICE_THEMATIQUE},
    "indice_defi_equipondere": {
        **COMMUN,
        "universe": DEFI,
        "strategy": {
            "selection": [{"name": "market_cap", "top_n": 10}],
            "weighting": "equal",
        },
    },
    # Famille 3 : stratégies quantitatives long-only
    "momentum": {
        **COMMUN,
        "universe": {"coins": GRANDES_CRYPTOS},
        "strategy": {
            "selection": [{"name": "momentum", "top_n": 5, "lookback": 90}],
            "weighting": "equal",
        },
    },
    "faible_volatilite": {
        **COMMUN,
        "universe": {"coins": GRANDES_CRYPTOS},
        "strategy": {
            "selection": [{"name": "low_volatility", "top_n": 5, "lookback": 60}],
            "weighting": {"name": "inverse_volatility", "lookback": 60},
        },
    },
    # Combinaison des trois : dans la DeFi, les 15 plus grosses capis, puis les 5 meilleurs momentums
    "momentum_defi": {
        **COMMUN,
        "universe": DEFI,
        "strategy": {
            "selection": [
                {"name": "market_cap", "top_n": 15},
                {"name": "momentum", "top_n": 5, "lookback": 90},
            ],
            "weighting": {"name": "inverse_volatility", "lookback": 60},
            "constraints": [{"name": "max_weight", "limit": 0.30}],
        },
    },
}

# un graphique par question : titre et scénarios à comparer (le bitcoin est ajouté partout)
# un scénario absent d'ici tourne normalement, il n'est simplement pas tracé
GRAPHIQUES = {
    "indice_marche": ("Indice de marché : effet du poids maximal",
                      ["indice_marche", "indice_marche_sans_plafond"]),
    "indices_thematiques": ("Indices thématiques",
                            ["indice_defi", "indice_defi_equipondere", "indice_layer1", "indice_ia"]),
    "strategies_quantitatives": ("Stratégies quantitatives",
                                 ["momentum", "faible_volatilite", "momentum_defi"]),
}
