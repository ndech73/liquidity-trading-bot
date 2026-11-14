"""
app.breakout_v3
---------------
Trading model implementation for RULES_v3.md (Idea 13: Daily Compression Breakout).
"""

from app.breakout_v3.signals import build_signals
from app.breakout_v3.simulator import simulate_pair
from app.breakout_v3.stats import evaluate_v3

__all__ = ["build_signals", "simulate_pair", "evaluate_v3"]
