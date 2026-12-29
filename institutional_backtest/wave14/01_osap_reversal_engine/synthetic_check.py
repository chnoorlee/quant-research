"""Self-contained synthetic smoke test. No data-file arguments."""
import json
import sys
import numpy as np
import reversal as r


def fixture():
    pool=tuple(f'SYN_{i:02d}' for i in range(23))
    return np.random.default_rng(1401).normal(0,.01,(204,len(pool))),dict(
        pool=pool,columns=pool,months=r.MONTHS,unit='decimal',reserved=1,actual=1)


def main():
    if len(sys.argv)!=1:
        raise SystemExit('No data arguments permitted')
    x,kw=fixture()
    result=r.compute(x,**kw)
    print(json.dumps(dict(synthetic_only=True,synthetic_pool_size=len(kw['pool']),
                          synthetic_preflight=result['structure'],
                          scored_months=[s['n'] for s in result['splits'].values()],
                          observed_returns=False,verified_days=0),indent=2))


if __name__=='__main__':
    main()
