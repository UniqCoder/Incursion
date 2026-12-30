"""Fixed-operation child process and verified client for the local CSV runner."""

import base64
import csv
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .workflow import normalize

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "local-brokered-csv.v1"
KID = "local-runner-v1"
INPUTS = {
    "valid": "item,amount\n Cable ,12\nBroken,n/a\nFree,0\n",
    "bad-header": "sku,cost\nCable,12\n",
    "empty-output": "item,amount\nBroken,n/a\n",
    "missing-input": None,
}


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(packed(value)).hexdigest()


def encode(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def decode(value):
    return base64.urlsafe_b64decode(value + "===")


def execute(profile):
    """Read and write only runner-owned temporary files. Return an observed outcome."""
    with TemporaryDirectory(prefix="saakshi-job-") as directory:
        source = Path(directory) / "input.csv"
        output = Path(directory) / "output.csv"
        fixture = INPUTS[profile]
        if fixture is not None:
            source.write_text(fixture, encoding="utf-8")
        try:
            rows = normalize(source.read_text(encoding="utf-8"), "skip")
            with output.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["item", "amount"])
                writer.writerows(rows)
            raw = output.read_bytes()
            if normalize(raw.decode(), "stop") != rows:
                raise ValueError("Written result differs from the transformation")
            return {"state": "succeeded", "output_digest": hashlib.sha256(raw).hexdigest(), "rows": len(rows)}
        except FileNotFoundError:
            return {"state": "failed", "failure": "input-missing"}
        except ValueError:
            return {"state": "failed", "failure": "invalid-csv"}


def child(key_path, command, request):
    if command == "init":
        try:
            candidate = Ed25519PrivateKey.generate()
            with key_path.open("xb") as handle:
                handle.write(candidate.private_bytes_raw())
        except FileExistsError:
            pass
    key = Ed25519PrivateKey.from_private_bytes(key_path.read_bytes())
    if command == "init":
        return {"kid": KID, "public_key": encode(key.public_key().public_bytes_raw())}

    results = []
    for batch in request:
        results_by_id = {}
        for run_id, profile in batch["jobs"]:
            if not re.fullmatch(r"[a-z0-9-]{1,40}", run_id) or run_id in results_by_id:
                raise ValueError("Runner jobs require unique run IDs")
            results_by_id[run_id] = execute(profile)
        successful = sorted(run_id for run_id, result in results_by_id.items() if result["state"] == "succeeded")
        runtime = {"coverage": batch["coverage"], "successful_runs": successful, "outcomes": results_by_id}
        receipt = {
            "schema": "saakshi.runner.v1", "scope": SCOPE, "head": batch["head"], "nonce": batch["nonce"],
            "runtime_digest": digest(runtime), "coverage": runtime["coverage"],
            "attempted": len(results_by_id), "succeeded": len(successful),
            "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        raw = packed(receipt)
        results.append({"runtime": runtime, "receipt": {
            "kid": KID, "payload": encode(raw), "signature": encode(key.sign(raw)),
        }})
    return results


class RunnerUnavailable(RuntimeError):
    pass


class LocalRunner:
    def __init__(self, directory):
        self.key_path = Path(directory).resolve() / "runner.key"
        self.trust = self._call("init", None)
        self.public_key = Ed25519PublicKey.from_public_bytes(decode(self.trust["public_key"]))

    def _call(self, command, request):
        try:
            process = subprocess.run(
                [sys.executable, "-m", "server.runner", command, str(self.key_path)],
                input=json.dumps(request), text=True, capture_output=True, check=True, timeout=15,
                cwd=ROOT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return json.loads(process.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise RunnerUnavailable("The local runner did not return a completed observation.") from error

    def verify(self, observation, head):
        try:
            receipt = observation["receipt"]
            raw = decode(receipt["payload"])
            self.public_key.verify(decode(receipt["signature"]), raw)
            bound = json.loads(raw)
            runtime = observation["runtime"]
            if (
                receipt["kid"] != KID or bound["schema"] != "saakshi.runner.v1" or bound["scope"] != SCOPE
                or bound["head"] != head or bound["runtime_digest"] != digest(runtime)
                or bound["coverage"] != runtime["coverage"]
                or bound["coverage"] not in ("complete", "partial")
                or bound["attempted"] != len(runtime["outcomes"])
                or bound["succeeded"] != len(runtime["successful_runs"])
            ):
                raise ValueError("Runner receipt does not bind the observation")
            return bound
        except (InvalidSignature, KeyError, TypeError, ValueError) as error:
            raise RunnerUnavailable("The runtime observation could not be verified.") from error

    def observe_many(self, scopes):
        request = [{**scope, "nonce": secrets.token_hex(16)} for scope in scopes]
        results = self._call("observe", request)
        if not isinstance(results, list) or len(results) != len(request):
            raise RunnerUnavailable("The runner returned incomplete scope results.")
        for scope, observation in zip(request, results):
            verified = self.verify(observation, scope["head"])
            if (verified["nonce"] != scope["nonce"] or verified["coverage"] != scope["coverage"]
                    or set(observation["runtime"]["outcomes"]) != {run_id for run_id, _ in scope["jobs"]}):
                raise RunnerUnavailable("The runtime receipt does not match the requested scope.")
        return results

    def observe(self, head, jobs, coverage="complete"):
        return self.observe_many([{"head": head, "jobs": jobs, "coverage": coverage}])[0]


if __name__ == "__main__":
    action, key_file = sys.argv[1:]
    if action not in ("init", "observe"):
        raise SystemExit("Unsupported runner operation")
    print(json.dumps(child(Path(key_file), action, json.load(sys.stdin))))
