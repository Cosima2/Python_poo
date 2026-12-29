"""Configuration d'un backtest, construite et vérifiée à partir d'un dictionnaire."""
from dataclasses import dataclass
from math import isfinite

import pandas as pd

from crypto_backtest.exceptions import ConfigError

FREQUENCIES = {"daily": "D", "weekly": "W-MON", "monthly": "MS", "quarterly": "QS"}


def is_number(value) -> bool:
    """Nombre fini : ni texte, ni booléen, ni NaN, ni infini."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def is_integer(value) -> bool:
    """Entier, sans compter True et False qui sont des int pour Python."""
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class BacktestConfig:
    """Paramètres d'un backtest. Une configuration incohérente est refusée dès la création."""

    start: pd.Timestamp
    end: pd.Timestamp
    universe: dict
    strategy: dict
    rebalancing: str = "monthly"
    initial_value: float = 100.0
    fees_bps: float = 0.0
    source: str | dict = "csv"
    min_history: int = 90
    risk_free_rate: float = 0.0
    signal_lag: int = 0

    @classmethod
    def from_dict(cls, config: dict) -> "BacktestConfig":
        try:
            dates = {key: pd.Timestamp(config[key]).floor("D") for key in ("start", "end")}
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigError(f"date absente ou illisible : {exc}") from exc
        try:
            return cls(**{**config, **dates})
        except TypeError as exc:
            raise ConfigError(f"clé inconnue ou manquante : {exc}") from exc

    def __post_init__(self) -> None:
        if self.start.tz is not None or self.end.tz is not None:
            raise ConfigError("les dates se donnent sans fuseau horaire")
        if not self.start < self.end:
            raise ConfigError("la date de début doit précéder la date de fin")
        if self.rebalancing not in FREQUENCIES:
            choices = ", ".join(FREQUENCIES)
            raise ConfigError(f"fréquence inconnue : {self.rebalancing!r} (choix : {choices})")
        if not is_number(self.initial_value) or self.initial_value <= 0:
            raise ConfigError(f"initial_value doit être un nombre > 0, reçu {self.initial_value!r}")
        if not is_number(self.fees_bps) or not 0 <= self.fees_bps <= 1000:
            raise ConfigError(f"fees_bps doit être entre 0 et 1000 points de base, reçu {self.fees_bps!r}")
        if not is_number(self.risk_free_rate):
            raise ConfigError(f"risk_free_rate doit être un nombre (0.03 pour 3 %), reçu {self.risk_free_rate!r}")
        if not is_integer(self.min_history) or self.min_history < 1:
            raise ConfigError(f"min_history doit être un entier >= 1, reçu {self.min_history!r}")
        if not is_integer(self.signal_lag) or self.signal_lag not in (0, 1):
            raise ConfigError(f"signal_lag vaut 0 (clôture du jour) ou 1 (veille), reçu {self.signal_lag!r}")
        self._check_universe()

    def _check_universe(self) -> None:
        if not isinstance(self.universe, dict) or set(self.universe) - {"exclude"} not in ({"coins"}, {"theme"}):
            raise ConfigError("l'univers se définit par 'coins' ou par 'theme' (et 'exclude' au besoin)")
        if not isinstance(self.universe.get("theme", ""), str):
            raise ConfigError(f"theme doit être un texte, reçu {self.universe['theme']!r}")
        for key in ("coins", "exclude"):
            coins = self.universe.get(key, [])
            if not isinstance(coins, list) or not all(isinstance(coin, str) for coin in coins):
                raise ConfigError(f"{key} doit être une liste d'identifiants CoinGecko, reçu {coins!r}")

    @property
    def rebalancing_dates(self) -> pd.DatetimeIndex:
        """Le premier jour, puis chaque début de période."""
        dates = pd.date_range(self.start, self.end, freq=FREQUENCIES[self.rebalancing])
        return dates.union([self.start])
