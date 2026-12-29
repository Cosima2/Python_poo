"""Base des briques que l'on choisit par leur nom dans la configuration."""
from abc import ABC
from typing import Self

from crypto_backtest.exceptions import ConfigError, RegistryError


class Brick(ABC):
    """Une brique s'inscrit toute seule dans le registre de sa famille.

    Exemple : class Momentum(Signal, name="momentum") devient utilisable dans la
    config avec {"name": "momentum", "top_n": 5}, sans rien changer ailleurs.
    """

    registry: dict[str, type]  # un dictionnaire par famille (Signal, Weighting...)

    def __init_subclass__(cls, name: str | None = None, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        if name is None:
            return
        if name in cls.registry:
            raise RegistryError(f"le nom {name!r} est déjà pris par {cls.registry[name].__name__}")
        cls.registry[name] = cls

    @classmethod
    def create(cls, spec: str | dict) -> Self:
        """Crée la brique décrite dans la config : "equal" ou {"name": ..., paramètres}."""
        if not isinstance(spec, (str, dict)):
            raise ConfigError(f"{cls.__name__} : un nom ou un dictionnaire attendu, reçu {spec!r}")
        params = {"name": spec} if isinstance(spec, str) else dict(spec)
        name = params.pop("name", None)
        if not isinstance(name, str) or name not in cls.registry:
            choices = ", ".join(cls.registry)
            raise ConfigError(f"{cls.__name__} inconnu : {name!r} (choix possibles : {choices})")
        try:
            return cls.registry[name](**params)
        except TypeError as exc:
            raise ConfigError(f"paramètres invalides pour {name!r} : {exc}") from exc
