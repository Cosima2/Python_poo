"""Une stratégie est un assemblage de briques : sélections, pondération, contraintes."""
from dataclasses import dataclass, field

import pandas as pd

from crypto_backtest.constraints import Constraint
from crypto_backtest.data import MarketData
from crypto_backtest.exceptions import ConfigError, StrategyError
from crypto_backtest.signals import Signal
from crypto_backtest.weightings import Weighting


@dataclass
class Strategy:
    """Les signaux filtrent l'univers l'un après l'autre, puis on pondère et on contraint."""

    weighting: Weighting
    signals: list[Signal] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)

    @classmethod
    def from_dict(cls, spec: dict) -> "Strategy":
        allowed = {"selection", "weighting", "constraints"}
        if not isinstance(spec, dict) or "weighting" not in spec or set(spec) - allowed:
            raise ConfigError("la stratégie attend 'weighting' et, au choix, 'selection' et 'constraints'")
        for key in ("selection", "constraints"):
            if not isinstance(spec.get(key, []), list):
                raise ConfigError(f"{key} doit être une liste de briques, reçu {spec[key]!r}")
        return cls(
            weighting=Weighting.create(spec["weighting"]),
            signals=[Signal.create(s) for s in spec.get("selection", [])],
            constraints=[Constraint.create(c) for c in spec.get("constraints", [])],
        )

    @property
    def needs_market_cap(self) -> bool:
        return any(brick.needs_market_cap for brick in [*self.signals, self.weighting])

    @property
    def lookback(self) -> int:
        """Plus longue fenêtre de prix utilisée par une brique."""
        return max(brick.lookback for brick in [*self.signals, self.weighting])

    def target_weights(self, data: MarketData, coins: list[str]) -> pd.Series:
        """Poids cibles calculés avec les seules données reçues."""
        for signal in self.signals:
            coins = signal.select(data, coins)
        weights = self.weighting.weights(data, coins)
        for constraint in self.constraints:
            weights = constraint.apply(weights)

        # garde-fou long-only, valable aussi pour les briques ajoutées plus tard
        if weights.isna().any() or (weights < 0).any() or abs(weights.sum() - 1) > 1e-6:
            raise StrategyError(f"poids invalides (il faut des poids >= 0 de somme 1) : {weights.to_dict()}")
        return weights
