"""Tests des sources de données. Les deux API sont remplacées par de faux clients."""
import pandas as pd
import pytest

from crypto_backtest import ApiSource, CsvSource
from crypto_backtest.exceptions import ApiError, MarketCapWindowError, MissingDataError, RateLimitError

TODAY = pd.Timestamp("2024-07-01")
START, END = pd.Timestamp("2024-06-01"), pd.Timestamp("2024-06-30")


def to_ms(date: pd.Timestamp) -> int:
    return int(date.timestamp() * 1000)


class FakeCoinGecko:
    """Répond comme pycoingecko. `errors` contient les erreurs à lever aux prochains appels."""

    def __init__(self):
        self.calls = []
        self.errors = []

    def _record(self, name):
        self.calls.append(name)
        if self.errors:
            raise self.errors.pop(0)

    def get_exchanges_tickers_by_id(self, exchange, page, order):
        self._record("tickers")
        pages = {
            1: [{"base": "BTC", "target": "EUR", "coin_id": "bitcoin"},
                {"base": "BTC", "target": "USDT", "coin_id": "bitcoin"}],
            2: [{"base": "UNI", "target": "USDT", "coin_id": "uniswap"},
                {"base": "NEW", "target": "USDT", "coin_id": "sans-market-cap"},
                {"base": "OLD", "target": "USDT", "coin_id": "plus-cote", "is_stale": True}],
        }
        return {"tickers": pages.get(page, [])}

    def get_coins_categories_list(self):
        self._record("categories")
        return [{"category_id": "decentralized-finance-defi", "name": "DeFi"}]

    def get_coins_markets(self, currency, category, per_page, page):
        self._record("markets")
        members = [("uniswap", 5e9), ("pas-sur-binance", 2e9), ("plus-cote", 1e9), ("sans-market-cap", None)]
        return [{"id": coin, "market_cap": cap} for coin, cap in members] if page == 1 else []

    def get_coin_market_chart_by_id(self, coin, currency, days):
        self._record(f"market_chart {coin}")
        points = [[to_ms(day), 1000.0] for day in pd.date_range(end=TODAY, periods=days)]
        points[-15][1] = 0.0  # un jour sans market cap
        return {"market_caps": points + [[to_ms(TODAY + pd.Timedelta(hours=9)), 5000.0]]}


class FakeBinance:
    """BTC coté depuis 2023, UNI depuis le 15 juin 2024. La dernière bougie est celle du jour."""

    FIRST_DAY = {"BTCUSDT": "2023-01-01", "UNIUSDT": "2024-06-15"}

    def __init__(self):
        self.calls = []

    def get_historical_klines(self, symbol, interval, start_str):
        self.calls.append(symbol)
        days = pd.date_range(self.FIRST_DAY[symbol], TODAY)
        return [[to_ms(day), "1", "1", "1", str(day.day), "0"] for day in days]


@pytest.fixture
def api(tmp_path, monkeypatch) -> ApiSource:
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(ApiSource, "_today", staticmethod(lambda: TODAY))
    source = ApiSource(tmp_path)
    source.coingecko, source.binance = FakeCoinGecko(), FakeBinance()
    return source


def test_missing_csv_raises_package_exception(tmp_path):
    with pytest.raises(MissingDataError, match="bitcoin"):
        CsvSource(tmp_path).get_prices(["bitcoin"], START, END)


def test_csv_that_stops_too_early_is_refused(source):
    with pytest.raises(MissingDataError, match="fast"):
        source.get_prices(["fast"], START, pd.Timestamp("2025-01-31"))


def test_both_sources_return_the_same_data(api):
    coins = ["bitcoin", "uniswap"]
    csv = CsvSource(api.csv.folder)
    prices = api.get_prices(coins, START, END)
    caps = api.get_market_caps(coins, START, END)
    assert prices["bitcoin"].tolist() == list(range(1, 31))
    assert prices["uniswap"].first_valid_index() == pd.Timestamp("2024-06-15")
    assert (caps == 1000).all().all()  # le jour sans market cap est comblé
    pd.testing.assert_frame_equal(prices, csv.get_prices(coins, START, END))
    pd.testing.assert_frame_equal(caps, csv.get_market_caps(coins, START, END))


def test_theme_keeps_only_active_coins_with_a_market_cap(api):
    assert api.get_theme_coins("decentralized-finance-defi") == ["uniswap"]
    with pytest.raises(MissingDataError, match="decentralized-finance-defi"):
        api.get_theme_coins("defi")


def test_nothing_is_downloaded_twice(api):
    for coins in (["bitcoin"], ["bitcoin", "uniswap"]):
        api.get_prices(coins, START, END)
        api.get_market_caps(coins, START, END)
    assert api.binance.calls == ["BTCUSDT", "UNIUSDT"]
    assert api.coingecko.calls.count("market_chart bitcoin") == 1


def test_full_price_history_is_saved_without_the_unfinished_candle(api):
    api.get_prices(["bitcoin"], START, END)
    saved = api.csv.read("prices")["bitcoin"]
    assert (saved.index[0], saved.index[-1]) == (pd.Timestamp("2023-01-01"), END)


def test_extraction_date_is_saved(api):
    api.get_prices(["bitcoin"], START, END)
    api.get_market_caps(["bitcoin"], START, END)
    extraction = api.csv.read("extraction")["date"]
    assert extraction.to_dict() == {"market_caps": "2024-07-01", "pairs": "2024-07-01", "prices": "2024-07-01"}


def test_market_cap_older_than_365_days_is_refused_without_calling_the_api(api):
    with pytest.raises(MarketCapWindowError):
        api.get_market_caps(["bitcoin"], pd.Timestamp("2023-01-01"), END)
    assert api.coingecko.calls == []


def test_rate_limit_is_retried(api):
    api.coingecko.errors = [ValueError({"status": {"error_code": 429}})] * 2
    assert not api.get_market_caps(["bitcoin"], START, END).empty
    assert len(api.coingecko.calls) == 3


def test_rate_limit_gives_up_after_four_attempts(api):
    api.coingecko.errors = [ValueError({"status": {"error_code": 429}})] * 10
    with pytest.raises(RateLimitError):
        api.get_market_caps(["bitcoin"], START, END)
    assert len(api.coingecko.calls) == 4


def test_other_api_errors_are_translated_and_not_retried(api):
    api.coingecko.errors = [ValueError({"error": "coin not found"})]
    with pytest.raises(ApiError, match="coin not found") as excinfo:
        api.get_market_caps(["btc"], START, END)
    assert isinstance(excinfo.value.__cause__, ValueError)
    assert len(api.coingecko.calls) == 1


def test_coin_without_binance_pair_is_refused(api):
    with pytest.raises(MissingDataError, match="monero"):
        api.get_prices(["bitcoin", "monero"], START, END)


def test_unfinished_candle_is_refused(api):
    with pytest.raises(MissingDataError, match="clôturée"):
        api.get_prices(["bitcoin"], START, TODAY)
