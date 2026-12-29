"""Moteur de backtest. Il ne connaît que DataSource et Strategy, jamais les briques concrètes."""
import pandas as pd

from crypto_backtest.config import BacktestConfig
from crypto_backtest.data import DataSource, MarketData
from crypto_backtest.exceptions import ConfigError, MissingDataError, StrategyError
from crypto_backtest.result import BacktestResult, compute_metrics, compute_portfolio_metrics
from crypto_backtest.strategy import Strategy


class Backtester:
    """Applique une stratégie à des données, dans un ordre qui interdit de voir le futur."""

    def __init__(self, config: BacktestConfig, source: DataSource, strategy: Strategy) -> None:
        if strategy.lookback > config.min_history:
            raise ConfigError(
                f"min_history ({config.min_history} jours) doit couvrir la fenêtre "
                f"de la stratégie ({strategy.lookback} jours)"
            )
        self.config = config
        self.source = source
        self.strategy = strategy

    def run(self) -> BacktestResult:
        """Fait vivre le portefeuille jour par jour.

        Décision à la clôture du jour de rebalancement, avec les données connues
        ce jour-là (ou la veille si signal_lag vaut 1), et exécution à cette clôture.
        Les nouveaux poids gagnent ou perdent à partir du lendemain.
        """
        data = self._load_data()
        rebalancing_dates = self.config.rebalancing_dates
        fee_rate = self.config.fees_bps / 10_000

        value = self.config.initial_value
        quantities = pd.Series(dtype=float)
        weights = pd.Series(dtype=float)
        values, targets, effective, trades = {}, {}, {}, {}

        for date in pd.date_range(self.config.start, self.config.end):
            # 1. valorisation : les quantités de la veille aux prix du jour, donc les poids dérivent
            if len(quantities) > 0:
                holdings = quantities * self._closing_prices(data, date, quantities.index)
                value = holdings.sum()
                weights = holdings / value

            # 2. rebalancement : on revient aux poids cibles et on paie les frais
            if date in rebalancing_dates:
                target = self._target_weights(data, date)
                if len(quantities) > 0:  # l'allocation initiale ne paie pas de frais
                    traded = target.sub(weights, fill_value=0).abs().sum()
                    fees = fee_rate * traded * value
                    trades[date] = {"turnover": traded / 2, "fees": fees}
                    value -= fees
                quantities = target * value / self._closing_prices(data, date, target.index)
                targets[date] = target
                weights = target

            values[date] = value
            effective[date] = weights

        track_record = pd.Series(values, name="track_record")
        effective_weights = pd.DataFrame(effective).T.fillna(0.0)
        trades = pd.DataFrame(trades, index=["turnover", "fees"]).T
        return BacktestResult(
            config=self.config,
            track_record=track_record,
            target_weights=pd.DataFrame(targets).T.fillna(0.0),
            effective_weights=effective_weights,
            trades=trades,
            metrics={
                **compute_metrics(track_record, self.config.risk_free_rate),
                **compute_portfolio_metrics(effective_weights, trades),
            },
        )

    @staticmethod
    def _closing_prices(data: MarketData, date: pd.Timestamp, coins: pd.Index) -> pd.Series:
        """Prix de clôture du jour. S'il en manque un, on s'arrête plutôt que de l'inventer."""
        prices = data.prices.loc[date, coins]
        missing = prices.index[prices.isna()].tolist()
        if missing:
            raise MissingDataError(f"pas de prix pour {', '.join(missing)} le {date:%Y-%m-%d}")
        return prices

    def _load_data(self) -> MarketData:
        config, universe = self.config, self.config.universe
        coins = universe["coins"] if "coins" in universe else self.source.get_theme_coins(universe["theme"])
        coins = [coin for coin in dict.fromkeys(coins) if coin not in universe.get("exclude", [])]
        if not coins:
            raise ConfigError("l'univers ne contient aucun actif")

        # market caps d'abord : si la période est refusée, autant le savoir tout de suite
        caps = None
        if self.strategy.needs_market_cap:
            caps = self.source.get_market_caps(coins, config.start, config.end)
        first_day = config.start - pd.Timedelta(days=config.min_history + config.signal_lag)
        return MarketData(self.source.get_prices(coins, first_day, config.end), caps)

    def _target_weights(self, data: MarketData, date: pd.Timestamp) -> pd.Series:
        known_data = data.until(date, self.config.signal_lag)  # la stratégie ne voit jamais le futur
        coins = known_data.eligible_coins(self.config.min_history)
        if not coins:
            raise StrategyError(
                f"aucun actif avec {self.config.min_history} jours d'historique au {date:%Y-%m-%d}"
            )
        return self.strategy.target_weights(known_data, coins)


def run_backtest(config: dict) -> BacktestResult:
    """Point d'entrée unique : un dictionnaire de configuration, un objet résultat."""
    checked_config = BacktestConfig.from_dict(config)
    source = DataSource.create(checked_config.source)
    strategy = Strategy.from_dict(checked_config.strategy)
    return Backtester(checked_config, source, strategy).run()
