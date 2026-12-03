# Repository Work Log

## 2026-12-03 — Kickoff

- **Role:** Sunshine Store project elephant.
- **Objective:** Review repository guidance, README, TODOs, code, git history, project notes, and current platform-specific behavior, with emphasis on Windows/Linux feature parity. Produce an evidence-based feature inventory, identify parity gaps and unfinished work, and break follow-up work into small testable tasks with explicit assignments and dependencies.
- **Constraints:** Preserve existing user changes; keep this review and task breakdown reviewable; do not publish, release, upload, or deploy externally without explicit user approval.
- **Initial state:** `README_Logs.md` was absent, so this kickoff entry creates it before any other repository changes.
- **Plan:** (1) Read repository instructions and project docs/notes; (2) inspect git status/history and locate platform-specific code; (3) compare documented and implemented behavior by OS; (4) classify findings as confirmed or assumed; (5) propose small tasks and assignments/dependencies; (6) record outcomes and final status here.
- **Task breakdown / assignments:** No implementation tasks or worker assignments made yet. This is a review and planning pass; assignments will be based on verified findings and recorded here.
- **Status:** Kickoff logged; investigation in progress.

## 2026-12-03 — W1 Windows installer release default

- **Assignment from project elephant:** Fix the public Windows installer's default release selection so it installs the intended stable version `v0.9.2`; retain `SUNSTORE_REF`; may add a safe assertion in Windows-only tests outside `.github/workflows/ci.yml`. Do not publish/release/upload/deploy.
- **Initial action:** Read current status, `tests/test_enginever.py`, `src/enginever.py`, and `install.ps1` before editing. `README_Logs.md` remains the only pre-existing untracked file from kickoff.
- **Finding (confirmed):** `install.ps1` defaults to `v0.9.0` when `SUNSTORE_REF` is unset, while the repository has `v0.9.2` as the latest stable tag and the AUR recipe version is to be checked as the project release source.
- **Decision:** Update the default tag and add a regression check tying it to the packaging version and verifying that the environment override remains in the selector. No CI workflow edits.
- **Action:** Changed the default `SUNSTORE_REF` fallback in `install.ps1` from `v0.9.0` to `v0.9.2` and added a unittest that checks the fallback equals the version in `packaging/aur/PKGBUILD` while the override branch remains present.
- **Outcome:** The installer and packaging metadata now agree on the current stable release; user override behavior is unchanged.
- **Verification (confirmed):** `python3 -m unittest discover tests -p test_enginever.py` passed (6 tests); `git diff --check` passed. Diff review confirms only `install.ps1` and `tests/test_enginever.py` were modified for W1, with no `.github/workflows/ci.yml` edit.
- **Caveat:** This fixes the public one-liner's default at the repo's current stable `v0.9.2`; a future store release still needs the PowerShell default updated alongside packaging metadata (the new assertion catches drift).
- **Status:** W1 complete; no external publication/release/upload/deployment performed.

## Investigation log

### Initial repository scan

- **Action:** Checked initial tracked/untracked state, README, top-level file inventory, and recent git history.
- **Finding (confirmed):** HEAD is `fd1ad5c` on `dev/themes`, also at `origin/main`, `origin/dev/themes`, and `origin/HEAD`; recent commits culminate in Sunshine Store 0.9.2 and new/reworked theme art. Initial status showed no existing user modifications; this log is the only untracked file so far.
- **Finding (confirmed):** README documents Windows 10/11 and Arch/Debian/Ubuntu/Fedora/openSUSE support, describes a UNI engine split, and has extensive features including widgets, themes/layouts, search/catalogue, Windows apps on Linux, and Windows package sources.
- **Finding (confirmed):** Top-level repo contains `install.ps1`, `install.sh`, `tools/windows-smoke.py`, Python UI/engine shim modules, AUR packaging, tests, and CI workflows. No TODO or notes files were found in the initial inventory; a scoped guidance/notes scan is still needed.
- **Finding (confirmed):** README reports clean-container Linux testing; a Windows smoke script exists and exercises winget, MS Store, widgets, install/remove, and UI screenshots. This is evidence of intended coverage, not proof this turn reran it.
- **Action note:** A search from the parent directory encountered permission-denied entries under an unrelated cache; subsequent searches will stay within this repo.
- **Action:** Ran a hidden-file-aware, repo-scoped search for `AGENTS.md`, TODO, notes, and plan files.
- **Finding (confirmed):** No matching repository guidance, TODO, notes, or plan files are present in the tracked/unignored repo file set.
- **Assignments:** Three read-only review assignments follow so the OS-specific evidence can be checked in parallel without overlapping edits.

