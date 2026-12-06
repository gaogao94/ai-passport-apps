**English** · [简体中文](app-spec.zh_CN.md)

# AI Passport app specification

An app is a complete firmware image, not a plugin. The system keeps two
application slots of 3,342,336 bytes each (0x330000): it runs from one, and uses
the other as a workspace for whatever the user opens next — an app or a system
update.

## Hard requirements

1. **App-only image.** Publish `build/FoloToy-AI-Passport.bin`, never the merged
   `-full.bin`. A merged image starts with the bootloader and is rejected by the
   device. Maximum image size: 3,300,000 bytes (the slot is 3,342,336).
2. **Keep the partition table.** The app boots in a slot laid out by the system's
   `partitions.csv`: `nvs` at `0x9000`, `otadata` at `0xF000`, slots at `0x20000`
   and `0x360000`. Do not change it.
3. **Never call `esp_ota_mark_app_valid_cancel_rollback()`.** The system boots an
   app in "pending verify" state so that the next reset returns to the home
   screen. An app that marks itself valid takes the slot permanently and the user
   loses the launcher. The repository template calls it in `main.c`; delete that
   call in every app.
4. **The app does not own the boot decision.** Do not call
   `esp_ota_set_boot_partition()` or write another slot.
5. **State goes to NVS under your slug.** Use a namespace named after the app
   (`word-bear`, `radio`). The partition is 24 KB and shared with Wi-Fi
   credentials and settings; keep it small and never erase the whole partition.
   Do not treat the raw NVS partition as your storage (no `nvs-raw` save files):
   you would overwrite the system's namespaces.
6. **Do not store credentials.** No API keys, tokens or personal data in the
   image.

## Icons

The optional `icon` is a 32x32 RGB565 little-endian blob, 2,048 bytes. The shell downloads it on demand and keeps eight in RAM; PNG is not supported because decoding 96x96 needs about 70 KB of transient heap and the board has no PSRAM. Generate the blob from your source art when publishing.

## Behaviour

- **Offline first.** Fetch from the network when it is available, but the app must
  open and stay usable without it, with a visible degraded state. Cache the last
  good data in your own NVS namespace (4 KB budget); there is no filesystem and no
  resource partition. `offline: false` in the registry is a promise you must keep.
- **Network.** The app image runs alone: the launcher is not in memory, so the app
  brings up Wi-Fi itself. You may open the `wifi` namespace **read-only** and use
  `count` / `ssidN` / `passN` to join a saved network. Never write or erase that
  namespace, and never raise the provisioning hotspot — credentials belong to the
  system. HTTPS only, with `esp_crt_bundle_attach`. The clock may not be synced
  when the app starts; sync it yourself before TLS. Prefer `raw.githubusercontent.com`
  URLs: they answer 200 without redirects.
- **Return to the launcher.** There is no exit key: the user powers the device off
  and on, the pending app rolls back, and the home screen returns. Save progress
  before the user does that; do not rely on surviving a reboot.
- **UI.** 240×320 portrait, three keys (UP/DOWN/OK). Design your own screens; the
  system's home, settings and test pages are not a UI kit. Long OK is not reserved
  for the system.
- **Power.** Deep sleep is allowed, but the app must come back with its state
  intact. Do not disable the brownout detector.

## Metadata

Every release adds an entry to `apps.json`:

| Field | Meaning |
| --- | --- |
| `slug` | stable id, also the NVS namespace prefix |
| `name` | shown on the home tile |
| `version` | `major.minor.patch`, compared numerically |
| `image` | HTTPS URL to the app-only image |
| `size` | exact byte length |
| `icon` | optional: HTTPS URL to a 32x32 RGB565 little-endian blob (2,048 bytes) |
| `offline` | whether the app works without a network |
| `requires` | `wifi` when it cannot start offline |

The version in the app descriptor (`PROJECT_VER`) must equal `version`.

## Acceptance before publishing

- Builds with the repository's CI and the reported checks pass.
- Installs over the air and starts; a power cycle returns to the home screen.
- Works with the network unplugged: opens, shows cached data, says it is offline.
- Leaves NVS under 4 KB for its own namespace.
