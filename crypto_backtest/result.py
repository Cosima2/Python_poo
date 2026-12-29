"""Résultat d'un backtest : track record, poids et métriques."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from crypto_backtest.config import BacktestConfig

DAYS_PER_YEAR = 365  # les cryptos cotent tous les jours


def compute_metrics(track_record: pd.Series, risk_free_rate: float = 0.0) -> dict[str, float]:
    """Métriques de performance calculées sur la valeur quotidienne du portefeuille."""
    returns = track_record.pct_change().dropna()
    total_return = track_record.iloc[-1] / track_record.iloc[0] - 1
    annual_return = (1 + total_return) ** (DAYS_PER_YEAR / len(returns)) - 1
    annual_volatility = returns.std() * DAYS_PER_YEAR ** 0.5
    # le Sharpe utilise la moyenne arithmétique des rendements, pas le rendement composé
    average_return = returns.mean() * DAYS_PER_YEAR
    if annual_volatility > 0:
        sharpe_ratio = (average_return - risk_free_rate) / annual_volatility
    else:
        sharpe_ratio = float("nan")  # valeur constante : le ratio n'est pas défini
    return {
        "total_return": total_return,
        "annual_return": annual_return,
        "annual_volatility": annual_volatility,
        "sharpe_ratio": sharpe_ratio,
        "max_drawdown": (track_record / track_record.cummax() - 1).min(),
    }


def compute_portfolio_metrics(effective_weights: pd.DataFrame, trades: pd.DataFrame) -> dict[str, float]:
    """Métriques sur la composition : rotation, frais et concentration."""
    # 1 / somme des poids au carré : 10 actifs équipondérés donnent 10, un seul actif donne 1
    effective_assets = 1 / (effective_weights ** 2).sum(axis=1)
    return {
        "average_turnover": trades["turnover"].mean() if len(trades) > 0 else 0.0,
        "total_fees": trades["fees"].sum(),
        "effective_assets": effective_assets.mean(),
    }


@dataclass(frozen=True, eq=False)
class BacktestResult:
    """Ce que renvoie run_backtest."""

    config: BacktestConfig
    track_record: pd.Series
    target_weights: pd.DataFrame  # une ligne par rebalancement
    effective_weights: pd.DataFrame  # une ligne par jour
    trades: pd.DataFrame  # turnover et frais, une ligne par rebalancement après le premier
    metrics: dict[str, float]

    def to_csv(self, folder: str | Path) -> None:
        """Écrit toutes les sorties dans un dossier, avec la configuration qui les a produites."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        config = json.dumps(asdict(self.config), default=str, indent=2, ensure_ascii=False)
        (folder / "config.json").write_text(config, encoding="utf-8")
        self.track_record.to_csv(folder / "track_record.csv", index_label="date")
        self.target_weights.to_csv(folder / "target_weights.csv", index_label="date")
        self.effective_weights.to_csv(folder / "effective_weights.csv", index_label="date")
        self.trades.to_csv(folder / "trades.csv", index_label="date")
        pd.Series(self.metrics, name="value").to_csv(folder / "metrics.csv", index_label="metric")

    def __str__(self) -> str:
        track, m = self.track_record, self.metrics
        last = self.target_weights.iloc[-1]
        last = last[last > 0].sort_values(ascending=False)
        composition = ", ".join(f"{coin} {weight:.1%}" for coin, weight in last.items())
        return "\n".join([
            f"Du {track.index[0]:%d/%m/%Y} au {track.index[-1]:%d/%m/%Y}, "
            f"{len(self.target_weights)} rebalancements",
            f"  Valeur finale         {track.iloc[-1]:10.2f}  (départ {track.iloc[0]:.0f})",
            f"  Rendement total       {m['total_return']:10.2%}",
            f"  Rendement annualisé   {m['annual_return']:10.2%}",
            f"  Volatilité annualisée {m['annual_volatility']:10.2%}",
            f"  Ratio de Sharpe       {m['sharpe_ratio']:10.2f}",
            f"  Max drawdown          {m['max_drawdown']:10.2%}",
            f"  Turnover moyen        {m['average_turnover']:10.2%}  par rebalancement",
            f"  Frais payés           {m['total_fees']:10.2f}",
            f"  Nombre effectif       {m['effective_assets']:10.1f}  actifs en moyenne",
            f"  Derniers poids cibles ({last.name:%d/%m/%Y}) : {composition}",
        ])

    __repr__ = __str__  # même affichage dans un notebook