### Platform and dependency investigation

- **Action:** Inspected both installers, the AUR split-package recipe, the full CI workflow, front-end OS branches, feature tests, current branch refs, and the adjacent UNI checkout used by `src/engine.py` during development.
- **Finding (confirmed in this repo):** The store is a front end. `src/engine.py` imports package sources, catalogue, actions/queue, widgets, add-ons, profiles, and Windows runner behavior from UNI. Store-owned tests focus on UI/layout/theme/navigation/engine-version behavior; engine behavior must be attributed to the dependency.
- **Finding (confirmed in adjacent checkout):** The adjacent UNI checkout is clean at commit `cbca159` / tag `v0.5.1`, which is the same release bundled by the current AUR recipe. Its platform detector maps pacman/apt/dnf/zypper native managers, with AUR only on Arch and optional Flatpak/AppImage/Snap/Wine on Linux; Windows maps winget, Microsoft Store, and optional Flatpak via WSL. These are dependency-checkout facts, not source owned by this repository.
- **Finding (confirmed):** `install.ps1` defaults to Store tag `v0.9.0`, while this repo is at 0.9.2. README and website use the public installer without a ref override, so the public Windows one-liner currently installs the older tag. `tests/test_enginever.py` explicitly notes dynamic versioning for `install.ps1` has not yet been added. `install.sh`, by contrast, selects the latest release tag and reads the required UNI version from `src/enginever.py`.
- **Finding (confirmed):** Windows and Linux source lists intentionally differ by platform. The Windows UI omits Linux Wine/Proton installation, systemd refresh-service controls, and Linux theme add-ons; Linux exposes native package sources plus optional AUR/AppImage/Snap/Wine and KDE-store theme add-ons. Shared UI includes layouts, appearance, categories, favourites, profiles, settings, widgets page, terminal, and UNI TUI, with platform-specific subsets/implementations.
- **Finding (confirmed):** The catalogue service is systemd-user-only. UNI reports it disabled on Windows; the store hides the service toggle there. The README's general “optional background service” paragraph does not make the Windows limitation explicit. The UI can refresh when needed without that service.
- **Finding (confirmed):** `.github/workflows/ci.yml` contains Windows jobs only (minimum and newest UNI); the Windows smoke covers catalogue/search/categories, MS Store, installed/update data, widgets, winget install/remove via the terminal, and several UI snapshots. README reports manual clean-container Debian/Fedora/openSUSE tests, but these are not represented in this repo's CI.
- **Finding (confirmed):** Website hero/meta/Get dialog describe Arch Linux and Windows; the Get dialog has no Debian/Ubuntu/Fedora/openSUSE option, despite README plus `install.sh` documenting those distributions.
- **Finding (confirmed):** No TODO, project notes, or plan files were found in the repository. The test comment about dynamic Windows installer versioning is the clearest tracked indication of unfinished work.
- **Finding (assumption requiring separate validation):** README says “20 themes,” while generated site data contains 45 theme entries. Theme ownership is split into UNI and generated site data, and the repository supports UNI as old as 0.5.0; check the minimum engine's actual available theme set before changing this count.

### Delegated shrimp reviews and outcomes

