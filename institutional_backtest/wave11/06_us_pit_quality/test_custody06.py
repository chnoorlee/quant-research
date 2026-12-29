"""Only deterministic synthetic inputs and PUBLIC test keys. Never deploy these keys."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import custody06 as c
sys.path.pop(0)

HERE = Path(__file__).resolve().parent
W, A, B = [Ed25519PrivateKey.from_private_bytes(bytes([i])*32) for i in (1,2,3)]
NOW = c.utc('2024-11-29T18:01:00Z')


def pub(k):
    return k.public_key().public_bytes_raw().hex()


def sign(k, domain, body):
    return k.sign(domain.encode()+b'\0'+c.pack(body)).hex()


def example(duplicate=False):
    # Synthetic XNYS calendar includes a holiday gap and an early close.
    days = ['2024-11-27','2024-11-29']
    sessions = [dict(day=d,open=d+'T14:30:00Z',close=d+t)
                for d,t in zip(days,['T21:00:00Z','T18:00:00Z'])]
    p = dict(schema='public-v1',venue='XNYS',feed='synthetic',
             frozen='2024-11-26T19:00:00Z',sessions=sessions,witness=pub(W))
    rows, blobs, prev = [], {}, None
    for i,d in enumerate(days):
        raw = b'public-fixture-'+bytes([0 if duplicate else i])
        blobs[c.digest(raw)] = raw
        o = c.capture(p,prev,'v'+str(i),d+'T16:00:00Z',[d+'T16:00:01Z',10],
                      [d+'T16:00:02Z',1000000010],raw)
        w = dict(subject=c.digest(c.pack(o)),seen=d+'T16:00:03Z')
        w['signature'] = sign(W,'public-witness-v1',w)
        rows.append(dict(observation=o,witness=w))
        prev = c.digest(c.pack(rows[-1]))
    return p, rows, blobs


def approval(provider='CSMAR', second=B):
    p = dict(schema='private-v1',provider=provider,project='demo',recipient='reviewer',run='batch001',
             owner=pub(A),institution=pub(second))
    g = dict(policy=c.digest(c.pack(p)),issued='2024-11-29T10:00:00Z',
             expires='2024-11-30T10:00:00Z',vendor_permission=True,
             approval_id='test',metric='coverage',bucket='low')
    r = dict(approval=g,owner=sign(A,'aggregate-review-v1-owner',g),
             institution=sign(second,'aggregate-review-v1-institution',g))
    return p,r


@contextlib.contextmanager
def working_dir(target):
    cwd = Path.cwd()
    try:
        os.chdir(target)
        yield
    finally:
        os.chdir(cwd)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b = example()
        self.failures = (ValueError, InvalidSignature, KeyError)

    def verify(self, now=NOW):
        return c.verify(self.p,self.r,self.b.__getitem__,now)

    def test_early_close(self):
        self.assertEqual(self.verify(),c.digest(c.pack(self.r[-1])))

    def test_renamed_repeat(self):
        self.p,self.r,self.b = example(True)
        with self.assertRaises(ValueError):
            self.verify()

    def test_self_grant(self):
        with self.assertRaises(ValueError):
            c.review_only(*approval(second=A), NOW)

    def test_content(self):
        with self.assertRaises(ValueError):
            c.verify(self.p,self.r,lambda k:b'changed',NOW)
        self.r[-1]['witness']['signature']='aa'*64
        with self.assertRaises(InvalidSignature):
            self.verify()

    def test_missing_duplicate(self):
        for seq in (self.r[:-1], self.r*2, self.r[::-1], [self.r[0]]*2):
            with self.assertRaises(ValueError):
                c.verify(self.p,seq,self.b.__getitem__,NOW)
        with self.assertRaises(ValueError):
            c.unpack(b'{"x":1,"x":2}')

    def test_bad_time(self):
        for dt in ('2024-11-28T17:00:00Z','2024-12-01T17:00:00Z'):
            with self.assertRaises(ValueError):
                self.verify(c.utc(dt))
        for t in (['2024-11-29T16:00:00Z',100],['2024-11-29T16:00:02Z',9],
                  ['2024-11-29T16:00:06Z',100],['2024-11-29T16:00:01Z',True]):
            with self.assertRaises(ValueError):
                c.elapsed(['2024-11-29T16:00:01Z',10],t)

    def test_cross_day(self):
        self.r[1]['observation']['published']='2024-11-28T16:00:00Z'
        with self.assertRaises(ValueError):
            self.verify()

    def test_licenses(self):
        for vendor in ('WRDS','CSMAR'):
            p,r = approval(vendor)
            c.review_only(p,r,NOW)
            with self.assertRaises(ValueError):
                c.review_only(p,r,c.utc('2024-11-30T10:00:00Z'))
            for change in ({'metric':'rows'},{'vendor_permission':1},{'raw':'hidden'},{'bucket':'high'}):
                bad = dict(r,approval=dict(r['approval'],**change))
                with self.assertRaises(self.failures):
                    c.review_only(p,bad,NOW)
            del r['owner']
            with self.assertRaises(ValueError):
                c.review_only(p,r,NOW)

    def test_run_binding(self):
        p,r = approval()
        for field in ('run','project','recipient'):
            with self.assertRaises(ValueError):
                c.review_only(dict(p,**{field:'other'}),r,NOW)

    def test_delayed_witness(self):
        w = self.r[-1]['witness']
        del w['signature']
        w['seen'] = '2024-11-29T16:02:03Z'
        w['signature'] = sign(W,'public-witness-v1',w)
        with self.assertRaises(ValueError):
            self.verify()

    def test_calendar_drift(self):
        for change in ({'day':'2024-11-30'}, {'close':'2024-11-29T16:00:02Z'},
                       {'open':'2024-11-29T05:00:00Z'}):
            p = dict(self.p,sessions=[self.p['sessions'][0],dict(self.p['sessions'][1],**change)])
            with self.assertRaises(ValueError):
                c.verify(p,self.r,self.b.__getitem__,NOW)

    def test_file_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)/'payload'
            link = Path(tmp)/'link'
            raw.write_bytes(b'example')
            link.symlink_to(raw)
            with self.assertRaises(OSError):
                c.local(link)
            with self.assertRaises(ValueError):
                c.local(raw,3)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp, working_dir(tmp):
            with patch.object(c,'datetime',wraps=c.datetime) as dt:
                dt.now.return_value = NOW
                for name,policy,filename,obj in [('public',self.p,'records.json',self.r),
                                                  ('private-review',approval()[0],'approval.json',approval()[1])]:
                    for key,data in self.b.items():
                        Path(key).write_bytes(data)
                    raw = c.pack(policy)
                    Path('policy.json').write_bytes(raw)
                    Path(filename).write_bytes(c.pack(obj))
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        self.assertEqual(c.main([name,c.digest(raw)]),0)
                        self.assertEqual(c.main([name,'0'*64]),2)
                        Path(filename).write_bytes(b'PRIVATE_MUST_NOT_LOG')
                        self.assertEqual(c.main([name,c.digest(raw)]),2)
                    self.assertNotIn('PRIVATE_MUST_NOT_LOG',buf.getvalue())
                    self.assertEqual(buf.getvalue().count('export=false'),3)


if __name__=='__main__':
    p,r,b = example()
    print(json.dumps(dict(synthetic=True, policy_sha256=c.digest(c.pack(p)),
                          records_sha256=c.digest(c.pack(r)),
                          head=c.verify(p,r,b.__getitem__,NOW),
                          trusted_time=False,verified_days=0,export=False),indent=2))
