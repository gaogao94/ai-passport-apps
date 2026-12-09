#!/usr/bin/env python3
"""Sync the app images and the shell OTA tree to Alibaba OSS.

Run by .github/workflows/oss-sync.yml after a registry, app, or fw push. The job
is to make the device download from OSS; it never rebuilds or changes a version.

App images and firmware are skipped when length and MD5 match. The registry and
fw/version.txt are always re-uploaded so their short Cache-Control stays fresh.
A missing or mismatched image/firmware exits non-zero before the registry PUT;
the workflow's commit step is then skipped and a re-run retries it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import oss2
except ImportError:  # pragma: no cover - the workflow installs it
    sys.exit("oss2 is not installed: python -m pip install oss2")

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "apps.json"
APPS_DIR = ROOT / "apps"
BUCKET = os.environ.get("OSS_BUCKET", "passport-app")
ENDPOINT = os.environ.get("OSS_ENDPOINT", "oss-cn-hangzhou.aliyuncs.com")
CACHE_CONTROL = "public, max-age=31536000, immutable"
SHORT_CACHE = "public, max-age=60"
FW_PREFIX = "apps/fw"
APP_MAGIC = 0xABCD5432
APP_DESCRIPTOR_OFFSET = 0x20
APP_VERSION_OFFSET = 0x30
APP_VERSION_LENGTH = 0x20

FILES = (
    ("app.bin", "image", "application/octet-stream"),
    ("icon-32.rgb565", "icon", "application/octet-stream"),
)


def endpoint_url() -> str:
    if ENDPOINT.startswith(("http://", "https://")):
        return ENDPOINT.rstrip("/")
    return "https://" + ENDPOINT.rstrip("/")


def public_host() -> str:
    return endpoint_url().split("://", 1)[1]


def bucket() -> "oss2.Bucket":
    try:
        access_key_id = os.environ["OSS_ACCESS_KEY_ID"]
        access_key_secret = os.environ["OSS_ACCESS_KEY_SECRET"]
    except KeyError as missing:
        sys.exit(f"missing environment variable {missing.args[0]}")
    return oss2.Bucket(oss2.Auth(access_key_id, access_key_secret),
                       endpoint_url(), BUCKET)


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def image_version(path: Path) -> str:
    """Return the version embedded in an app-only ESP image."""
    header = path.read_bytes()[:APP_VERSION_OFFSET + APP_VERSION_LENGTH]
    if (len(header) < APP_VERSION_OFFSET + APP_VERSION_LENGTH or header[0] != 0xE9 or
            struct.unpack_from("<I", header, APP_DESCRIPTOR_OFFSET)[0] != APP_MAGIC):
        sys.exit(f"{path}: not an app-only ESP image")
    raw = header[APP_VERSION_OFFSET:APP_VERSION_OFFSET + APP_VERSION_LENGTH]
    return raw.split(b"\0", 1)[0].decode("ascii", "replace")


def check_image_version(path: Path, expected: str) -> None:
    found = image_version(path)
    if found != expected:
        sys.exit(
            f"{path}: embedded version {found!r} does not match the requested "
            f"{expected!r}; commit the new image and its version pointer together"
        )


def ensure(bucket_client: "oss2.Bucket", key: str, path: Path,
           content_type: str, cache_control: str = CACHE_CONTROL,
           reupload: bool = False) -> None:
    """Upload path to key unless length/MD5 match.

    reupload=True refreshes the object even when the bytes match, so a changed
    Cache-Control on a short-cached pointer is actually applied.
    """
    if not path.is_file():
        sys.exit(f"missing {path}")
    local_md5 = md5(path)
    size = path.stat().st_size

    try:
        head = bucket_client.head_object(key)
    except oss2.exceptions.OssError as error:
        if error.status != 404:
            raise
        head = None

    if (not reupload and head is not None and head.content_length == size and
            (head.etag or "").strip('"').upper() == local_md5):
        print(f"unchanged {key}")
        return

    bucket_client.put_object_from_file(
        key, str(path),
        headers={"Content-Type": content_type, "Cache-Control": cache_control},
    )
    head = bucket_client.head_object(key)
    if head.content_length != size or (head.etag or "").strip('"').upper() != local_md5:
        sys.exit(f"verification failed for {key}")
    print(f"uploaded {key} ({size} bytes)")


def sync_firmware(bucket_client: "oss2.Bucket") -> None:
    """Mirror the shell OTA tree: fw/version.txt and fw/<version>/firmware.bin."""
    fw_dir = ROOT / "fw"
    version_file = fw_dir / "version.txt"
    if not version_file.is_file():
        print("fw/version.txt missing; skipping the shell OTA mirror")
        return

    version = version_file.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit(f"fw/version.txt has an invalid version: {version!r}")
    firmware = fw_dir / version / "firmware.bin"
    if not firmware.is_file():
        sys.exit(f"missing {firmware}; add the shell image for {version}")
    check_image_version(firmware, version)

    # The shell checks version.txt on every update; keep its cache short. The
    # firmware path is versioned, so it can be cached forever.
    ensure(bucket_client, f"{FW_PREFIX}/version.txt", version_file, "text/plain",
           cache_control=SHORT_CACHE, reupload=True)
    ensure(bucket_client, f"{FW_PREFIX}/{version}/firmware.bin", firmware,
           "application/octet-stream")


def main() -> int:
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    bucket_client = bucket()
    changed = False

    for app in data.get("apps", []):
        slug = app["slug"]
        version = app["version"]
        for filename, field, content_type in FILES:
            path = APPS_DIR / slug / filename
            key = f"apps/{slug}/{version}/{filename}"
            if filename == "app.bin":
                check_image_version(path, version)
            ensure(bucket_client, key, path, content_type)
            url = f"https://{BUCKET}.{public_host()}/{key}"
            if app.get(field) != url:
                app[field] = url
                changed = True

    if changed:
        data["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        REGISTRY.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print("apps.json updated")
    else:
        print("apps.json unchanged")

    # The device reads the registry from OSS: GitHub raw/gh-proxy is only a
    # fallback. Keep its cache short so a new release is visible within a minute.
    # The key lives under apps/ so the existing public GetObject policy and the
    # upload AK's apps/* scope cover it.
    ensure(bucket_client, "apps/registry.json", REGISTRY, "application/json",
           cache_control=SHORT_CACHE, reupload=True)

    sync_firmware(bucket_client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
