# AI Passport apps

The registry the device reads on boot. `apps.json` lists every published app; the
device shows them on its home screen, badges the ones with a newer version, and
downloads the image when the user opens one.

## Layout

```
apps.json                    registry: one entry per app
apps/<slug>/app.bin          app-only firmware image (never a merged image)
apps/<slug>/icon.png         96×96 icon, optional
docs/app-spec.md             what an app must and must not do
```

## Entry format

```json
{
  "schema": 1,
  "updated": "2026-12-05",
  "apps": [
    {
      "slug": "word-bear",
      "name": "Word Bear",
      "version": "1.2.0",
      "summary": "Spaced-repetition vocabulary, works offline",
      "image": "https://raw.githubusercontent.com/gaogao94/ai-passport-apps/main/apps/word-bear/app.bin",
      "icon": "https://raw.githubusercontent.com/gaogao94/ai-passport-apps/main/apps/word-bear/icon.png",
      "size": 1793705,
      "offline": true,
      "requires": ["wifi"]
    }
  ]
}
```

- `slug` — stable id, also the NVS namespace prefix for the app's data
- `version` — `major.minor.patch`; the device compares numerically and badges a
  newer one
- `image` — HTTPS URL to the **app-only** image (`build/FoloToy-AI-Passport.bin`,
  not `-full.bin`). Publish a source URL (`raw.githubusercontent.com` or another
  HTTPS host); the OSS sync workflow rewrites it to the bucket. Do not hand-edit
  the OSS URL
- `size` — the exact byte length; the device checks it fits the slot before writing
- `offline` — whether the app stays usable without a network
- `requires` — `wifi` when the app cannot start without one

## Publishing a new version

1. Build the app; take the app-only image.
2. Bump `version`, update `image`, `size` and `updated` in `apps.json`.
3. Commit the image and the registry change in one commit.
4. Push. The **Sync app images to OSS** workflow uploads the image and icons,
   rewrites `image`/`icon` in `apps.json` to the OSS URLs, and commits the
   registry change with `[skip ci]`. Wait for that run before expecting devices
   to download from OSS.

The device polls the registry at boot and caches it. In production the registry
is `apps/registry.json` on OSS; the GitHub `apps.json` is the source and the
fallback. A newer `version` for an app that is already installed shows a badge
on its tile.

## OSS sync

Device downloads go through Alibaba OSS (`passport-app`, Hangzhou). The
[`Sync app images to OSS`](.github/workflows/oss-sync.yml) workflow keeps the
registry pointed there:

- Trigger: any push to `apps.json`, `apps/**`, `fw/**`, `tools/oss_sync.py`, or
  the workflow itself; or a manual dispatch.
- It uploads `apps/<slug>/app.bin` and `apps/<slug>/icon-32.rgb565` to
  `apps/<slug>/<version>/` in the bucket, verifies length and MD5, then rewrites
  the `image`/`icon` URLs in `apps.json`.
- It also uploads the rewritten `apps.json` to `apps/registry.json` with a 60 s
  cache; that is the URL the shell reads. The key is under `apps/` so the
  bucket's anonymous GetObject policy and the upload AK's `apps/*` scope cover it.
- App images and firmware are skipped when length and MD5 match. The registry
  and `fw/version.txt` are re-uploaded every run to refresh their short cache.
- It re-reads the latest registry and retries the push if another commit lands
  during the run, so two releases close together do not overwrite each other.
- Do not upload to OSS by hand and do not hand-edit OSS URLs. Publish exactly as
  before; the workflow owns the URL rewrite.
- Repository secrets: `OSS_ACCESS_KEY_ID` and `OSS_ACCESS_KEY_SECRET`, for a RAM
  user with `PutObject`/`GetObject` on `passport-app/apps/*`. The bucket and
  endpoint are set in the workflow.
- Manual check: run the workflow from the Actions tab and read its log. It prints
  `unchanged`/`uploaded` per app image and firmware, then `uploaded
  apps/registry.json`. A missing or mismatched `fw/<version>/firmware.bin` fails
  the run before the registry PUT; fix `fw/` and re-run.
- If the run fails, `apps.json` keeps its previous URL and the device still
  downloads from the source. Fix the failure and re-run the workflow from the
  Actions tab.

### Shell OTA

The shell update tree is mirrored with the same workflow:

- `fw/version.txt` -> `apps/fw/version.txt` (`max-age=60`)
- `fw/<version>/firmware.bin` -> `apps/fw/<version>/firmware.bin` (immutable)

`main/ota.h` on the `store` branch points `OTA_BASE_URL` at
`https://passport-app.oss-cn-hangzhou.aliyuncs.com/apps/fw`. Releasing a shell
means updating `fw/version.txt` and adding the app-only image as
`fw/<version>/firmware.bin`; the workflow uploads both, so the next shell OTA
does not touch gh-proxy or GitHub raw.

