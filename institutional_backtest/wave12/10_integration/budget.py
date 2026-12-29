"""Family size and feasibility calculations. No market data or optimization."""
from fractions import Fraction
from math import comb, isfinite

ALPHA = Fraction(1, 20)
PRIOR = 50
SLOTS = 9


def probability(x):
    if type(x) not in (int, float) or not 0 <= x <= 1 or not isfinite(x):
        raise ValueError("invalid probability")
    return Fraction(str(x))


def adjust(ps):
    """Pad absent slots with one. Return exact BH and global Bonferroni."""
    n = max(SLOTS, len(ps))
    ordered = sorted((probability(x) if x is not None else Fraction(1), i)
                     for i, x in enumerate(ps))
    result = [None] * len(ps)
    q = Fraction(1)
    for rank, (p, i) in reversed(list(enumerate(ordered, 1))):
        q = min(q, p * n / rank)
        result[i] = (q, min(Fraction(1), p * (PRIOR + n)))
    return result


def feasibility():
    """Illustrative one-sided fair-sign null, independent blocks, 60% alternative."""
    family = PRIOR + SLOTS
    inverse = family / ALPHA
    # For fixed n find the least stringent critical value meeting strict alpha.
    for n in range(1, 2001):
        tail = 0
        power_num = 0
        for k in range(n, -1, -1):
            ways = comb(n, k)
            if (tail + ways) * inverse >= (1 << n):
                break
            tail += ways
            power_num += ways * 3 ** k * 2 ** (n-k)
        if power_num * 5 >= 4 * 5 ** n:
            return dict(family=family, strict_raw_p_below=str(ALPHA / family),
                        min_plus_one_resamples=int(inverse),
                        min_all_positive_blocks=int(inverse).bit_length(),
                        illustrative_independent_blocks=n, positive_required=k+1,
                        null_tail=tail/(1 << n), power_at_60pct=power_num/5**n)
    raise RuntimeError("power threshold not reached")


if __name__ == "__main__":
    print(feasibility())
