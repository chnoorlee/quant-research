"""Synthetic only. Test keys exist only in memory."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone, timedelta
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import local_run as m

pack = m.proof.pack
sha = m.proof.digest


class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.src = self.root/"input"
        self.keys = {k:Ed25519PrivateKey.generate() for k in ("owner","institution")}

    def build(self, scope="US"):
        if scope == "US":
            m.module("01_us_sec_fundamentals","synthetic").make(self.src)
        else:
            self.src.mkdir(mode=0o700)
            cn = m.module("07_cn_market_adapter","test_cn11_adapter")
            for k,b in cn.encode(*cn.example()).items():
                (self.src/k).write_bytes(b)
        self.scope = scope
        self.policy = pack(dict(schema="local-batch-v1",scope=scope,project=sha(b"synthetic"),
                                provider=m.core.MARKETS[scope][0],
                                **{k:v.public_key().public_bytes_raw().hex() for k,v in self.keys.items()}))
        self.pin = sha(self.policy)
        t = datetime.now(timezone.utc)
        self.grant = dict(policy=self.pin, vendor_permission=True, operation="local-audit-only",
                          start=(t-timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          expiry=(t+timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          modules=sorted(m.core.COMMON | m.core.MARKETS[scope][2]),
                          signoff=dict.fromkeys(m.core.CONSENT, True),
                          inputs={p.name:sha(p.read_bytes()) for p in self.src.iterdir() if p.is_file()})

    def request(self, **changes):
        g = self.grant | changes
        return dict(grant=g, **{r:k.sign(("local-batch-v1-"+r).encode()+b"\x00"+pack(g)).hex()
                                 for r,k in self.keys.items()})

    def execute(self, req, pin=None):
        return m.process(self.scope, self.root, self.policy, pin or self.pin, pack(req))

    def synthetic_execute(self, req):
        # Override only host Git markers ABOVE this generated fixture.
        # Keep the exact production ownership, mode, symlink and path checks.
        inherited = {p/".git" for p in self.root.parents}
        exists = Path.exists
        original = m.private_dir

        def checked(path):
            self.assertIn(path, (self.root, self.src))
            def fixture_exists(p):
                return False if p in inherited else exists(p)
            with patch.object(Path, "exists", fixture_exists):
                original(path)

        with patch.object(m, "private_dir", side_effect=checked):
            return self.execute(req)

    def test_invalid_before_read(self):
        self.build()
        with patch.object(m,"private_dir") as reader:
            for req in (self.request(vendor_permission=False),self.request(vendor_permission=1),
                        self.request(modules=[]), self.request(signoff={}),
                        self.request(expiry=self.grant["start"]), self.request(operation="export"),
                        self.request() | {"owner":"ab"*64},
                        self.request() | {"owner":self.request()["institution"]}):
                self.assertEqual(self.execute(req),"BLOCKED")
            self.assertEqual(self.execute(self.request(),"0"*64),"BLOCKED")
            reader.assert_not_called()

    def test_us(self):
        self.build()
        with patch("socket.socket",side_effect=AssertionError):
            self.assertEqual(self.synthetic_execute(self.request()),"LOCAL_REVIEW_ONLY")
        self.assertTrue((self.root/"result/complete.json").exists())
        self.assertEqual(self.synthetic_execute(self.request()),"BLOCKED")

    def test_cn(self):
        self.build("CN")
        self.assertEqual(self.synthetic_execute(self.request()),"LOCAL_REVIEW_ONLY")
        self.assertFalse(m.proof.unpack((self.root/"result/complete.json").read_bytes())["export"])

    def test_tampered_no_echo(self):
        self.build("CN")
        f = self.src/"panel.csv"
        f.write_bytes(b"DO_NOT_ECHO")
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(self.synthetic_execute(self.request()),"BLOCKED")
        self.assertEqual(out.getvalue()+err.getvalue(),"")
        self.assertFalse((self.root/"result").exists())

    def test_link(self):
        self.build()
        p = self.src/"market.csv"
        p.rename(self.root/"outside")
        p.symlink_to(self.root/"outside")
        self.assertEqual(self.synthetic_execute(self.request()),"BLOCKED")

    def test_private_mode_still_required(self):
        self.build("CN")
        self.src.chmod(0o750)
        self.assertEqual(self.synthetic_execute(self.request()), "BLOCKED")
        self.assertFalse((self.root/"result").exists())

    def test_git_ancestor_still_blocked(self):
        # Real production check against an existing checkout. No marker changes.
        here = Path(__file__).resolve().parent
        parent = next((p for p in (self.root, here)
                       if any((d/".git").exists() for d in (p,*p.parents))), None)
        if parent is None:
            self.skipTest("No existing Git ancestor for real directory rejection")
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            path = Path(folder).resolve()
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            with self.assertRaises(ValueError):
                m.private_dir(path)

    def test_real_private_directory(self):
        if any((p/".git").exists() for p in (self.root,*self.root.parents)):
            self.skipTest("Real positive directory test unavailable: temporary root under Git")
        m.private_dir(self.root)
        self.build("CN")
        self.assertEqual(self.execute(self.request()), "LOCAL_REVIEW_ONLY")

    def test_no_direct_cli(self):
        for path in (m.cn.__file__,m.us.__file__,m.__file__):
            p = subprocess.run([sys.executable,"-I","-B",path,"DO_NOT_ECHO","unused"],
                               cwd=self.root,capture_output=True)
            self.assertEqual(p.returncode,2)
            self.assertNotIn(b"DO_NOT_ECHO",p.stdout+p.stderr)
