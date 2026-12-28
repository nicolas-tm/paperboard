# Backlog — paperboard

Open work only. Finished and dropped rows are in [backlog-done.md](backlog-done.md).

Next ID: **B-152**

**Sources:**
      Measured 18:05 on ha-host: a **warm** render takes **1,149 ms** (the max was 3,674 ms
      just after a restart), against ~80 ms on dev-host. That matters more now: a button
      press waits for one render before the panel gets its answer (B-089).
- R = `docs/research/HACS e-ink dashboard renderer.md` (deep research 2026-11-08), § = section.
- N = research notes in `<the maintainer's HA repo> e-ink dashboard renderer/`.
- V = vault page `servers/trmnl-dashboard/trmnl-dashboard.md` (owner feedback per mockup, design rules).
- M = mockup HTML `<the maintainer's notes>`.

## Last grooming 2026-11-08

This is the first refinement pass of the 6-phase plan (R §phases).

- **Order:** research tickets that de-risk a later choice come before the code that depends on
  them.
- **Splits:** every row is 1–6 h.
- **`decision:` rows:** physical-device switches and production deploys belong to the owner.
- **Goal of each phase:**
  - Phase 0: prove the stack.
  - Phase 1: the OG is served from HA.
  - Phase 2: the main mockup runs on real data.
  - Phase 3: all 8 mockups plus a schedule.
  - Phase 4: other panels.
  - Phase 5: public HACS release.

---

## Next version after 0.4.4

- [ ] **B-142 · Metric and imperial units** · 3h · prio P2 · src: fork FuzzyMistborn/paperboard, branch `feature/unit-system` (7ccdfba), looked at 2026-12-25
      Up to 0.4.2 a home with imperial units gets rain in inches labelled "mm" and pressure in inHg labelled "hPa".
      The fork fixes that with a Units option, and gives `now_grid` options for larger text. WAITS (date: 2026-12-31, look
      again whether its author has opened a pull request; until then we do nothing ourselves). Merged onto 0.4.2 in a copy: only CHANGELOG.md
      conflicts, 550 tests pass, no golden image changes.
      To fix in review: wind in Beaufort is not converted but gets the label "mph" or "m/s"; "30.33 inHg" is cut
      off in Almanackan's grid at 800x480; no golden image shows imperial units.

- [ ] **B-149 · Close issue #9** · 0.1h · prio P2 · src: B-148
      WAITS (someone else: the reporter, that the battery value stays after a restart with 0.4.4). Then the owner closes it.
- [ ] **B-150 · Prices from before a change of Nord Pool's settings** · 1h · prio P3 · src: independent reading of 0e6f83e
      `PriceProvider._days` does not say which currency and area it is for. After a change of either, and a failed call for one day,
      that day's old prices get the new currency's name, or hide the new area. It ends when the day is fetched or over. Clear `_days` when
      the entry's currency or areas have changed. Also there: a fetch that starts before midnight and ends after a newer one drops tomorrow.
- [ ] **B-151 · Small faults around pairing another panel** · 2h · prio P3 · src: independent reading of e4a63b5
      After another panel is paired to a screen, the old one's battery value shows until the new one's first poll (`SetupView` leaves
      `screen.telemetry`). A button poll in progress during a reload can overwrite a newer pairing about 30 s later. No test sends an
      odd byte through `/api/display` (only `_header_text` is tested).

## Cross-cutting

- [ ] **B-090 · Upstream: resvg-py releases the GIL** · 1h · prio P3 · src: B-088 · PARKED 2026-11-09 (by the owner)
      The issue is drafted in `docs/upstream/resvg-py-release-gil.md`; the owner posts it. If upstream
      releases the GIL, the worker process can go.