- **Windows shrimp — `windows_audit` (completed, read-only):** Audited `install.ps1`, Windows-conditioned UI behavior, Windows smoke coverage, and CI. Confirmed stale 0.9.0 pin and background-service documentation ambiguity; proposed installer/version and docs tasks. No edits or tests.
- **Linux shrimp — `linux_audit` (completed, read-only):** Audited `install.sh`, AUR packaging, supported native manager paths, and Linux coverage. Confirmed distribution behavior and absent Linux CI/site copy gaps; proposed small CI, installer-contract, and site tasks. No edits or tests.
- **Parity shrimp — `parity_audit` (completed, read-only):** Cross-checked README/site/history/tests and UNI ownership. Confirmed site platform omission, Linux CI omission, and feature ownership boundary; flagged theme-count mismatch as requiring validation. No edits or tests.
- **Coordination:** Assignments were parallel and read-only; no two reviewers edited the same files. No implementation task was started during this review-only pass.

### Follow-up task board (small, testable)

1. **W1 — Windows installer release alignment** — **Owner:** Windows shrimp (`windows_audit`). Replace the stale default release selection in `install.ps1` while retaining `SUNSTORE_REF` override behavior. **Acceptance:** the Windows clean-install/public one-liner path installs the intended current release and the installed `VERSION` matches; cover both UNI CI matrix entries. **Dependency:** choose whether the installer should use a moving release lookup or a maintained release pin. **Priority:** highest; public install path currently serves 0.9.0.
2. **D1 — Website platform parity** — **Owner:** Linux shrimp (`linux_audit`). Add Debian/Ubuntu/Fedora/openSUSE as supported Get-dialog choices using the existing `install.sh` command and update page metadata/hero copy. **Acceptance:** displayed commands match README and `install.sh`; static page check confirms all supported families are named. Independent of W1.
3. **L1 — Linux automated coverage baseline** — **Owner:** Linux shrimp (`linux_audit`). Add a Linux CI job for front-end tests and installer contract coverage, starting with a small distro matrix; keep privileged package integration as a separate later increment. **Acceptance:** workflow runs on Linux and exercises distro detection/installer contract without relying on real package mutations. **Dependency:** define safe fixture/container strategy; does not need W1 or D1.
4. **W2 — Refresh-service wording** — **Owner:** Windows shrimp (`windows_audit`). Clarify in README/UI copy that scheduled catalogue refresh uses systemd and is unavailable on Windows, while manual/on-demand refresh remains available. **Acceptance:** Windows and Linux refresh behavior is accurately described in user-facing docs. Independent of W1.
5. **P1 — Appearance count reconciliation** — **Owner:** Parity shrimp (`parity_audit`). Compare generated site data and appearance choices in the minimum supported UNI release before editing counts; then update stale wording or identify why the counts differ. **Acceptance:** README count is tied to a defined set and a lightweight source/data consistency check is proposed only if stable. **Dependency:** verify UNI 0.5.0 behavior first.
- **Deferred boundary:** UNI package-manager parser/helper behavior belongs in the UNI repository; Sunshine Store should add compatibility checks only when a specific front-end gap is demonstrated.

### Review completion

- **Actions completed:** repository docs/guidance scan, README/TODO/notes/code/history/platform branch inspection, adjacent engine inspection, and three delegated read-only audits.
- **Tests:** none run; this pass records review findings and testable acceptance criteria only.
- **External actions:** none; nothing was published, released, uploaded, or deployed.
- **Working tree:** only `README_Logs.md` is expected to be newly created by this task; verify final status before handoff.
- **Status:** Review and task assignments complete. Follow-up implementation work remains queued on the task board above.

### Final handoff check

- **Action:** Checked repository status and whitespace diff output after completing the log.
- **Outcome (confirmed):** The only working-tree change is the newly created untracked `README_Logs.md`; branch remains `dev/themes` tracking `origin/dev/themes`. `git diff --check` emitted no whitespace errors for tracked changes; because the work log is untracked, it is not included in that git diff check.

## 2026-12-03 — Implementation kickoff

