"""Planning illustration only. No empirical alphas or independent samples."""
from statistics import NormalDist
from math import sqrt
import json


def threshold(denominator, annual_vol, months=72):
    if type(denominator) is not int or denominator < 60 or months != 72:
        raise ValueError("respect prior reserve plus current proposal")
    z = NormalDist().inv_cdf(1 - .05/denominator)
    se = annual_vol/sqrt(12*months)
    return dict(denominator=denominator, assumed_annual_vol=annual_vol,
                required_monthly_mean_bp=round(25 + 10000*z*se,2),
                single_series_80pct_power_mean_bp=round(
                    25 + 10000*(z+NormalDist().inv_cdf(.8))*se,2))


if __name__ == "__main__":
    print(json.dumps([threshold(d,v) for d in (60,100) for v in (.10,.20)],indent=2))
