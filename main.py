"""Lance les scénarios de scenarios.py et enregistre les résultats dans results/.
  
      python main.py                         tous les scénarios, à partir des CSV de data/
    python main.py momentum indice_defi    seulement certains scénarios
    python main.py --api                   télécharge d'abord les données qui manquent
"""
import argparse
import logging
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from crypto_backtest import BacktestError, BacktestResult, run_backtest
from scenarios import GRAPHIQUES, SCENARIOS

REFERENCE = "reference_bitcoin"
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"]