- **Request:** User asked to run the queued follow-up tasks and make the package ready for publication today.
- **Publication boundary:** Preparation and local verification are authorized. Publishing, releasing, uploading, or deploying externally is still explicitly excluded without further user approval.
- **Plan:** Implement W1 (Windows installer release alignment), D1/W2/P1 (website platform coverage, refresh-service wording, theme count reconciliation), and L1 (Linux CI baseline) in separate file areas; inspect the combined diff; run relevant safe verification; record results and any remaining blockers.
- **Assignments:** Windows shrimp `windows_audit` owns only `install.ps1` / W1. Parity shrimp `parity_audit` owns README and `docs/index.html` / D1, W2, P1. Linux shrimp `linux_audit` owns CI and Linux installer-contract checks / L1. CI-file overlap is reserved to the Linux shrimp; Windows workflow coverage for W1 will be updated by that owner only if needed after coordination.
- **Status:** Kickoff logged; implementation in progress.

### D1 / W2 / P1 — Parity shrimp implementation

- **Assignment:** `parity_audit` owns README and `docs/index.html` changes only: platform choices/copy, refresh-service platform clarity, and theme-count reconciliation. No installer, CI, or publication actions are included.
- **Action:** Checked `install.sh`, `tools/build-site.py`, generated `docs/data.js`, and the adjacent UNI checkout's `v0.5.0` theme definitions before editing.
- **Finding (confirmed):** UNI v0.5.0, the minimum version in `src/enginever.py`, has 20 entries in `uni/engine/themes.py`; `themes_extra.py` adds separate world palettes and additional palettes. Thus README's 20 means the base colour-theme set; generated site data includes those plus worlds and extra palettes (45 total, 16 worlds) and does not invalidate the base count. Clarify the count's scope instead of replacing it with the site-wide total.
- **Finding (confirmed):** `install.sh` documents and implements the same no-argument command for Debian/Ubuntu/Fedora/openSUSE. `docs/index.html`'s OS dialog offered only Arch and Windows for the store, despite those Linux families being in README and the installer.
- **Finding (confirmed):** README's optional refresh-service paragraph does not say the scheduled systemd-user service is Linux-only; Settings still allows on-demand refresh. Wording should scope the schedule to Linux and manual refresh to all platforms.
- **Decision:** Add separate Debian/Ubuntu, Fedora, and openSUSE Get-dialog choices, each showing the repository's existing `install.sh` command; update site description/hero and repository-source chips. Clarify README counts and scheduled/manual refresh behavior without implying Windows has systemd.
- **Action:** Updated `README.md` to scope the schedule to Linux's systemd user service, state that on-demand refresh is available on Linux and Windows, and clarify that the 20-item count refers to the base colour-theme set. Updated `docs/index.html` metadata/hero/source chips and added Debian/Ubuntu, Fedora, and openSUSE install choices using the exact command documented by `install.sh` and README.
- **Verification:** `git diff --check` passed. A static install-contract check confirmed all five supported OS choices, exactly three matching Linux installer commands, and README refresh/theme wording. Extracted the page's inline JavaScript and `node --check` passed. An initial static-check attempt had a quote-escaping mistake in its assertion; the corrected assertion passed without changing the product files.
- **Outcome:** The website now presents supported Linux install paths, and README distinguishes base colour themes from world themes and scheduled service from on-demand refresh. No theme count was increased: the minimum UNI v0.5.0 explicitly has 20 base entries, while the generated site includes additional separately defined sets.
- **Follow-up:** None within this assignment. Edits are confined to `README.md`, `docs/index.html`, and this required work-log entry; no CI/installers changed and no external action occurred.
- **Final status check:** `git diff --check` passed. Shared working tree also contains concurrent changes to `.github/workflows/ci.yml`, `install.ps1`, `tests/test_enginever.py`, and `tests/test_installer.py`; those are outside this assignment and belong to the other assigned reviewers.
- **Status:** D1, W2, and P1 complete; ready for parent review.
- **Action assigned:** Parity shrimp will verify the README theme-count claim against UNI's minimum supported tag `v0.5.0`, rather than the adjacent development checkout alone.
- **Action/outcome:** Read the tagged `v0.5.0` UNI theme modules without modifying that checkout. Confirmed `themes.py` has 20 core entries and `themes_extra.py` has 12 additional entries; the README's 20 may refer only to the core palette set, so keep its scope explicit and avoid changing the number until the delegated parity review verifies UI filtering and generated-site semantics.
- **Next review action:** Inspect W1's completed installer/test diff before integrating it with the other task changes.
- **Delegated outcome:** The parity shrimp completed D1/W2/P1. Confirmed UNI v0.5.0 has 20 core themes; README now scopes the count to base colour themes and names systemd scheduled refresh as Linux-only. Website install options now include Debian/Ubuntu, Fedora, and openSUSE using `install.sh`. The shrimp reports page assertions, JavaScript syntax, and whitespace checks passed.
- **Next review action:** Inspect the README and website diffs for technical accuracy and accessibility before final verification.
- **Review detail:** Check the local appearance aggregation and the page's default OS tab selection to ensure the new copy's scope matches the active UI.
- **Delegated outcome:** The Linux shrimp completed L1. Added an Ubuntu CI job against minimum UNI v0.5.0 plus a fake-tool, temporary-directory installer contract test for apt-get/dnf/zypper paths. It reports store suite (22), installer contract (three native-manager branches), UNI mocked distro suite (17), shell syntax, and whitespace checks passed locally using adjacent UNI v0.5.1. The minimum-version workflow run will occur in hosted CI and is not locally confirmed.
- **Next review action:** Inspect the assembled CI workflow and installer contract test for checkout paths, environmental isolation, and unintended live package operations.
- **Review outcome:** CI checks out UNI at `v0.5.0` into the repository-adjacent `uni-src` path and exports `UNI_PATH` for store tests; Linux installer test supplies a temporary HOME/XDG data root and fake PATH containing only required utilities/fake manager tools. It has no route to host apt/dnf/zypper. Website defaults to Arch for non-Windows browsers, matching its pre-existing default; added distro tabs are selectable and commands use the documented `install.sh` URL.
- **Final verification action:** Run the assembled store suite (including the new installer/version regression tests), Linux UNI mocked distro suite, shell syntax, and tracked whitespace check before handoff.
- **Final verification outcome:** Parent-run `make test` passed all 22 store tests with adjacent UNI v0.5.1; parent-run `python3 -m unittest tests.test_systems` passed all 17 mocked UNI distro tests; `sh -n install.sh` and `git diff --check` passed. This independently confirms local baseline behavior; it does not replace the new hosted Linux workflow run against UNI v0.5.0 or Windows CI.
- **Next review action:** Inspect the complete change summary and final working-tree scope, then record whether the repository is ready for user-controlled publication.
- **Final handoff outcome:** Working tree contains only the intended task files plus this work log. No pre-existing user changes were present at kickoff. `pwsh` is not installed here, so the PowerShell installer was not locally parsed/executed; the existing Windows CI workflow will exercise it when these changes are pushed for review. The new Linux workflow's v0.5.0 run is also pending hosted CI. Local review/verification is complete; external publication remains unperformed and requires the user's separate approval.
- **Status:** Follow-up implementation complete and locally verified; ready for a review/CI run before user-controlled publication.

