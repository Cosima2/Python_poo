"""Source de données en direct : Binance pour les prix, CoinGecko pour le reste."""
import logging
import os
import time
from functools import wraps

import pandas as pd
import requests
from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from pycoingecko import CoinGeckoAPI

from crypto_backtest.data import CsvSource, DataSource
from crypto_backtest.exceptions import ApiError, MarketCapWindowError, MissingDataError, RateLimitError

logger = logging.getLogger(__name__)


def retry(times: int, delay: float, exceptions: tuple):
    """Relance la fonction si elle échoue, en doublant l'attente à chaque essai."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, times + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    if attempt == times:
                        raise
                    wait = delay * 2 ** (attempt - 1)
                    logger.warning("%s, nouvel essai dans %d s", exc, wait)
                    time.sleep(wait)
        return wrapper
    return decorator


class ApiSource(DataSource, name="api"):
    """Télécharge ce qui manque, l'enregistre en CSV, puis relit les CSV.

    Les deux sources renvoient donc exactement la même chose, et on n'appelle pas
    deux fois CoinGecko pour la même donnée. Pour repartir de zéro : vider data/.
    """

    QUOTE = "USDT"
    MARKET_CAP_DAYS = 365  # limite du plan gratuit CoinGecko

    def __init__(self, folder: str = "data") -> None:
        self.csv = CsvSource(folder)
        self.coingecko = CoinGeckoAPI(demo_api_key=os.getenv("COINGECKO_API_KEY", ""))
        self.binance = Client(ping=False)

    def get_theme_coins(self, theme: str) -> list[str]:
        if theme not in self.csv.read("themes"):
            self._download_theme(theme)
        return self.csv.get_theme_coins(theme)

    def get_prices(self, coins: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        if end >= self._today():
            raise MissingDataError("la bougie du jour n'est pas clôturée : la date de fin doit être passée")
        to_download = self.csv.missing_coins("prices", coins, end)
        if to_download:
            self._download_prices(to_download)
        return self.csv.get_prices(coins, start, end)

    def get_market_caps(self, coins: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        to_download = self.csv.missing_coins("market_caps", coins, end)
        first_day = self._today() - pd.Timedelta(days=self.MARKET_CAP_DAYS)
        if to_download and start < first_day:
            raise MarketCapWindowError(start, first_day)

        for i, coin in enumerate(to_download, start=1):
            logger.info("market cap %d/%d : %s", i, len(to_download), coin)
            chart = self._call(self.coingecko.get_coin_market_chart_by_id, coin, "usd", self.MARKET_CAP_DAYS)
            caps = pd.DataFrame(chart["market_caps"], columns=["date", coin])
            caps["date"] = pd.to_datetime(caps["date"], unit="ms").dt.normalize()
            caps = caps.drop_duplicates("date").set_index("date").astype(float)
            # CoinGecko met 0 quand il ne connaît pas la market cap
            self._save("market_caps", caps.where(caps > 0))
        return self.csv.get_market_caps(coins, start, end)

    def _download_prices(self, coins: list[str]) -> None:
        """Enregistre tout l'historique de cotation, quelle que soit la période du backtest.

        Une case vide de prices.csv veut donc toujours dire "pas coté", jamais "pas téléchargé".
        """
        pairs = self._get_pairs()
        unknown = [coin for coin in coins if coin not in pairs]
        if unknown:
            raise MissingDataError(f"pas de paire {self.QUOTE} sur Binance pour {', '.join(unknown)}")

        logger.info("prix Binance de %d actifs", len(coins))
        closes = {}
        for coin in coins:
            klines = self._call(
                self.binance.get_historical_klines, pairs[coin], Client.KLINE_INTERVAL_1DAY, "1 Jan, 2017"
            )
            days = pd.to_datetime([kline[0] for kline in klines], unit="ms")
            closes[coin] = pd.Series([float(kline[4]) for kline in klines], index=days)
        prices = pd.DataFrame(closes)
        self._save("prices", prices[prices.index < self._today()])  # sans la bougie en cours

    def _download_theme(self, theme: str) -> None:
        """Enregistre les membres du thème cotés sur Binance.

        Leur market cap actuelle ne sert jamais à classer (biais d'anticipation). On écarte
        seulement ceux dont CoinGecko ne connaît pas la market cap : on ne saurait pas les classer.
        """
        categories = self._call(self.coingecko.get_coins_categories_list)
        themes = [category["category_id"] for category in categories]
        if theme not in themes:
            similar = ", ".join([t for t in themes if theme in t][:5]) or "aucun"
            raise MissingDataError(f"thème CoinGecko inconnu : {theme!r} (proches : {similar})")

        pairs = self._get_pairs()
        coins, page = [], 1
        while True:
            rows = self._call(
                self.coingecko.get_coins_markets, "usd", category=theme, per_page=250, page=page
            )
            if not rows:
                break
            coins += [row["id"] for row in rows if row["id"] in pairs and row["market_cap"]]
            page += 1
        self._save("themes", pd.DataFrame({theme: 1}, index=pd.Index(coins, name="coin")))

    def _get_pairs(self) -> dict[str, str]:
        """Correspondance id CoinGecko -> paire Binance (bitcoin -> BTCUSDT), téléchargée une fois."""
        stored = self.csv.read("pairs")
        if not stored.empty:
            return stored["pair"].to_dict()

        logger.info("téléchargement des paires Binance (une seule fois)")
        pairs, page = {}, 1
        while True:
            # order="base_target" : tri conseillé par la doc CoinGecko pour une pagination stable
            tickers = self._call(
                self.coingecko.get_exchanges_tickers_by_id, "binance", page=page, order="base_target"
            )["tickers"]
            if not tickers:
                break
            for ticker in tickers:
                active = ticker.get("coin_id") and not ticker.get("is_stale")
                if active and ticker["target"] == self.QUOTE:
                    pairs[ticker["coin_id"]] = ticker["base"] + ticker["target"]
            page += 1
        self._save("pairs", pd.DataFrame({"pair": pairs}).rename_axis("coin"))
        return pairs

    def _save(self, name: str, table: pd.DataFrame) -> None:
        """Enregistre une table et note le jour du téléchargement dans extraction.csv."""
        self.csv.save(name, table)
        today = pd.DataFrame({"date": f"{self._today():%Y-%m-%d}"}, index=pd.Index([name], name="file"))
        self.csv.save("extraction", today)

    # la limite CoinGecko est par minute, donc on attend au moins une minute
    @retry(times=4, delay=60, exceptions=(RateLimitError,))
    def _call(self, function, *args, **kwargs):
        """Tous les appels API passent ici : on traduit les erreurs des deux librairies."""
        try:
            return function(*args, **kwargs)
        except (ValueError, requests.RequestException, BinanceAPIException, BinanceRequestException) as exc:
            if "429" in str(exc):
                raise RateLimitError("limite d'appels CoinGecko atteinte") from exc
            raise ApiError(f"{function.__name__}{args} : {exc}") from exc

    @staticmethod
    def _today() -> pd.Timestamp:
        """Date du jour en UTC, comme les bougies Binance."""
        return pd.Timestamp.now("UTC").tz_localize(None).normalize()
