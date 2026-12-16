# Sunshine Store — checked 2026-12-16

## Release status

- [x] GitHub release `v0.12.16` is published (2026-12-14).
- [x] AUR `sunshine-store-git` is current at `0.12.16.r3.gdbaac8d` and requires `uni-pkg-git>=0.8.8`.
- [x] Sunshine repository release `repo-2026d` now includes the matching Store and UNI packages.
- [x] README and website version labels now show Store 0.12.16 / UNI 0.8.8.
- [x] Catalogue, AUR review/suspcheck flow, and New World: Aeternum presentation are documented in the current release materials.

## Still needs verification

- [ ] Run `install.ps1` on a real Windows 10/11 VM: fresh install, update-in-place, non-ASCII user profile, Start menu shortcut, and uninstall. Headless tests do not replace this check.
- [ ] Reconcile `TODO.md` with the actual Windows installer test results after the VM run.

## Checked 2026-12-16
- [x] CI `Windows install stress` for v0.12.16 (run 49181647271) passes, `nonascii` included, in Windows PowerShell and pwsh on the hosted runner. A desktop Windows VM run is still open.
- [x] Branch work/132-store-uni: queue steps are double checked with an undo script when UNI has `uni.checked`; the Microsoft Store row says why it does not work. Needs a UNI release, then `tools/release.py` raises the minimum.

## Backlog

- [ ] Revisit the mobile interface and touchpad gestures after the Windows installer checks.
- [ ] Decide whether to ship standalone `.exe`, `.deb`, and `.rpm` assets or keep platform installation documented through UNI and distro packages.