## 2026-12-03 — Publication authorization and release kickoff

- **Request:** User explicitly authorized polishing and publishing this package to GitHub and AUR when ready.
- **Scope:** Prepare a new release containing the queued Windows installer, website/docs, and Linux CI changes; verify locally; publish the GitHub release and update/publish the AUR recipe if release tooling and credentials permit.
- **Publication authorization:** This request explicitly authorizes external publication to GitHub and AUR. Do not expand publication to the website or another destination unless needed and covered by the release workflow.
- **Plan:** (1) Inspect status, current changes, release conventions/tooling, and credentials; (2) choose next version and update release metadata/changelog; (3) run tests/build/package checks; (4) create the release commit/tag/artifacts through the repository's supported tooling; (5) publish to GitHub and AUR; (6) verify published refs and record exact outcomes.
- **Status:** Release kickoff logged; preparation in progress.
- **Initial release inspection:** Working tree contains only the reviewed implementation and work log; HEAD is the 0.9.2 release base and tags stop at `v0.9.2`. GitHub CLI is authenticated as the repository owner, and `origin` points to the Sunshine Store GitHub repository. The AUR recipe generator requires the Store tag to exist remotely before it can calculate archive checksums, so the sequence must publish the GitHub tag/release before updating and pushing the AUR recipe.
- **Versioning decision:** Prepare the next patch release as `0.9.3`, update `src/app.py` and the Windows installer pin, add a concise README release note, and let `tools/release-aur.py` regenerate PKGBUILD/.SRCINFO only after tag publication.
- **Next action:** Apply the `0.9.3` version and release-note edits, then run full local checks before committing or publishing.
- **Version metadata updated:** `src/app.py` is now `0.9.3`; `install.ps1` defaults to `v0.9.3`; README has a focused 0.9.3 entry covering the installer alignment, Linux website/CI coverage, and refresh wording. PKGBUILD/.SRCINFO are intentionally waiting on the GitHub tag because the release generator hashes the published archive.
- **Next verification:** Run the full Store/UNI mocked-platform suites, shell syntax and whitespace checks against the release candidate.
- **Verification finding:** The first `make test` run found that the Windows installer regression test compares its default to AUR `PKGBUILD` version, which intentionally remains 0.9.2 until the new GitHub tag exists and the release generator can fetch its archive checksum. Update the assertion to use the source `VERSION` as the release candidate source of truth, then validate AUR version/checksums after tag publication.
- **Next action:** Adjust the installer regression test to compare the PowerShell default with `src/app.py`'s `VERSION`, preserving the override assertion; rerun tests before commit.
- **Adjustment outcome:** The regression now checks the installer default against `src/app.py`'s `VERSION`, so it validates the release candidate before AUR metadata is regenerated. Re-run passed: Store suite 22, UNI mocked distro suite 17, shell syntax and whitespace.
- **Next verification:** Run the Store suite using a temporary archive of the exact UNI minimum tag `v0.5.0` (no checkout mutation) to match the new CI job before publication.
- **Minimum-version blocker found:** Exact-tag validation against UNI v0.5.0 failed `test_every_world_has_a_skin_and_readable_text`: the store owns four skins (`abstract-flower`, `desert-duality`, `desert`, `space-nebula`) that UNI v0.5.0's `prefs.SKIN_IDS` does not expose. UNI v0.5.1 includes the new world catalog (also reflected by the adjacent release). The source's declared minimum and Windows installer's fixed UNI ref were too old for the advertised theme set.
- **Decision/action:** Raise `src/enginever.py` minimum to 0.5.1, align `install.ps1` UNI tag, make Linux CI resolve its UNI checkout from the declared minimum, and add a regression check that the Windows installer engine tag satisfies the minimum. Then rerun the exact v0.5.1 Store and engine suites before release.
- **Changes applied:** Minimum UNI is now 0.5.1; Windows installer pins UNI v0.5.1; Linux CI derives its checkout ref from `enginever.py`; the regression suite checks that pin; source-install docs state UNI 0.5.1 or newer.
- **Exact-minimum verification:** Temporary archive of UNI tag v0.5.1 passed all 23 Store tests and all 17 UNI mocked distro tests. Shell syntax and tracked whitespace checks passed. This resolves the v0.5.0 blocker; hosted CI still needs to run after push.
- **Polish follow-up:** Include the raised UNI minimum in the 0.9.3 release notes and correct the test comment that previously described a future Windows installer check; the Windows engine pin now has a dedicated regression test.
- **Next release actions:** Verify target GitHub/AUR publication endpoints and inspect the complete source diff; then create the release commit and publish the GitHub branch/tag/release before generating the AUR recipe.
- **Remote status:** `gh release view v0.9.3` confirms no release currently exists. Read-only AUR `git ls-remote` failed inside the sandbox with DNS resolution failure for `aur.archlinux.org`; an escalated read-only retry is required before AUR publication.
- **Remote-check outcome:** The escalated read-only retry succeeded and confirmed the AUR `sunshine-store` repository exists at HEAD `91f77c32abf4df53a7c04b190837de6a93e02392`. GitHub release v0.9.3 remains absent.
- **Next action:** Stage only the reviewed release-candidate files, inspect the staged patch as a unit, and rerun final tests before committing.
- **Permission boundary:** `git add` failed because this workspace exposes `.git` as read-only (`Unable to create .git/index.lock`). Requesting escalated access to stage the authorized release files; no files were staged by the failed command.
- **Staging outcome:** Escalated staging succeeded. Reviewed staged patch contains only the release changes, work log, and tests; no unrelated user changes. `git diff --cached --check` passes. Exact minimum UNI v0.5.1 passed 23 Store tests and 17 UNI platform tests. Release source is ready to commit and push for hosted CI.
- **Next action:** Commit the staged release candidate, then push it to GitHub branches and wait for hosted CI before creating the release/tag.
- **Commit boundary:** The first `git commit` attempt was blocked by the same read-only `.git` mount (`index.lock`). Staged files remain intact; requesting escalated access to create the authorized release commit.

