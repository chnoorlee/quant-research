from __future__ import annotations

import itertools

import numpy as np


def benjamini_hochberg_q_values(p_values: list[float]) -> list[float]:
    """Return monotone Benjamini-Hochberg adjusted p-values in input order."""
    values = np.asarray(p_values, dtype=float)
    if values.ndim != 1 or len(values) == 0:
        raise ValueError("p_values must be a non-empty one-dimensional sequence")
    if not np.isfinite(values).all() or ((values < 0.0) | (values > 1.0)).any():
        raise ValueError("p_values must be finite and in [0, 1]")
    order = np.argsort(values)
    ranked = values[order]
    adjusted = ranked * len(values) / np.arange(1, len(values) + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1].clip(0.0, 1.0)
    output = np.empty_like(adjusted)
    output[order] = adjusted
    return output.tolist()


def _sharpe_from_blocks(
    block_sum: np.ndarray,
    block_square_sum: np.ndarray,
    block_count: np.ndarray,
    mask: np.ndarray,
) -> np.ndarray:
    total = block_sum[mask].sum(axis=0)
    square_total = block_square_sum[mask].sum(axis=0)
    count = float(block_count[mask].sum())
    mean = total / count
    variance = np.maximum(square_total / count - mean**2, 1e-18)
    return mean / np.sqrt(variance)


def probability_of_backtest_overfitting(
    returns_matrix: np.ndarray, blocks: int = 10
) -> dict[str, float | int]:
    """Estimate CSCV PBO for a fixed candidate return matrix."""
    matrix = np.asarray(returns_matrix, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] < 2:
        raise ValueError("returns_matrix must contain at least two candidates")
    if not np.isfinite(matrix).all():
        raise ValueError("returns_matrix contains non-finite values")
    if blocks < 4 or blocks % 2:
        raise ValueError("blocks must be an even integer >= 4")
    if matrix.shape[0] < blocks * 10:
        raise ValueError("returns_matrix is too short for requested blocks")

    edges = np.linspace(0, matrix.shape[0], blocks + 1, dtype=int)
    block_sum = np.zeros((blocks, matrix.shape[1]))
    block_square_sum = np.zeros_like(block_sum)
    block_count = np.zeros(blocks)
    for block in range(blocks):
        segment = matrix[edges[block] : edges[block + 1]]
        block_sum[block] = segment.sum(axis=0)
        block_square_sum[block] = (segment**2).sum(axis=0)
        block_count[block] = len(segment)

    logits: list[float] = []
    selected_oos_sharpes: list[float] = []
    selected_is_sharpes: list[float] = []
    half = blocks // 2
    for chosen in itertools.combinations(range(blocks), half):
        mask = np.zeros(blocks, dtype=bool)
        mask[list(chosen)] = True
        in_sample = _sharpe_from_blocks(block_sum, block_square_sum, block_count, mask)
        out_of_sample = _sharpe_from_blocks(block_sum, block_square_sum, block_count, ~mask)
        selected = int(np.argmax(in_sample))
        relative_rank = float(np.sum(out_of_sample <= out_of_sample[selected])) / (
            matrix.shape[1] + 1.0
        )
        relative_rank = np.clip(
            relative_rank,
            1.0 / (matrix.shape[1] + 1.0),
            1.0 - 1.0 / (matrix.shape[1] + 1.0),
        )
        logits.append(float(np.log(relative_rank / (1.0 - relative_rank))))
        selected_is_sharpes.append(float(in_sample[selected]))
        selected_oos_sharpes.append(float(out_of_sample[selected]))

    logit_array = np.asarray(logits)
    is_array = np.asarray(selected_is_sharpes)
    oos_array = np.asarray(selected_oos_sharpes)
    slope = float(np.polyfit(is_array, oos_array, 1)[0]) if is_array.std() > 0 else 0.0
    return {
        "pbo": float((logit_array <= 0.0).mean()),
        "combinations": int(len(logit_array)),
        "blocks": int(blocks),
        "candidate_count": int(matrix.shape[1]),
        "probability_selected_oos_loss": float((oos_array < 0.0).mean()),
        "median_selected_oos_period_sharpe": float(np.median(oos_array)),
        "is_to_oos_slope": slope,
    }
