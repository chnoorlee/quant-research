"""Compare the old timing convention against the documented Dec 2026 structural break.

Only weekdays and public schedule dates are compared. No release time inferred.
"""
from datetime import date, timedelta
import json
from capture12 import HERE


def compare():
    source = json.loads((HERE/'sources.json').read_text())['cftc']
    dates = json.loads((HERE/'archive_audit.json').read_text())['december_dates']
    start = date.fromisoformat(source['semiweekly_start'])
    scheduled = [date(2026,12,d) for d in source['december_2026_planned_days']]
    output = []
    for text in dates:
        day = date.fromisoformat(text)
        old = day.weekday()==1
        proposed = day+timedelta(days=3 if old else 2)
        match = (proposed in scheduled and
                 ((old and proposed<start) or
                  (not old and proposed>=start and day.weekday() in (0,2))))
        output.append(dict(asof=text,old_tuesday_rule=old,
                           planned_release_date=proposed.isoformat() if match else None,
                           actual_release_time=None))
    return dict(observed=output, old_rule_matches=sum(r['old_tuesday_rule'] for r in output),
                calendar_matches=sum(r['planned_release_date'] is not None for r in output),
                actual_times_verified=0, usage='calendar_diagnostic_only')


if __name__=='__main__':
    print(json.dumps(compare(),indent=2))
