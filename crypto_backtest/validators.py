"""Descripteurs de validation, partagés par toutes les briques.

Exemple :
    class Momentum(Signal, name="momentum"):
        lookback = PositiveInt()

L'affectation self.lookback = lookback vérifie alors la valeur toute seule.
"""
from abc import ABC, abstractmethod

from crypto_backtest.exceptions import ConfigError


class Validator(ABC):
    """Vérifie une valeur avant de la ranger dans l'objet. Une sous-classe n'écrit que validate()."""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance.__dict__[self.name]

    def __set__(self, instance, value) -> None:
        self.validate(value)
        instance.__dict__[self.name] = value

    @abstractmethod
    def validate(self, value) -> None:
        """Lève ConfigError si la valeur est refusée."""


class PositiveInt(Validator):
    """Entier au moins égal à minimum (nombre d'actifs, fenêtre en jours)."""

    def __init__(self, minimum: int = 1) -> None:
        self.minimum = minimum

    def validate(self, value) -> None:
        # True est un int pour Python, d'où le contrôle à part
        if isinstance(value, bool) or not isinstance(value, int) or value < self.minimum:
            raise ConfigError(f"{self.name} doit être un entier >= {self.minimum}, reçu {value!r}")


class Fraction(Validator):
    """Nombre dans ]0, 1] (poids maximal)."""

    def validate(self, value) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= 1:
            raise ConfigError(f"{self.name} doit être dans ]0, 1], reçu {value!r}")
