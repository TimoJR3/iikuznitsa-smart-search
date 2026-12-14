"""Статистика для маленьких выборок: интервалы для долей, парный тест, размер выборки A/B-теста."""

from __future__ import annotations

from math import ceil, sqrt

from scipy.stats import binomtest, norm


def wilson(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Интервал Уилсона для доли k/n. В отличие от нормального приближения не ломается при 25 из 26."""
    if not 0 <= k <= n or n == 0:
        raise ValueError("нужно 0 <= k <= n и n > 0")
    z = norm.ppf(0.5 + level / 2)
    p = k / n
    centre = p + z * z / (2 * n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    denom = 1 + z * z / n
    return max(0.0, (centre - half) / denom), min(1.0, (centre + half) / denom)


def mcnemar_exact(only_a: int, only_b: int) -> float:
    """Точный двусторонний тест МакНемара по несовпавшим парам.

    Оба поиска отвечали на одни и те же запросы, поэтому сравниваем не две доли,
    а число запросов, где прав только один из них.
    """
    n = only_a + only_b
    return 1.0 if n == 0 else float(binomtest(only_a, n, 0.5).pvalue)


def paired_diff_ci(both: int, only_a: int, only_b: int, neither: int, level: float = 0.95) -> tuple[float, float, float]:
    """Разница парных долей A − B и её интервал (Newcombe 1998, метод 10: Уилсон с поправкой на корреляцию)."""
    n = both + only_a + only_b + neither
    pa, pb = (both + only_a) / n, (both + only_b) / n
    la, ua = wilson(both + only_a, n, level)
    lb, ub = wilson(both + only_b, n, level)
    margins = (both + only_a) * (only_b + neither) * (both + only_b) * (only_a + neither)
    num = both * neither - only_a * only_b
    if margins == 0:
        phi = 0.0
    else:
        phi = (max(num - n / 2, 0) if num > 0 else num) / sqrt(margins)
    diff = pa - pb
    lo = diff - sqrt((pa - la) ** 2 - 2 * phi * (pa - la) * (ub - pb) + (ub - pb) ** 2)
    hi = diff + sqrt((pb - lb) ** 2 - 2 * phi * (pb - lb) * (ua - pa) + (ua - pa) ** 2)
    return diff, lo, hi


def sample_size(p0: float, p1: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Наблюдений на группу, чтобы двусторонний z-тест заметил переход доли с p0 на p1."""
    if p0 == p1:
        raise ValueError("доли совпадают: эффект нулевой")
    za, zb = norm.ppf(1 - alpha / 2), norm.ppf(power)
    pm = (p0 + p1) / 2
    num = za * sqrt(2 * pm * (1 - pm)) + zb * sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    return ceil((num / (p1 - p0)) ** 2)
