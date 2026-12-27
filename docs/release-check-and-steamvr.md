# Release checks and SteamVR startup

Pinch users should be able to discover a newer portable build and start tracking when they enter SteamVR. Release checks use the existing PICO Settings page. SteamVR manages startup from its own settings.

## Behavior

- The PICO window checks the official GitHub latest-release link once per launch, with a manual retry in Settings. An asynchronous HEAD request reads the redirect to the tagged release and avoids the anonymous REST API quota. Failures appear in Settings. A newer stable version adds a button in the header that opens its official release page. The user downloads and installs the release.
- When the portable build is opened manually, it registers in a background worker through the OpenVR utility API and enables SteamVR startup on the initial registration. This must work with SteamVR closed and without a headset. SteamVR owns later changes to the preference, including during upgrades and moves.
- An application manifest in `%LOCALAPPDATA%\PicoSolo` uses a stable app key and starts the packaged `Pinch.exe` with a SteamVR launch argument. That argument skips redundant registration and suppresses the duplicate-instance dialog when Pinch is already open. Launching Pinch from a new portable folder updates the executable path. SteamVR can retain an old path until its next launch.

## Implementation and verification

1. Compare the installed version with the numeric tag from the official GitHub redirect. Test newer, equal, older and malformed responses, an offline connection and the live link while the REST API quota is exhausted. Keep `APP_VERSION` aligned with the release tag and accept redirects only to release tags in the official repository.
2. Package the OpenVR binding and generate a per-user manifest. Test startup with no runtime, first registration with SteamVR closed, subsequent launches after disabling startup in SteamVR, and moves to a path with spaces. Verify failed initial activation can retry on the next launch.
3. Build the portable package and check its Settings page. Verify that SteamVR launches the packaged app when startup is enabled and that a duplicate launch leaves the existing Pinch window running. Use isolated OpenVR settings and report any hardware or runtime limits.
