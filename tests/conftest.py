"""Données fictives partagées par les tests : aucun appel réseau."""
import numpy as np
import pandas as pd
import pytest

from crypto_backtest import CsvSource


@pytest.fixture
def prices() -> pd.DataFrame:
    """Quatre actifs sur 2024, dont un coté seulement à partir du 1er avril."""
    days = pd.date_range("2024-01-01", "2024-12-31")
    t = np.arange(len(days))
    table = pd.DataFrame({
        "fast": 100 * 1.004 ** t,
        "slow": 100 * 1.001 ** t,
        "noisy": 100 * 1.002 ** t * (1 + 0.05 * (t % 2)),
        "late": 50 * 1.003 ** t,
    }, index=days)
    table.loc[:"2024-03-31", "late"] = np.nan
    return table


@pytest.fixture
def market_caps(prices) -> pd.DataFrame:
    return prices * pd.Series({"fast": 10, "slow": 100, "noisy": 50, "late": 1})


@pytest.fixture
def source(tmp_path, prices, market_caps) -> CsvSource:
    source = CsvSource(tmp_path)
    source.save("prices", prices)
    source.save("market_caps", market_caps)
    return source


@pytest.fixture
def config(source) -> dict:
    return {
        "start": "2024-04-15",
        "end": "2024-12-31",
        "universe": {"coins": ["fast", "slow", "noisy", "late"]},
        "strategy": {"weighting": "equal"},
        "source": {"name": "csv", "folder": source.folder},
        "min_history": 60,
    }
