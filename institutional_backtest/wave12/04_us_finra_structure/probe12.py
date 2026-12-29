"""Synthetic adversarial checks. No prices or live inputs."""
import json
from calendar12 import schedule
from registry12 import window


def probes():
    slot = schedule()[0]
    example = dict(asof=slot['asof'], published='2027-01-06T20:31:00+00:00',
                   received='2027-01-06T20:33:00+00:00', anchored='2027-01-06T20:35:00+00:00',
                   vintage='original')
    cases = dict(report_after_receipt={'published':'2027-01-06T20:34:00+00:00'},
                 anchor_after_close={'anchored':'2027-01-06T21:00:01+00:00'},
                 revision={'vintage':'revision'}, missing_anchor={'anchored':None},
                 preceding_week={'asof':'2026-12-28'},late={'received':'2027-01-06T21:00:01+00:00'})
    return dict(valid_clock=window(slot,example),
                false_accepts=[key for key,change in cases.items() if window(slot,dict(example,**change))])


if __name__=='__main__':
    print(json.dumps(probes(),indent=2))
