"""Recover the frozen fixture and original records from the verified stable Git release."""

import hashlib
import io
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

STABLE_COMMIT = "1aad3cb7badca8101dec302019cf5b7c98397e09"
STABLE_SHA256 = "4d1e32a4c7dd3aa03e9a6fa066f749e9bc9036824d1fd049c0f5baa7c28c8d69"
ROOT = Path(__file__).resolve().parents[1]


def stable_archive() -> ZipFile:
    data = subprocess.check_output(
        ["git", "show", f"{STABLE_COMMIT}:release/demo-v1.zip"], cwd=ROOT,
    )
    if hashlib.sha256(data).hexdigest() != STABLE_SHA256:
        raise ValueError("The stable release archive does not match its pinned digest.")
    return ZipFile(io.BytesIO(data))


def restore() -> None:
    with stable_archive() as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for member, entry in manifest["files"].items():
            if member == "fixture/electricity_isne_hourly_v1.csv":
                destination = ROOT / "data/demo" / Path(member).name
            elif member.startswith("records/"):
                name = Path(member).name.removeprefix("clean-")
                destination = ROOT / "artifacts/model-runs-v1" / name
            else:
                continue
            data = archive.read(member)
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError(f"Invalid original release member {member}.")
            if destination.exists() and destination.read_bytes() != data:
                raise ValueError(f"Move the differing local file before restoring {destination}.")
            destination.parent.mkdir(exist_ok=True, parents=True)
            destination.write_bytes(data)
        print(f"Restored the frozen fixture and {len(manifest['records'])} stable records.")


if __name__ == "__main__":
    restore()
