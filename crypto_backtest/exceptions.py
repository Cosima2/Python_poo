"""Exceptions du package. Intercepter BacktestError suffit pour toutes les attraper."""
import pandas as pd


class BacktestError(Exception):
    """Racine de toutes les erreurs du package."""


class ConfigError(BacktestError, ValueError):
    """Configuration incomplète ou incohérente."""


class RegistryError(BacktestError):
    """Deux briques d'une même famille portent le même nom."""


class StrategyError(BacktestError):
    """La stratégie ne peut pas produire de poids valides."""


class DataError(BacktestError):
    """Problème sur les données de marché."""


class MissingDataError(DataError, LookupError):
    """Donnée demandée mais absente de la source."""


class ApiError(DataError):
    """Erreur renvoyée par Binance ou CoinGecko."""


class RateLimitError(ApiError):
    """Trop d'appels à CoinGecko (code 429)."""


class MarketCapWindowError(DataError):
    """Market cap demandée avant le début de l'historique disponible."""

    def __init__(self, start: pd.Timestamp, available_from: pd.Timestamp) -> None:
        super().__init__(
            f"market cap demandée à partir du {start:%Y-%m-%d}, disponible seulement "
            f"à partir du {available_from:%Y-%m-%d} (CoinGecko gratuit : 365 jours)"
        )
        self.start = start
        self.available_from = available_from