### L1 — Linux automated coverage baseline

- **Assignment:** `linux_audit` owns `.github/workflows/ci.yml` and Linux installer-contract checks in a new or existing test file. Scope is safe Linux front-end and installer/distro detection coverage without real package mutations. No other reviewers should edit these files.
- **Action:** Re-read the current workflow and installer, and checked existing store test conventions plus UNI's existing pure distro-detection tests.
- **Finding (confirmed):** Current store CI contains only Windows jobs; UNI's `tests/test_systems.py` already exercises distro detection, package-manager command planning, and parsing with mocked/fixed inputs without installing packages.
- **Decision:** Add one Linux Ubuntu runner job pinned to the minimum supported UNI tag, execute store tests and UNI's distro system tests, and add an isolated temporary-directory installer contract check that stubs package commands.
- **Action:** Added a Linux CI job that checks out UNI `v0.5.0`, installs UNI/PyQt6 test dependencies, runs store tests headlessly, and runs UNI's existing pure distro-system test module.
- **Action:** Added `tests/test_installer.py`; it runs `install.sh` in a temporary HOME/XDG data tree, forces apt/dnf/zypper fallback branches, and exposes only fake manager commands that record args. No real host package manager is reachable through the test PATH.
- **Verification (confirmed):** `python3 -m unittest discover tests -p test_installer.py` passes (one test covering apt-get, dnf, and zypper branches). An initial run exposed that the isolated PATH also needs `sh`; that fixture was corrected, then all three branches passed.
- **Verification (confirmed):** Full store suite passes locally with adjacent UNI v0.5.1: `UNI_PATH=../UNI-pkg-manager QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests` (22 tests). UNI's mocked distro/system suite passes from the adjacent checkout (17 tests). `sh -n install.sh` and `git diff --check` pass.
- **Verification boundary:** Local UNI checkout is v0.5.1, while the new CI job is pinned to the store's declared minimum v0.5.0; this environment did not switch or modify that sibling checkout. GitHub CI will exercise the minimum tag.
- **Outcome:** The installer test validates non-Arch package-library fallback command selection and installation outputs using a disposable temp home/data tree; all manager commands are fake, and no package changes occur on the host. Distro manager detection/planning uses the existing UNI test suite with fixtures, not a live system mutation.
- **Files owned by L1:** `.github/workflows/ci.yml` and new `tests/test_installer.py`. Other task edits visible in the shared tree remain in their assigned files.
- **External actions:** None; no publish/release/upload/deploy.
- **Status:** L1 implementation and local verification complete; CI execution pending GitHub workflow run.
