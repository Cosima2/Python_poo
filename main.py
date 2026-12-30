"""Ce fichier main lance les scénarios de scenarios.py et enregistre les résultats dans results/.

    python main.py                         tous les scénarios, à partir des CSV de data/
    python main.py momentum indice_defi    seulement certains scénarios
    python main.py --api                   télécharge d'abord les données qui manquent
"""
import argparse
import logging
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from crypto_backtest import BacktestError, BacktestResult, run_backtest
from scenarios import GRAPHIQUES, SCENARIOS

REFERENCE = "reference_bitcoin"
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"]


def plot_track_records(title: str, names: list[str], results: dict[str, BacktestResult], path: str) -> None:
    """Trace les scénarios d'un graphique, avec le bitcoin en pointillés comme repère."""
    fig, ax = plt.subplots(figsize=(10, 5))
    for name, color in zip(names, COLORS):
        ax.plot(results[name].track_record, label=name, color=color, linewidth=2)
    ax.plot(results[REFERENCE].track_record, label=REFERENCE, color="#666666", linewidth=1.5, linestyle="--")
    ax.set_title(f"{title} (base 100)", loc="left")
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="center left", bbox_to_anchor=(1, 0.5), frameon=False)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Backtests de stratégies crypto")
    parser.add_argument("scenarios", nargs="*", help="scénarios à lancer (tous par défaut)")
    parser.add_argument("--api", action="store_true", help="télécharger les données qui manquent")
    args = parser.parse_args()
    unknown = [name for name in args.scenarios if name not in SCENARIOS]
    if unknown:
        parser.error(f"scénario inconnu : {', '.join(unknown)} (choix : {', '.join(SCENARIOS)})")

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    os.chdir(Path(__file__).parent)  # data/ et results/ sont à côté de ce fichier

    results = {}
    names = args.scenarios or list(SCENARIOS)
    for name in names:
        config = dict(SCENARIOS[name])
        if args.api:
            config["source"] = "api"
        print(f"\n=== {name} ===")
        try:
            results[name] = run_backtest(config)
        except BacktestError as exc:  # un scénario en échec n'arrête pas les autres
            print(f"échec : {exc}")
            continue
        print(results[name])
        results[name].to_csv(f"results/{name}")

    if results:
        summary = pd.DataFrame({name: result.metrics for name, result in results.items()}).T
        print(f"\n=== comparaison ===\n{summary.round(3).to_string()}")
        # un lancement partiel ne doit pas écraser le comparatif et les graphiques complets
        if len(results) == len(SCENARIOS):
            summary.to_csv("results/comparaison.csv", index_label="scenario")
            for file, (title, scenarios) in GRAPHIQUES.items():
                plot_track_records(title, scenarios, results, f"results/{file}.png")
        else:
            print("\ncomparaison.csv et graphiques inchangés : il faut les scénarios au complet")
    return 0 if len(results) == len(names) else 1


if __name__ == "__main__":
    sys.exit(main())
