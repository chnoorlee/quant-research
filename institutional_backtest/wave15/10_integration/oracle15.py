"""Offline Gaussian feasibility bounds. No data arguments or economic test."""
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.stats import beta, norm

HERE = Path(__file__).resolve().parent
LOCK = "043b3ea8ce3754ec1c66f9c2fcc565359d37ce59914db8540185f514b8ea9b08"


def checked(path, digest):
    data = path.read_bytes()
    if path.is_symlink() or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(path.name)
    return data


def policy():
    spec = json.loads(checked(HERE / "freeze.json", LOCK))
    base = HERE.parents[1]
    checked(base / "alpha_acceptance_contract.yaml", spec["contract_sha256"])
    old = json.loads(checked(base / "wave14/10_integration/global_ledger.json",
                             spec["prior_ledger_sha256"]))
    if old["total"] != 61 or old["denominator"] != 69 or old["return_access"] is not False:
        raise ValueError("prior")
    return spec


def interval(x, n, tail):
    if type(x) is not int or type(n) is not int or not 0 <= x <= n or n < 1 or not 0 < tail < .5:
        raise ValueError("invalid binomial inputs")
    return (float(beta.ppf(tail, x, n-x+1)) if x else 0.,
            float(beta.isf(tail, x+1, n-x)) if x < n else 1.)


def minimum(effect, z, segments):
    return int(np.ceil(12 * ((z + norm.ppf(.8 ** (1/segments))) / effect)**2))


def experiment(lengths, noise, divisor, spec):
    z = norm.isf(1/divisor)
    rows = []
    tail = .01/120
    def record(label, passed, exact, ceiling=None):
        count = int(passed.sum())
        lo, hi = interval(count, len(noise), tail)
        rows.append(dict(cell=label, hits=count, theoretical=float(exact), lower=lo,
                         upper=hi, covered=bool(lo <= exact <= hi), ceiling=ceiling))
    record("zero", (noise > z).all(axis=1), divisor**-3)
    for i in range(3):
        shifts = np.full(3, 12.)
        shifts[i] = 0.
        record(f"finite_{i}", (noise + shifts > z).all(axis=1),
               norm.cdf(12-z)**2/divisor)
        record(f"limit_{i}", noise[:, i] > z, 1/divisor)
    for effect in spec["annual_effects"]:
        shifts = effect * np.sqrt(np.array(lengths)/12)
        powers = norm.cdf(shifts-z)
        record(f"effect_{effect}", (noise + shifts > z).all(axis=1),
               powers.prod(), float(powers.min()))
    return dict(lengths=lengths, divisor=divisor, cells=rows,
                size_certified=all(r["upper"] < 1/1380 for r in rows[:7]),
                power_certified=rows[8]["lower"] >= .8)


def report():
    spec = policy()
    experiments = []
    for index, lengths in enumerate(spec["lengths"]):
        rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([150069,index])))
        noise = rng.standard_normal((65536,3))
        for divisor in (1380,2760):
            experiments.append(experiment(lengths,noise,divisor,spec))
    covered = all(r["covered"] for e in experiments for r in e["cells"])
    for e in experiments:
        e["qualified_oracle_only"] = covered and e["size_certified"] and e["power_certified"]
    return dict(synthetic_only=True, return_access=False, economic_tests=0,
                rows_per_design=65536, tails=120, covered=covered, plus_one_min_B=1380,
                min_draws_zero_hits=int(np.floor(np.log(.01/120)/np.log1p(-1/1380)))+1,
                minimum_months=[dict(effect=a, divisor=d, necessary=minimum(a,norm.isf(1/d),1),
                                     independent_iut=minimum(a,norm.isf(1/d),3))
                                for d in [1380,2760] for a in spec["annual_effects"]],
                experiments=experiments)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, allow_nan=False))
