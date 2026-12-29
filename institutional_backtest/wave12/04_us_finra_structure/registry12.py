"""Offline CFTC metadata controls. Cannot certify a vendor, a price or a live order."""
from datetime import datetime
import csv
import json
import zipfile
import zlib
import re

from calendar12 import schedule
from capture12 import sha
from schema12 import CODE, load

SOURCE = 'https://www.cftc.gov/files/dea/history/deacot2027.zip'
FIELDS = {'asof','published','received','anchored','vintage','url','sha256','code',
          'session_digest','rights_digest','release_digest'}
DIGESTS = {'session_digest','rights_digest','release_digest','sha256'}


def utc(value):
    # Avoid silent truncation of fractional seconds by datetime.fromisoformat.
    if not isinstance(value,str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?\+00:00',value):
        raise ValueError('UTC with explicit +00:00 required')
    return datetime.fromisoformat(value)


def window(slot, receipt):
    try:
        return (receipt['asof']==slot['asof'] and receipt['vintage']=='original' and
                datetime.fromisoformat(slot['scheduled']) <= utc(receipt['published'])
                <= utc(receipt['received']) <= utc(receipt['anchored'])
                <= datetime.fromisoformat(slot['close']))
    except (ValueError, TypeError, KeyError):
        return False


def record_digest(slot, receipt):
    # Bind the independent review to the exact session, permissions and document.
    return sha(json.dumps([slot,receipt],sort_keys=True,separators=(',',':'),
                          ensure_ascii=True,allow_nan=False).encode('ascii'))


def inspect_slot(number, observations, reviewer_pins):
    """Observations are pairs of metadata and public-government archive bytes.

    reviewer_pins maps slot number to an EXTERNALLY verified digest of the slot
    and receipt. A pin computed from the same input is not independent evidence.
    This routine neither obtains nor authenticates reviewer pins.
    """
    if type(number) is not int or not 1 <= number <= 52:
        raise ValueError('slot')
    slot = schedule()[number-1]
    found = {}
    cutoff = datetime.fromisoformat(slot['close'])
    for meta,raw in observations:
        if not isinstance(meta,dict):
            return 'bad_record'
        try:
            if utc(meta['received']) > cutoff:
                continue  # later corrections may not rewrite an earlier as-of decision
        except (TypeError,ValueError,KeyError):
            return 'bad_received'
        if set(meta)!=FIELDS or not window(slot,meta):
            return 'quarantine'
        if meta['url']!=SOURCE or meta['code']!=CODE:
            return 'source_mismatch'
        if not all(isinstance(meta[k],str) and re.fullmatch('[a-f0-9]{64}',meta[k]) for k in DIGESTS):
            return 'digest_format'
        if type(raw) is not bytes or len(raw)>16000000 or meta['sha256']!=sha(raw):
            return 'digest_mismatch'
        found[record_digest(slot,meta)] = raw
        if len(found)>1:
            return 'version_conflict'
    if not found:
        return 'no_timely_receipt'
    pin, body = next(iter(found.items()))
    if reviewer_pins.get(number)!=pin:
        return 'no_independent_pin'
    try:
        archive = load(body)
    except (ValueError, OSError, EOFError, csv.Error, zipfile.BadZipFile, zlib.error):
        return 'invalid_archive'
    if max(archive).isoformat()!=slot['asof'] or any(d.year!=2027 for d in archive):
        return 'asof_mismatch'
    return 'metadata_only'


def review_batch(by_slot, reviewer_pins):
    """Account for the ENTIRE fixed denominator, even if a caller omits a slot."""
    if any(type(i) is not int or not 1<=i<=52 for i in [*by_slot,*reviewer_pins]):
        raise ValueError('unexpected slot')
    by_slot = {k:tuple(v) for k,v in by_slot.items()}
    results = [inspect_slot(n,by_slot.get(n,()),reviewer_pins) for n in range(1,53)]
    verified = results.count('metadata_only')
    # Separate post-decision audit. Later revisions never rewrite checks.
    original = {}
    conflicts = []
    for n,status in enumerate(results,1):
        if status!='metadata_only':
            continue
        slot = schedule()[n-1]
        raw = next(body for receipt,body in by_slot[n] if window(slot,receipt))
        data = load(raw)
        current = {day.isoformat():pair[1] for day,pair in data.items()}
        for prior, fingerprint in original.items():
            if current.get(prior)!=fingerprint:
                conflicts.append(dict(detected_in_slot=n,prior_asof=prior,
                                      reason='missing' if prior not in current else 'changed'))
        original[slot['asof']] = current[slot['asof']]
    return dict(status='data_blocked' if verified!=52 or conflicts else 'metadata_only',
                archive_conflicts=conflicts,
                verified=verified, required=52, checks=results,
                execution_verified=False, performance=None)


def plan():
    slots = schedule()
    return dict(source=SOURCE, source_status='expected path only, not verified',
                slots=slots, observations=[], independent_pins=0,
                holiday_monday_slots=[s['slot'] for s in slots if s['holiday_monday']],
                prospective_days=0, performance=None, status='data_blocked')


if __name__=='__main__':
    print(json.dumps(plan(),indent=2))
