"""Local, offline, metadata-authorized batch review. No licensing or signing service."""
from datetime import datetime, timezone, timedelta
import importlib.util
import os
from pathlib import Path
import sys
import tempfile

WAVE = Path(__file__).resolve().parents[1]


def module(folder, name):
    path = WAVE / folder / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


core = module("10_integration", "offline")
proof = module("06_us_pit_quality", "custody06")
us = module("01_us_sec_fundamentals", "private_panel")
cn = module("07_cn_market_adapter", "cn11")
require = core.require


def authorize(scope, policy_bytes, trusted_pin, signed_grant, now):
    """Caller obtains the pin from independent custody, outside the input directory."""
    require(proof.digest(policy_bytes) == trusted_pin)
    policy = proof.unpack(policy_bytes)
    proof.exact(policy, "schema scope provider project owner institution")
    require(policy["schema"] == "local-batch-v1" and policy["scope"] == scope)
    require(policy["provider"] == core.MARKETS[scope][0])
    proof.unhex(policy["project"])
    require(proof.unhex(policy["owner"]) != proof.unhex(policy["institution"]))
    request = proof.unpack(signed_grant)
    proof.exact(request, "grant owner institution")
    grant = request["grant"]
    proof.exact(grant, "policy vendor_permission start expiry modules signoff inputs operation")
    require(grant["policy"] == trusted_pin and grant["vendor_permission"] is True)
    require(grant["operation"] == "local-audit-only")
    require(grant["modules"] == sorted(core.COMMON | core.MARKETS[scope][2]))
    proof.exact(grant["signoff"], " ".join(sorted(core.CONSENT)))
    require(all(v is True for v in grant["signoff"].values()))
    start = proof.utc(grant["start"])
    require(start <= now < proof.utc(grant["expiry"]) <= start + timedelta(days=1))
    for role in ("owner", "institution"):
        proof.signed(policy[role], "local-batch-v1-"+role, grant, request[role])
    fields = set(cn.FILES if scope == "CN" else (t+".csv" for t in us.HEAD))
    require(type(grant["inputs"]) is dict and set(grant["inputs"]) == fields)
    for h in grant["inputs"].values():
        proof.unhex(h)
    return grant["inputs"]


def private_dir(path):
    require(path.is_absolute() and path.resolve(strict=True) == path and path.is_dir())
    require(not any((p/".git").exists() for p in (path, *path.parents)))
    require(path.stat().st_uid == os.getuid() and path.stat().st_mode & 0o077 == 0)


def process(scope, workspace, policy_bytes, trusted_pin, signed_grant):
    """Use only in a site-approved, private, non-shared POSIX workspace."""
    try:
        expected = authorize(scope, policy_bytes, trusted_pin, signed_grant, datetime.now(timezone.utc))
        root = Path(workspace)
        private_dir(root)
        src = root/"input"
        private_dir(src)
        if scope == "US":
            require(not (src/"proofs").is_symlink() and (src/"proofs").is_dir())
        for name, digest in expected.items():
            f = src/name
            require(not f.is_symlink() and f.is_file() and f.stat().st_nlink == 1)
            require(us.digest(f) == digest)
        dst = root/"result"
        if scope == "US":
            result = us._run(src, dst)
            require(result["inputs"] == {Path(k).stem:v for k,v in expected.items()})
            require(not result["blocked"] and us._verify(src, dst))
        else:
            blobs = {k:proof.local(src/k, 256*2**20) for k in cn.FILES}
            result = cn.audit(blobs)
            require(result["input_sha256"] == expected)
            require(set(result["counts"]) <= {"matched_fields_only", "no_request", "halt"})
            require(result["counts"].get("matched_fields_only",0)>0)
            require(cn.audit(blobs) == result)
            dst.mkdir(mode=0o700)
        require(authorize(scope, policy_bytes, trusted_pin, signed_grant,
                          datetime.now(timezone.utc)) == expected)
        receipt = proof.pack(dict(scope=scope, inputs=expected, policy=trusted_pin,
                                  approval=proof.digest(signed_grant), report=result,
                                  trusted_time=False, verified_days=0, capital=0, export=False))
        with (dst/"complete.json").open("xb") as f:
            f.write(receipt)
        return "LOCAL_REVIEW_ONLY"
    except Exception:
        return "BLOCKED"


def main(args):
    if args != ["--synthetic"]:
        return 2
    try:
        core.baseline()
        for scope in core.MARKETS:
            core.inspect_bundle(scope, *core.synthetic(scope), core.instant("2024-01-05T00:00:00Z"))
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/"input", Path(tmp)/"result"
            module("01_us_sec_fundamentals","synthetic").make(src)
            require(not us._run(src, dst)["blocked"] and us._verify(src, dst))
        sample = module("07_cn_market_adapter","test_cn11_adapter")
        require(cn.audit(sample.encode(*sample.example()))["counts"]["matched_fields_only"] == 2)
        require(process("US", None, b"", "", b"") == "BLOCKED")
    except Exception:
        return 2
    return 0


if __name__ == "__main__":
    code = main(sys.argv[1:])
    print("SYNTHETIC_ONLY entitlement=unknown export=false" if not code else "BLOCKED")
    sys.exit(code)
