-- PostgreSQL templates. Execute individual SELECTs inside approved workspace only.
-- Bind :lo inclusive and :hi exclusive as ISO dates (SQLAlchemy named binds).
-- First verify local product vintages, column types and schema grants.
SELECT table_schema,table_name,column_name,data_type
FROM information_schema.columns
WHERE table_schema IN ('crsp','comp') AND table_name IN
('msf_v2','stksecurityinfohist','stkdelists','msf','msenames','msedelist',
 'ccmxpf_lnkhist','funda','fundq')
ORDER BY 1,2,ordinal_position;

-- A. CIZ monthly. Keep all statuses. Do not add legacy DLRET.
SELECT permno,permco,mthcaldt AS asof,'CIZ' AS tape,mthret AS ret
FROM crsp.msf_v2 WHERE mthcaldt>=:lo AND mthcaldt<:hi;

-- Separate history audit. Retain unmatched spells, suspensions and inactive names.
SELECT permno,secinfostartdt,secinfoenddt,sharetype,securitytype,
       securitysubtype,usincflg,primaryexch,tradingstatusflg
FROM crsp.stksecurityinfohist
WHERE secinfostartdt<:hi AND (secinfoenddt IS NULL OR secinfoenddt>=:lo);

-- B. Alternative legacy release only. Reconcile event-only months independently.
SELECT permno,permco,date AS asof,'LEGACY' AS tape,ret
FROM crsp.msf WHERE date>=:lo AND date<:hi;

SELECT permno,namedt,nameendt,shrcd,exchcd
FROM crsp.msenames WHERE namedt<:hi AND (nameendt IS NULL OR nameendt>=:lo);

SELECT permno,dlstdt,dlstcd,dlret
FROM crsp.msedelist WHERE dlstdt>=:lo AND dlstdt<:hi;

-- C. Raw CCM candidates, no timeless ticker join. Keep rejected links for review.
-- known and proof must come from archival evidence, not this modern extraction.
SELECT lpermno AS permno,lpermco AS permco,gvkey,linkdt AS "start",
       linkenddt AS "end",linktype,linkprim
FROM crsp.ccmxpf_lnkhist
WHERE (linkdt IS NULL OR linkdt<:hi) AND (linkenddt IS NULL OR linkenddt>=:lo);

-- D. Reconciliation ONLY. Current standardized values may be revised.
-- Neither query can supply facts.csv. Do not merge by fiscal year alone.
SELECT gvkey,datadate,fyear,curcd,oancf,ni,at AS assets
FROM comp.funda WHERE datadate>=:lo AND datadate<:hi
AND indfmt='INDL' AND datafmt='STD' AND popsrc='D' AND consol='C';

SELECT gvkey,datadate,rdq,fyearq,fqtr
FROM comp.fundq WHERE datadate>=:lo AND datadate<:hi
AND indfmt='INDL' AND datafmt='STD' AND popsrc='D' AND consol='C';

-- E. Optional CIZ event-history audit for issuers with a spell in the interval.
-- Includes events outside the interval. Never join future attributes into features.
-- Confirm local StkDelists alias first. Independently reconcile event-only names.
SELECT e.*
FROM crsp.stkdelists e
WHERE EXISTS (SELECT 1 FROM crsp.stksecurityinfohist h
              WHERE h.permno=e.permno AND h.secinfostartdt<:hi
              AND (h.secinfoenddt IS NULL OR h.secinfoenddt>=:lo));
