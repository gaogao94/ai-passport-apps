#!/usr/bin/env python3
"""Sync the app images referenced by apps.json to Alibaba OSS.

Run by .github/workflows/oss-sync.yml after a registry or image push. The job is
to make the device download from OSS; it never rebuilds or changes a version.

The script is idempotent: an object whose length and MD5 match is left alone.
It rewrites only the image/icon URLs in apps.json and leaves the app binaries in
the repository untouched.
"""
from __future__ import annotations

import hashlib
import json
import os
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


def ensure(bucket_client: "oss2.Bucket", key: str, path: Path,
           content_type: str) -> None:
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

    if (head is not None and head.content_length == size and
            (head.etag or "").strip('"').upper() == local_md5):
        print(f"unchanged {key}")
        return

    bucket_client.put_object_from_file(
        key, str(path),
        headers={"Content-Type": content_type, "Cache-Control": CACHE_CONTROL},
    )
    head = bucket_client.head_object(key)
    if head.content_length != size or (head.etag or "").strip('"').upper() != local_md5:
        sys.exit(f"verification failed for {key}")
    print(f"uploaded {key} ({size} bytes)")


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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
