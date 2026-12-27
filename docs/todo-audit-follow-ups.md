# Follow-ups from the repo audits

Started: 2026-12-19, updated: 2026-12-27

PR #30 (first audit) and PR #32 (second audit) fixed the findings on `master`.
These points are still open. Delete an item when it is done.

## Open branches after PR #32

- [ ] Every open feature branch needs `master` merged. Expect conflicts in
      `hardware/justfile` and `hardware/package.json`: `master` uses bun, has
      no `pnpm-lock.yaml` and no `.npmrc`, and the `kicad-checks` recipe is
      gone. Keep the `master` side, then run `just hardware setup`.
- [ ] `feat/keep-pcb-routing` (PR #29) handled a fourth mounting hole that
      crossed tracks. `master` has three holes again, so that case no longer
      happens; check that `just hardware kicad-check-routed` passes on the
      branch after the merge.
- [ ] Renovate PR #28 still updates `pnpm-lock.yaml`. Let Renovate rebuild it
      for `bun.lock` on its next run, or close it. That run is also the first
      one with bun: check that it can update `bun.lock`.

## Wedge branch (`feat/screw-on-tenting-wedges`)

- [ ] Merge `master` into the branch. Expect a conflict in
      `hardware/ergogen/config.yaml` around `_case_outer_ol`: keep the
      `expand: wall_thickness` version from `master`. The branch has its own
      copies of three fixes (flash both halves, Python cap, no `--clean`);
      `master` has the same changes.
- [ ] In `hardware/ergogen/cadquery/build_tenting_wedge.py`, `_wedge_envelope`
      uses `margin = max(5.0, max_height)`. At 10° the low corner of the
      cutting shape ends up 0.41 mm above zero, so the shape crosses itself
      and is not a valid solid. The finished wedge was still valid at 10, 15,
      20 and 25°, so nothing is wrong today. Use `margin = 1.0`.
- [ ] Rebuild the wedges after the merge. The case changed: the wall is
      2.0 mm everywhere, the case is 0.73 mm shorter at the thumb edge, and
      since PR #32 it has three screw posts (no top-right one).

## PCB

- [ ] `just hardware kicad-drc-aisler` reports three clearance errors on
      `hardware/ergogen/manual/shield-pcb.kicad_pcb`: the `JST1` pads are
      0.1003 mm from the GND zone and AISLER wants 0.125 mm. Fix before the
      next order.
- [ ] Decide for the next board revision whether it gets a fourth mounting
      hole in the top right; see `docs/pcb-revision-issues.md`.
- [ ] `just hardware kicad-freerouting-gui` was not run after its
      `--router.optimizer.max_threads=0` flag was removed (PR #32).

## Not tested on real hardware

- [ ] `just firmware flash reset-firmware` with both halves. Only a dry run
      was checked; it must now ask for the left half and then the right half.
- [ ] `just firmware flash firmware` after the change to its wait loop: it
      must accept a half that is already in its bootloader, and wait for that
      half to reboot before it asks for the next one. Only simulated with a
      scratch folder in place of `/Volumes`.
- [ ] The case and plates rebuilt in PR #32 (three screw posts) were not
      printed or cut.

## Housekeeping

- [ ] The `end-of-file-fixer` and `trailing-whitespace` hooks want to rewrite
      generated files (`hardware/ergogen/output/`, `manual/`) and a few old
      lines in the keymap and `config.yaml`. Exclude the generated folders in
      `.pre-commit-config.yaml` and let the hooks clean the rest once.
