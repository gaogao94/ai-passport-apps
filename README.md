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

The device polls this file at boot and caches it; a newer `version` for an app
that is already installed shows a badge on its tile.
