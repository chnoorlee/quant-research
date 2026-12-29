"""Second implementation of event collapsing, without issuer-level exports."""
import sqlite3


def cross_check(events, primary, exposed):
    db = sqlite3.connect(':memory:')
    try:
        db.execute('CREATE TABLE e(m TEXT, c TEXT, day TEXT, q INT, arm TEXT)')
        db.execute('CREATE TABLE exposed(c TEXT PRIMARY KEY)')
        db.executemany('INSERT INTO exposed VALUES (?)', ((c,) for c in exposed))
        db.executemany('INSERT INTO e VALUES (?,?,?,?,?)',
                       ((m,c,d.isoformat(),(d.month+2)//3,
                         {'0':'control','1':'flagged'}.get(x,'unknown')
                         if m=='W12_02_plan_flag' else x) for m,c,d,x in events))
        db.executescript("""
        CREATE TEMP TABLE daily AS
          SELECT m,c,day,q,CASE WHEN max(arm='unknown') THEN 'unknown'
               WHEN count(distinct arm)>1 THEN 'mixed' ELSE min(arm) END AS arm
          FROM e GROUP BY m,c,day,q;
        CREATE TEMP TABLE initial AS
          SELECT m,c,day,q,arm FROM (
             SELECT *,row_number() OVER (PARTITION BY m,c,q ORDER BY day) AS rn
             FROM daily WHERE arm IN ('flagged','control')
          ) WHERE rn=1;
        CREATE INDEX lookup ON initial(m,c,q);
        """)
        strict = {}
        for m in primary:
            strict[m] = {}
            for q in (2,3):
                ref = primary[m][f'Q{q}']
                counts = dict(db.execute('SELECT arm,count(*) FROM daily WHERE m=? AND q=? GROUP BY arm',(m,q)))
                if counts != dict(ref['unclassified'],**ref['all_classifiable_days']):
                    raise ValueError('daily collapse disagreement')
                for arm in ('flagged','control'):
                    initial, fresh, dates, untouched = db.execute("""
                        SELECT count(*),count(CASE WHEN b.c IS NULL THEN 1 END),
                               count(DISTINCT CASE WHEN b.c IS NULL THEN a.day END),
                               count(CASE WHEN x.c IS NULL THEN 1 END)
                        FROM initial a LEFT JOIN initial b
                        ON b.c=a.c AND b.m=a.m AND b.q<a.q
                        LEFT JOIN exposed x ON x.c=a.c
                        WHERE a.m=? AND a.q=? AND a.arm=?""",(m,q,arm)).fetchone()
                    expected = dict(first_issuers=initial,disjoint_issuers=fresh,
                                    disjoint_filing_dates=dates)
                    if expected != ref[arm]:
                        raise ValueError('issuer isolation disagreement')
                    if q==3:
                        strict[m][arm] = untouched
        return strict
    finally:
        db.close()


def gates(coverage):
    result = {}
    for m,quarters in coverage.items():
        reasons = ['PUBLIC_DISSEMINATION_UNVERIFIED','PIT_ELIGIBILITY_UNVERIFIED',
                   'Q3_BOUNDARY_INCOMPLETE','ENTRY_SESSIONS_UNVERIFIED',
                   'INSUFFICIENT_20_SESSION_BLOCKS','PERMITTED_PRICE_CHAIN_MISSING',
                   'EXECUTION_AND_DELISTINGS_UNVERIFIED']
        reasons.append('SALE_PLAN_LINK_UNVERIFIED' if m=='W12_02_plan_flag'
                       else 'DIRECTOR_APPOINTMENT_UNVERIFIED')
        for q,arms in quarters.items():
            for arm in ('flagged','control'):
                if arms[arm]['disjoint_issuers']<100:
                    reasons.append(q+'_'+arm+'_BELOW_100')
        result[m] = dict(reasons=reasons,decision='DATA_BLOCKED',performance=None)
    return result
