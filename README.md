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
  not `-full.bin`). `raw.githubusercontent.com` is preferred: it answers 200
  without redirects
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

The device polls this file at boot and caches it; a newer `version` for an app
that is already installed shows a badge on its tile.

## OSS sync

Device downloads go through Alibaba OSS (`passport-app`, Hangzhou). The
[`Sync app images to OSS`](.github/workflows/oss-sync.yml) workflow keeps the
registry pointed there:

- Trigger: any push to `apps.json` or `apps/**`, or a manual dispatch.
- It uploads `apps/<slug>/app.bin` and `apps/<slug>/icon-32.rgb565` to
  `apps/<slug>/<version>/` in the bucket, verifies length and MD5, then rewrites
  the `image`/`icon` URLs in `apps.json`.
- It is idempotent: objects whose length and MD5 match are skipped, so a re-run
  costs only two HEAD requests per file.
- It re-reads the latest registry and retries the push if another commit lands
  during the run, so two releases close together do not overwrite each other.
- Do not upload to OSS by hand and do not hand-edit OSS URLs. Publish exactly as
  before; the workflow owns the URL rewrite.
- Repository secrets: `OSS_ACCESS_KEY_ID` and `OSS_ACCESS_KEY_SECRET`, for a RAM
  user with `PutObject`/`GetObject` on `passport-app/apps/*`. The bucket and
  endpoint are set in the workflow.
- If the run fails, `apps.json` keeps its previous URL and the device still
  downloads from the source. Fix the failure and re-run the workflow from the
  Actions tab.

