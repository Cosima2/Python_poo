"""Tests de sensibilité : nos conclusions tiennent-elles quand on change une hypothèse ?

    python sensibilite.py                  à partir des CSV de data/, environ une minute

1. Le momentum avec d'autres fenêtres et d'autres nombres d'actifs.
2. Tous les scénarios avec un signal calculé sur les prix de la veille.
3. Trois scénarios rejoués sans chacun des actifs qu'ils ont détenus.
"""
import os
import sys
from pathlib import Path

import pandas as pd

from crypto_backtest import BacktestError, run_backtest
from scenarios import SCENARIOS

LOOKBACKS = [30, 60, 90]  # en jours, 90 au plus à cause de min_history
TOP_N = [3, 5, 10]
SCENARIOS_WITHOUT_ONE_COIN = ["indice_ia", "momentum", "momentum_defi"]


def momentum_parameters() -> pd.DataFrame:
    """Le but est de voir si le résultat tient, pas de garder le meilleur couple."""
    rows = []
    for lookback in LOOKBACKS:
        for top_n in TOP_N:
            strategy = {
                "selection": [{"name": "momentum", "top_n": top_n, "lookback": lookback}],
                "weighting": "equal",
            }
            result = run_backtest({**SCENARIOS["momentum"], "strategy": strategy})
            rows.append({"lookback": lookback, "top_n": top_n, **result.metrics})
    return pd.DataFrame(rows)


def day_before_signal() -> pd.DataFrame:
    """Décider avec la clôture de la veille au lieu de celle du jour, à prix d'exécution identique."""
    rows = []
    for name, config in SCENARIOS.items():
        same_day = run_backtest(config).metrics["total_return"]
        day_before = run_backtest({**config, "signal_lag": 1}).metrics["total_return"]
        rows.append({"scenario": name, "same_day": same_day, "day_before": day_before,
                     "difference": day_before - same_day})
    return pd.DataFrame(rows)

def one_coin_excluded() -> pd.DataFrame:
    """Mesure ce que chaque résultat doit à un seul actif. Ce n'est pas une règle d'investissement."""
    rows = []
    for name in SCENARIOS_WITHOUT_ONE_COIN:
        config = SCENARIOS[name]
        reference = run_backtest(config)
        for coin in reference.target_weights.columns:
            excluded = [*config["universe"].get("exclude", []), coin]
            result = run_backtest({**config, "universe": {**config["universe"], "exclude": excluded}})
            total_return = result.metrics["total_return"]
            rows.append({"scenario": name, "excluded": coin, "total_return": total_return,
                         "difference": total_return - reference.metrics["total_return"]})
    return pd.DataFrame(rows).sort_values(["scenario", "difference"])


def main() -> int:
    os.chdir(Path(__file__).parent)  # data/ et results/ sont à côté de ce fichier
    try:
        parameters, lag, exclusions = momentum_parameters(), day_before_signal(), one_coin_excluded()
    except BacktestError as exc:
        print(f"échec : {exc}")
        return 1

    Path("results").mkdir(exist_ok=True)
    parameters.to_csv("results/sensibilite_momentum.csv", index=False)
    lag.to_csv("results/sensibilite_decalage.csv", index=False)
    exclusions.to_csv("results/sensibilite_exclusions.csv", index=False)

    for metric in ["total_return", "sharpe_ratio", "max_drawdown"]:
        print(f"\n=== momentum : {metric} ===")
        print(parameters.pivot(index="lookback", columns="top_n", values=metric).round(3).to_string())
    print("\n=== signal du jour ou de la veille : total_return ===")
    print(lag.round(3).to_string(index=False))
    print("\n=== sans un actif : total_return ===")
    print(exclusions.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())


