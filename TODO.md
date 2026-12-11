## Open as of 2026-12-11 (from the ISO 1.15 test run; verify each item before changing anything)
- [x] Show suspcheck's verdict (score and reasons) next to AUR packages before installation.
- [x] Check that installs of AUR packages go through the suspcheck hook and report a blocked package clearly.
- [x] Windows installer (install.ps1) untested; 0.12.9 is the latest release (laptop work); check the AUR metadata and the GitHub release agree.
- [x] Catalogue: the desktop clone is behind the UNI front end; sync and test. Both desktop and terminal Store front ends use `uni.engine.index` and `uni.engine.backend`; existing headless UI/TUI tests cover the shared catalogue path.
