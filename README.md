# Backtest de stratégies crypto long-only

Ceci est un projet de programmation orientée objet, Master 272, Université Paris Dauphine.
Auteurs : Maël Coredo, Arthur Barthelemy, Cosima Icardent-Schwengbeck

Le package `crypto_backtest` reçoit un dictionnaire de configuration et renvoie le track record,
les poids et les métriques d'une stratégie. Il couvre les 3 familles de stratégies sur crypto-actifs cotés sur binance : indices de marché, indices
thématiques et stratégies quantitatives. Toute combinaison des trois s'écrit dans la
configuration, sans nouveau code.

## Installation

Python 3.11 ou plus récent.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Sous macOS ou Linux : `python3 -m venv .venv` puis `source .venv/bin/activate`.

## Comment l'utiliser

```powershell
python main.py                        # pour effectuer tous les scénarios, à partir des CSV de data/, sans réseau
python main.py momentum indice_defi   # pour seulement certains scénarios
python sensibilite.py                 # pour les tests de sensibilité, moins d'une minute
python main.py --api                  # pour que ça télécharge d'abord les données qui manquent
```

Les données sont fournies dans `data/` (dates de téléchargement dans `extraction.csv`) : la première
commande suffit pour retrouver nos résultats, qui ne changent pas d'un jour à l'autre.

Les scénarios sont dans `scenarios.py`. Pour chacun, `results/<scénario>/` contient :

| Fichier | Contenu |
|---|---|
| `track_record.csv` | valeur quotidienne du portefeuille |
| `target_weights.csv`, `effective_weights.csv` | poids cibles à chaque rebalancement, poids effectifs chaque jour |
| `metrics.csv` | toutes les métriques |
| `trades.csv` | turnover et frais de chaque rebalancement |
| `config.json` | la configuration utilisée, que `run_backtest` peut relire telle quelle |

`results/` contient aussi `comparaison.csv`, trois graphiques et les tableaux `sensibilite_*.csv`. Le
comparatif et les graphiques ne sont réécrits que si tous les scénarios ont tourné.

Gestion des limites de récupération des données : Avec `--api` et un dossier `data/` vide, compter plusieurs dizaines de minutes : CoinGecko accepte environ
5 appels par minute sans clé, et il en faut un par actif. Une clé Demo gratuite accélère beaucoup
(`$env:COINGECKO_API_KEY = "CG-..."`). Si le téléchargement s'interrompt, relancer la même commande.

Depuis Python :

```python
from crypto_backtest import run_backtest
from scenarios import SCENARIOS

result = run_backtest(SCENARIOS["indice_marche"])
print(result)                        # pour afficher le résumé lisible
result.track_record                  # pour aussi afficher les métriques clés tel que : target_weights, effective_weights, trades, metrics
result.to_csv("results/mon_test")
```

## Configuration

| Clé | Rôle | Défaut |
|---|---|---|
| `start`, `end` | dates au format AAAA-MM-JJ | obligatoires |
| `universe` | `{"coins": [...]}` (identifiants CoinGecko) ou `{"theme": "..."}`, avec `"exclude": [...]` au besoin | obligatoire |
| `strategy` | `selection`, `weighting`, `constraints` (voir ci-dessous) | obligatoire |
| `rebalancing` | `daily`, `weekly` (lundi), `monthly` ou `quarterly` (premier jour) | `monthly` |
| `initial_value` | valeur de départ du track record | `100` |
| `fees_bps` | frais en points de base du montant négocié (10 = 0,10 %) | `0` |
| `source` | `"csv"` ou `"api"`, ou `{"name": "csv", "folder": "autre_dossier"}` | `"csv"` |
| `min_history` | jours de cotation exigés avant qu'un actif entre dans l'univers | `90` |
| `risk_free_rate` | taux sans risque annuel du ratio de Sharpe | `0` |
| `signal_lag` | `0` : on décide avec la clôture du jour, `1` : avec celle de la veille | `0` |

Briques disponibles pour `strategy` :

