"""Two open trades must not share a currency."""
from typing import Iterable, Tuple


def currencies(symbol: str) -> set:
    return {symbol[:3], symbol[3:6]}


def free_pairs(pairs: Iterable[str], open_symbols: Iterable[str]) -> Tuple[str, ...]:
    used = set()
    for symbol in open_symbols:
        used |= currencies(symbol)
    return tuple(p for p in pairs if not currencies(p) & used)