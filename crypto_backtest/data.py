"""Données de marché et sources de données (interface commune + fichiers CSV)."""
from abc import abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from crypto_backtest.brick import Brick
from crypto_backtest.exceptions import DataError, MarketCapWindowError, MissingDataError


@dataclass(frozen=True)
class MarketData:
    """Prix de clôture et market caps : une ligne par jour, une colonne par actif."""

    prices: pd.DataFrame
    market_caps: pd.DataFrame | None = None  # None si la stratégie n'en a pas besoin

    def until(self, date: pd.Timestamp, price_lag: int = 0) -> "MarketData":
        """Ce que l'on connaît à cette date : tout ce qui vient après est coupé.

        price_lag=1 retire aussi la clôture du jour. La market cap du jour reste
        connue, car CoinGecko la relève à 00:00 UTC, à la clôture de la veille.
        """
        caps = None if self.market_caps is None else self.market_caps.loc[:date]
        return MarketData(self.prices.loc[:date - pd.Timedelta(days=price_lag)], caps)

    def eligible_coins(self, min_history: int) -> list[str]:
        """Règle d'entrée dans l'univers, la même pour toutes les stratégies.

        Il faut un prix chaque jour depuis min_history jours, et une market cap
        connue à la date si la stratégie s'en sert.
        """
        window = self.prices.tail(min_history + 1)
        eligible = window.notna().all() & (len(window) == min_history + 1)
        if self.market_caps is not None:
            eligible &= self.market_caps.iloc[-1].notna()
        return eligible[eligible].index.tolist()

    def volatility(self, coins: list[str], days: int) -> pd.Series:
        """Écart-type des rendements quotidiens sur les derniers jours."""
        return self.prices[coins].tail(days + 1).pct_change(fill_method=None).std()


class DataSource(Brick):
    """Contrat commun : le moteur ne sait pas d'où viennent les données.

    Les actifs sont désignés par leur identifiant CoinGecko ("bitcoin"), car deux
    cryptos peuvent avoir le même ticker.
    """

    registry = {}

    @abstractmethod
    def get_theme_coins(self, theme: str) -> list[str]:
        """Actifs d'un thème CoinGecko cotés contre USDT sur Binance."""

    @abstractmethod
    def get_prices(self, coins: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        """Prix de clôture quotidiens, vides tant que l'actif n'est pas coté."""

    @abstractmethod
    def get_market_caps(self, coins: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        """Market caps quotidiennes."""


class CsvSource(DataSource, name="csv"):
    """Lit prices.csv, market_caps.csv et themes.csv dans un dossier."""

    DATED_FILES = ("prices", "market_caps")

    def __init__(self, folder: str = "data") -> None:
        self.folder = Path(folder)

    def get_theme_coins(self, theme: str) -> list[str]:
        themes = self.read("themes")
        if theme not in themes:
            raise MissingDataError(f"thème {theme!r} absent de themes.csv (relancer avec la source 'api')")
        return themes[theme].dropna().index.tolist()

    def get_prices(self, coins: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        self._check("prices", coins, end)
        return self.read("prices")[coins].reindex(pd.date_range(start, end))

    def get_market_caps(self, coins: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        self._check("market_caps", coins, end)
        caps = self.read("market_caps")[coins]
        empty = caps.columns[caps.isna().all()]
        if len(empty) > 0:
            raise MissingDataError(f"aucune market cap pour {', '.join(empty)} : à retirer avec 'exclude'")
        first_day = caps.first_valid_index()
        if start < first_day:
            raise MarketCapWindowError(start, first_day)
        # un trou d'une semaine au plus est comblé avec la dernière valeur connue
        return caps.reindex(pd.date_range(first_day, end)).ffill(limit=7).loc[start:]

    def read(self, name: str) -> pd.DataFrame:
        """Contenu d'un fichier, ou un tableau vide s'il n'existe pas encore."""
        path = self.folder / f"{name}.csv"
        if not path.exists():
            return pd.DataFrame()
        try:
            table = pd.read_csv(path, index_col=0, parse_dates=name in self.DATED_FILES)
        except ValueError as exc:  # les erreurs de lecture de pandas en héritent toutes
            raise DataError(f"{name}.csv est vide ou illisible : {exc}") from exc
        if name in self.DATED_FILES:
            self._check_values(name, table)
        return table

    def save(self, name: str, table: pd.DataFrame) -> None:
        """Complète un fichier sans perdre ce qu'il contient déjà."""
        self.folder.mkdir(parents=True, exist_ok=True)
        table.combine_first(self.read(name)).to_csv(self.folder / f"{name}.csv")

    def missing_coins(self, name: str, coins: list[str], end: pd.Timestamp) -> list[str]:
        """Actifs absents du fichier, ou dont les données s'arrêtent avant la fin demandée."""
        table = self.read(name)
        missing = []
        for coin in coins:
            last_day = table[coin].last_valid_index() if coin in table else pd.Timestamp.min
            if last_day is not None and last_day < end:  # None : colonne vide, actif pas encore coté
                missing.append(coin)
        return missing

    @staticmethod
    def _check_values(name: str, table: pd.DataFrame) -> None:
        """Refuse un fichier abîmé. Une case vide est permise, une valeur fausse ne l'est pas."""
        if not isinstance(table.index, pd.DatetimeIndex) or table.index.has_duplicates:
            raise DataError(f"{name}.csv : la première colonne doit contenir des dates, sans doublon")
        numeric = all(pd.api.types.is_numeric_dtype(dtype) for dtype in table.dtypes)
        if not numeric or ((table <= 0) | np.isinf(table)).any().any():
            raise DataError(f"{name}.csv : valeurs nulles, négatives, infinies ou non numériques")

    def _check(self, name: str, coins: list[str], end: pd.Timestamp) -> None:
        missing = self.missing_coins(name, coins, end)
        if missing:
            raise MissingDataError(
                f"{name}.csv : pas de données jusqu'au {end:%Y-%m-%d} pour {', '.join(missing)} "
                "(relancer avec la source 'api', ou retirer ces actifs avec 'exclude')"
            )