| Étape | `name` | Paramètres |
|---|---|---|
| `selection` (liste, appliquée dans l'ordre) | `market_cap`, `momentum`, `low_volatility` | `top_n`, et `lookback` en jours pour les deux derniers |
| `weighting` | `equal`, `market_cap`, `inverse_volatility` | `lookback` pour le dernier |
| `constraints` (liste) | `max_weight` | `limit` |

**Indice de marché** : les 10 plus grosses capitalisations, 30 % au plus par actif.

```python
from crypto_backtest import run_backtest

config = {
    "start": "2026-02-01",
    "end": "2026-11-30",
    "universe": {"coins": [
        "bitcoin", "ethereum", "binancecoin", "ripple", "solana", "tron",
        "zcash", "dogecoin", "chainlink", "cardano", "stellar", "litecoin",
    ]},
    "strategy": {
        "selection": [{"name": "market_cap", "top_n": 10}],
        "weighting": "market_cap",
        "constraints": [{"name": "max_weight", "limit": 0.30}],
    },
    "rebalancing": "monthly",
    "initial_value": 100,
    "fees_bps": 10,
    "source": "csv",
}
print(run_backtest(config))
```

**Indice thématique équipondéré** : dans la même configuration, on remplace l'univers et la stratégie.

```python
    "universe": {"theme": "decentralized-finance-defi", "exclude": ["dai", "binance-staked-sol"]},
    "strategy": {"selection": [{"name": "market_cap", "top_n": 10}], "weighting": "equal"},
```

**Combinaison** : dans un thème, les 15 plus grosses capitalisations, puis les 5 meilleurs
momentums, pondérés par l'inverse de la volatilité.

```python
    "strategy": {
        "selection": [
            {"name": "market_cap", "top_n": 15},
            {"name": "momentum", "top_n": 5, "lookback": 90},
        ],
        "weighting": {"name": "inverse_volatility", "lookback": 60},
        "constraints": [{"name": "max_weight", "limit": 0.30}],
    },
```

Une stratégie sans market cap peut remonter bien avant 365 jours, par exemple un momentum
depuis 2021.

## Métriques

| Nom | Définition |
|---|---|
| `total_return` | valeur finale / valeur initiale - 1 |
| `annual_return` | rendement total composé sur 365 jours |
| `annual_volatility` | écart-type des rendements quotidiens x racine de 365 |
| `sharpe_ratio` | (moyenne des rendements quotidiens x 365 - `risk_free_rate`) / `annual_volatility` |
| `max_drawdown` | plus forte baisse depuis un plus haut |
| `average_turnover` | moyenne par rebalancement de la moitié de la somme des écarts de poids |
| `total_fees` | total des frais, dans l'unité du track record |
| `effective_assets` | moyenne quotidienne de 1 / somme des poids au carré |

Le nombre effectif d'actifs mesure la concentration : 10 actifs équipondérés donnent 10, mais 10 actifs
dont l'un pèse 60 % donnent moins de 3.

## Résultats

Règle de base : 
Du 01/02/2026 au 30/11/2026, rebalancement mensuel, frais de 10 points de base.

| Scénario | Rendement | Volatilité | Sharpe | Max drawdown | Turnover moyen | Nombre effectif |
|---|---|---|---|---|---|---|
| `reference_bitcoin` | -22,5 % | 45,0 % | -0,46 | -31,9 % | 0,0 % | 1,0 |
| `indice_marche` | -25,9 % | 49,2 % | -0,49 | -36,8 % | 2,1 % | 4,7 |
| `indice_marche_sans_plafond` | -24,1 % | 46,4 % | -0,49 | -34,0 % | 0,5 % | 1,8 |
| `indice_defi` | -6,9 % | 61,8 % | 0,17 | -46,0 % | 5,3 % | 7,4 |
| `indice_defi_equipondere` | 1,2 % | 61,6 % | 0,33 | -45,5 % | 12,7 % | 9,8 |
| `indice_layer1` | -26,0 % | 48,8 % | -0,50 | -36,8 % | 2,0 % | 5,5 |
| `indice_ia` | 14,6 % | 74,8 % | 0,59 | -44,1 % | 6,7 % | 5,6 |
| `momentum` | -3,8 % | 69,2 % | 0,28 | -47,6 % | 40,5 % | 4,9 |
| `faible_volatilite` | -21,3 % | 35,0 % | -0,65 | -30,4 % | 23,5 % | 4,4 |
| `momentum_defi` | -24,4 % | 64,3 % | -0,20 | -51,0 % | 48,5 % | 4,7 |

**Aucun Sharpe n'est significatif.** Il faudrait dépasser 2,15 en valeur absolue (voir les limites). Les
écarts ci-dessous décrivent cette période, ils ne prouvent pas qu'une stratégie est meilleure.

**Le poids maximal diversifie sans réduire le risque.** Le nombre effectif d'actifs passe de 1,8 à 4,7,
mais la volatilité et le drawdown augmentent, et le rendement baisse. Le poids retiré au bitcoin va surtout
à l'ethereum, plus volatil que lui : 12,9 % sans plafond, 30 % avec, au 01/11/2026.

**L'indice Layer 1 est presque l'indice de marché.** Les sept premiers actifs sont les mêmes au dernier
rebalancement. Changer de thème ne diversifie donc pas toujours.

**La performance de l'indice IA vient d'un seul actif.** Sans NEAR, il passe de +14,6 % à -23,8 %, à peu
près comme le bitcoin. C'est le seul des 16 actifs détenus dont le retrait rend le rendement négatif. NEAR
atteint 41 % du portefeuille le 30/09/2026 malgré le plafond de 25 % : le plafond porte sur les poids
cibles, et les poids effectifs dérivent ensuite avec les prix jusqu'au rebalancement suivant.

**Le momentum dépend de ses paramètres.** Rendement total selon la fenêtre et le nombre d'actifs :

| Fenêtre | 3 actifs | 5 actifs | 10 actifs |
|---|---|---|---|
| 30 jours | 13,2 % | 6,5 % | -7,2 % |
| 60 jours | -17,6 % | -34,9 % | -30,9 % |
| 90 jours | -13,7 % | -3,8 % | -18,9 % |

Deux couples sur neuf gagnent de l'argent, et 48 points séparent le meilleur du moins bon. Ce tableau ne
sert pas à choisir le meilleur : retenu après coup, il serait surajusté. Le résultat tient aussi à peu
d'actifs : sans Zcash, notre scénario passe de -3,8 % à -25,2 %.

**Décider avec la clôture de la veille change peu les indices, davantage les signaux de prix.** Avec
`signal_lag` à 1, à prix d'exécution identique, les six scénarios suivants ne bougent pas : bitcoin,
marché (avec et sans plafond), DeFi (les deux) et Layer 1. Les autres changent :

| Scénario | Clôture du jour | Clôture de la veille |
|---|---|---|
| `indice_ia` | 14,6 % | 10,2 % |
| `momentum` | -3,8 % | -6,1 % |
| `faible_volatilite` | -21,3 % | -21,4 % |
| `momentum_defi` | -24,4 % | -17,5 % |

L'écart va dans les deux sens, donc notre convention ne flatte pas toujours le résultat, mais elle compte.
Pour l'indice IA, il vient d'un seul actif : KITE a tout juste ses 90 jours d'historique le 01/02/2026, et
il lui en manque un si l'on s'arrête la veille.

**Un classement par market cap dépend de la qualité des données.** Entre le 25 et le 26/05/2026, la market
cap de DeXe sur CoinGecko passe de 111 à 813 millions de dollars alors que son prix baisse. L'actif entre
donc dans l'indice DeFi en juin, puis perd 83 % le 21/07/2026. Sans lui, `momentum_defi` ferait -14,5 % au
lieu de -24,4 %. Nous le gardons : le retirer parce que l'on connaît la suite serait un biais
d'anticipation.

Les tests « sans un actif » sont dans `results/sensibilite_exclusions.csv`.

## Ajouter une brique

Une nouvelle brique est une nouvelle classe. Par exemple, dans `signals.py` :

```python
class RiskAdjustedMomentum(Signal, name="risk_adjusted_momentum"):
    """Performance divisée par la volatilité."""

    lookback = PositiveInt(minimum=2)

    def __init__(self, top_n: int, lookback: int = 90) -> None:
        super().__init__(top_n)
        self.lookback = lookback

    def score(self, data, coins):
        prices = data.prices[coins]
        performance = prices.iloc[-1] / prices.iloc[-1 - self.lookback] - 1
        return performance / data.volatility(coins, self.lookback)
```

Elle s'utilise aussitôt dans la configuration : `{"name": "risk_adjusted_momentum", "top_n": 5}`.

## Architecture

```
config (dict)
   |
run_backtest ---> BacktestConfig : vérifie la configuration
   |
   |------------> DataSource : CsvSource ou ApiSource ---> MarketData (prix, market caps)
   |------------> Strategy : Signal(s) -> Weighting -> Constraint(s)
   |
Backtester : boucle jour par jour, rebalancements
   |
BacktestResult : track record, poids, frais, métriques, export CSV
```

| Fichier | Contenu |
|---|---|
| `engine.py` | le moteur et le point d'entrée `run_backtest` |
| `config.py` | la configuration et ses contrôles |
| `data.py` | `MarketData`, l'interface `DataSource`, la source CSV |
| `api.py` | la source Binance et CoinGecko, le décorateur `@retry` |
| `signals.py`, `weightings.py`, `constraints.py` | les briques |
| `strategy.py` | l'assemblage des briques |
| `brick.py` | le registre qui relie un nom de la config à une classe |
| `validators.py` | les descripteurs qui vérifient les paramètres des briques |
| `result.py`, `exceptions.py` | le résultat et les métriques, les erreurs du package |

## Choix de conception

**Une stratégie est composée de briques, elle n'est pas une sous-classe.** Avec une classe par famille
(`IndiceMarche`, `IndiceThematique`...), chaque combinaison demanderait encore une classe. Ici, une
stratégie *a* des signaux, une pondération et des contraintes : les trois familles ne sont que trois
configurations.

**Les briques s'inscrivent toutes seules.** `Brick.__init_subclass__` range chaque classe dans le registre
de sa famille, et `Brick.create` fabrique l'objet à partir de la configuration. Ajouter une brique ne touche
donc ni le moteur ni la fabrique, et il n'y a pas de `if/elif` à compléter.

**La stratégie ne peut pas voir le futur.** Avant chaque rebalancement, le moteur coupe les données à la
date de décision (`MarketData.until`), donc aucune brique ne peut utiliser une observation postérieure. Un
test multiplie par trois les prix futurs et vérifie que le passé ne bouge pas. Le prix d'exécution et la
composition des univers restent des hypothèses, décrites dans les limites.

**Market cap au-delà de 365 jours : on refuse.** Le package lève `MarketCapWindowError` avant de télécharger
le moindre historique. Avec une solution de repli (équipondérer, par exemple), le résultat s'appellerait
« indice pondéré par la capitalisation » sans en être un. Les stratégies qui n'utilisent pas la market cap
ne sont pas concernées (`needs_market_cap`).

**Une seule règle d'entrée dans l'univers.** Un actif est éligible s'il a un prix chaque jour depuis
`min_history` jours, et une market cap connue si la stratégie s'en sert. La règle est écrite une fois
(`MarketData.eligible_coins`) et le moteur l'applique à toutes les stratégies.

**La source API utilise la source CSV.** `ApiSource` télécharge ce qui manque, l'enregistre, puis relit les
CSV avec `CsvSource`. Les deux sources renvoient donc la même chose et un téléchargement interrompu reprend
où il s'était arrêté. C'est une composition et non un héritage : `ApiSource` *se sert* de fichiers CSV, elle
n'en *est* pas un.

**Décision et exécution à la clôture du jour de rebalancement.** Les nouveaux poids comptent à partir du
rendement du lendemain. La market cap CoinGecko d'un jour est relevée à 00:00 UTC, donc elle est connue avant
cette clôture. Entre deux rebalancements, le portefeuille garde des quantités fixes, donc ses poids
effectifs dérivent. Les frais valent `fees_bps / 10 000 x somme des |poids cible - poids effectif| x valeur` ;
l'allocation initiale n'en paie pas, pour que le track record démarre à 100.

**Le Sharpe utilise la moyenne arithmétique des rendements.** C'est la définition usuelle, et celle qui va
avec l'erreur type donnée dans les limites. Une stratégie très volatile peut donc perdre de l'argent avec un
Sharpe positif : +50 % puis -40 % donnent une moyenne de +5 %, mais une perte de 10 %. Il faut toujours le
lire avec le rendement total.

Plus brièvement :

- Une brique n'écrit que ce qui lui est propre : `score` pour un signal, `raw_weights` pour une pondération.
- Si un actif détenu n'a pas de prix un jour, le backtest s'arrête (`MissingDataError`) : on n'invente pas un
  prix auquel vendre.
- `PositiveInt` et `Fraction` sont des descripteurs : la même vérification sert à toutes les briques. Sans
  elle, `lookback=0` donnerait un résultat faux sans erreur.
- `@retry` ne relance qu'après une erreur 429, car attendre ne corrige pas un mauvais identifiant.
- Toutes les erreurs du package héritent de `BacktestError`, que `main.py` intercepte.

## Limites

- Les frais sont les mêmes pour tous les actifs, sans slippage ni impact de marché. Les stratégies qui
  tournent beaucoup, surtout sur de petites capitalisations, restent donc un peu flattées.
- On suppose pouvoir négocier au prix de clôture qui a servi à décider. `signal_lag` à 1 lève cette
  hypothèse, et les résultats montrent ce qu'elle change.
- Biais du survivant : la composition des thèmes et notre liste de grandes cryptos sont celles
  d'aujourd'hui, et les actifs retirés de Binance n'y figurent plus. Seuls les classements sont
  historiques.
- Les prix sont en USDT et les market caps en dollars : on suppose 1 USDT = 1 USD.
- Un actif détenu qui cesse de coter arrête le backtest. L'écarter avec `exclude` permet de continuer, mais
  renforce le biais du survivant. Nos données n'ont aucun trou de prix sur la période.
- Dix mois de données ne suffisent pas pour conclure : l'erreur type d'un Sharpe annualisé vaut environ
  racine(365 / nombre de rendements), soit 1,10 pour 302 rendements. Un Sharpe inférieur à 2,15 en
  valeur absolue n'est donc pas significativement différent de zéro au seuil de 5 %.
- Un Sharpe négatif ne permet pas de classer des stratégies : à perte égale, la plus volatile paraît
  meilleure.

## Tests

```powershell
pip install -r requirements-dev.txt
pytest
```

83 tests, sans réseau : Binance et CoinGecko y sont remplacés par de faux clients. `test_fees.py` refait
le calcul du moteur d'une autre façon, avec les poids et les rendements au lieu des quantités, et vérifie
que les deux coïncident aux quatre fréquences.
