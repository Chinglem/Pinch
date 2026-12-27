# Release checks and SteamVR startup

Pinch users should be able to discover a newer portable build and start tracking when they enter SteamVR. Release checks use the existing PICO Settings page. SteamVR manages startup from its own settings.

## Behavior

- The PICO window checks the official GitHub latest-release link once per launch, with a manual retry in Settings. An asynchronous HEAD request reads the redirect to the tagged release and avoids the anonymous REST API quota. Failures appear in Settings.
- The Windows portable build asks once per version whether to install a newer release. The header button can reopen the prompt after a decline. Confirmation starts a cancellable background download of `Pinch-Windows-x64.zip` from the official tagged release. Source runs still open the release page.
- The updater uses the asset's published SHA-256 digest and accepts ZIP paths only inside a staging directory. Check for `_internal/PinchUpdater.exe` before closing Pinch and again before replacing any files. The helper waits for Pinch to exit, replaces `Pinch.exe` and `_internal` at the existing location, and restarts the application. Keep the backup until the new window signals `ready`. Roll back on replacement failure, any exit before readiness (including exit code 0), or a 45-second startup timeout. Preserve personal calibration, settings, and the portable host configuration.
- When the portable build is opened manually, it registers in a background worker through the OpenVR utility API and enables SteamVR startup on the initial registration. This must work with SteamVR closed and without a headset. SteamVR owns later changes to the preference, including during upgrades and moves.
- An application manifest in `%LOCALAPPDATA%\PicoSolo` uses a stable app key and starts the packaged `Pinch.exe` with a SteamVR launch argument. That argument skips redundant registration and suppresses the duplicate-instance dialog when Pinch is already open. Launching Pinch from a new portable folder updates the executable path. If registration fails, restore the previous manifest so the next manual launch retries even when SteamVR still lists Pinch. SteamVR can retain an old path until its next launch.

## Implementation and verification

1. Compare the installed version with the numeric tag from the official GitHub redirect. Test newer, equal, older and malformed responses, an offline connection and the live link while the REST API quota is exhausted. Keep `APP_VERSION` aligned with the release tag and accept redirects only to release tags in the official repository.
2. Verify the prompt accepts and declines correctly. Check the official release asset and digest, archive validation, cancellation, and network failures. Exercise the packaged updater in an isolated portable directory. Test a missing helper, a successful restart, an early exit and a timeout. Check that failures preserve the old files.
3. Package the OpenVR binding and generate a per-user manifest. Test startup with no runtime, first registration with SteamVR closed, subsequent launches after disabling startup in SteamVR, and moves to a path with spaces. Verify retries after failed initial activation and failed path changes without overriding the SteamVR preference. Verify that SteamVR launches the packaged app and the duplicate launch leaves the existing window running.
