# multi-head-01 — Multi-Head Display Controller

**Version 1.1.0-rc.5**


A system drop-in for [unicorn-viz](https://github.com/unicorntearsproject/unicorn-viz).

## Description

This is a **subsystem drop-in**, not a visual effect. It provides all multi-monitor functionality: display topology discovery, window placement policy, mirror output management, and staged PBO-based shared-frame readback. It is loaded automatically by `App` at startup.

Status note (2026-06-05): multi-head behavior is considered stable and
production-ready for current operator workflows, with one known deferred issue:
span-mode scaling/alignment drift still needs a dedicated follow-up pass.

## Highlight: Include/Exclude Control for Span/Mirror

`multi-head-01` supports explicit included-display and all-display variants
for span/mirror behavior.

This lets you keep one monitor free for operator tools such as a DAW, mixer,
browser, or streaming dashboard while Unicorn Viz spans or mirrors across the
remaining displays.

Example:

```toml
[window]
display_mode = "mirror_included"
display_index = 0
exclude_display_indices = [0]
```

With that config, raw SDL display `0` is left alone and the mirrored show uses
all the other included displays.

## Display Modes

- `single`: render on one display selected by `display_index`
- `span_included`: one window stretched across the combined bounds of included displays
- `span_all`: one window stretched across the combined bounds of all displays
- `mirror_included`: one logical canvas mirrored across included displays
- `mirror_all`: one logical canvas mirrored across all displays
- Alias support: `span` maps to `span_included`, `mirror` maps to
	`mirror_included`.

All span/mirror modes are most reliable on **X11**. On Wayland compositors,
explicit window placement may be ignored by design. Unicorn Viz automatically
attempts an X11 fallback when a multi-head mode is requested and Wayland is
the active driver.

If `exclude_display_indices` is unset or empty, included/all variants behave
the same. When set, only `span_included` and `mirror_included` respect
`exclude_display_indices`. `span_all` and `mirror_all` always use every
detected display. `single` mode still uses the full display list and
`display_index` semantics do not change.

## Config

```toml
[window]
display_mode  = "single"   # single | span_included | span_all | mirror_included | mirror_all
display_index = 0          # raw SDL display index for single mode selection
exclude_display_indices = [0]  # optional: omit displays from *_included modes only
```

If `exclude_display_indices` is unset or empty, included/all variants are
equivalent.

## Architecture Notes

- `MultiHeadController` is loaded via `unicornviz.dropins.load_dropin_symbol`.
- Mirror windows share the main GL context through a shared SDL GL context.
- Frame readback uses double-buffered PBOs to minimise GPU stalls.
- Mirror texture uploads happen once per frame; all mirror windows share the same GPU texture.

## Tags

Subsystem — not discoverable as a playlist effect.

---

## Structured Docs

- docs/operations.md
- docs/configuration.md
- docs/integration.md
- docs/troubleshooting.md

## Changelog

- **1.1.0-rc.5** — `resolve_display_mode()` re-filters the cached layouts, so
  excludes apply without waiting for the next enumeration (latent: core
  re-enumerates after every mode change).  Public `set_display_mode()`,
  `set_display_index()` and `active_display_indices` for core, which still
  writes and reads the private fields (audit 2026-11-27 P3-20, P3-21).
- **1.1.0-rc.4** — Audit 2026-11-27 fixes: the Displays page draws from the
  display list the main thread last enumerated instead of querying SDL from
  the Control Room's raster thread; SAVE refuses an exclude that sits between
  included displays (the window would still cover it) and the page flags it;
  a display whose bounds query fails no longer shifts the others' indices.
- **1.1.0-rc.3** — **Displays page: live-applied excludes, a RESET fix, and
  per-window monitor assignment** (multihead Control Room surface consensus,
  `docs/planning/multihead-control-room-surface-2026-09-21.md`).
  `save_pending_excludes()` now re-invokes `vj_api.set_display_mode()` after
  persisting, so an exclude/include change relayouts the live window
  immediately instead of needing a restart; it returns
  `(indices, applied)` so the page can flash a distinct message if the
  live relayout itself fails. `reset_pending_excludes()` now reverts to the
  currently *active* exclude set instead of stale `config.toml`, fixing the
  one real bug the investigation found (a prior SAVE could leave RESET
  reverting to the wrong state). Two new buttons, "MOVE MIXER HERE" and
  "MOVE CONTROL ROOM HERE", call the new `vj_api.set_mixer_display()` /
  `set_control_room_display()` (core beta.155) for the selected display; a
  deliberate double-assign (both windows on the same display) is allowed
  and flashes a warning rather than being refused. The map and list now
  badge each display with `CR`/`MIX` for whichever operator window
  currently occupies it, via a defensive `_window_display_index()` reader.
- **1.1.0-rc.2** — **Control Room 'displays' page (P3 of
  `docs/planning/control-room-drop-in-integration-plan-2026-09-05.md`).**
  A new `set_vj_api(api)` registers a tier-2-`draw` `OperatorPage`
  (`page='displays'`, `owner='multi-head-01'`) with mode buttons, a
  display map/list, and include/exclude/save controls -- replacing
  control-room-01's hardcoded DISPLAY panel and monitor-editor modal,
  which read this controller's state via a duck-typed `vj_api` reach
  instead of the drop-in owning its own surface. Adds
  `all_detected_displays()` (a live SDL query, unlike the cached
  `display_layouts`, so a hot-plugged monitor shows in the map without a
  restart -- though *acting* on it still needs one), and a staged
  `pending_excluded_display_indices` set (`toggle_pending_exclude()`,
  `reset_pending_excludes()`, `save_pending_excludes()`) seeded from the
  active excludes at construction -- editing it never touches the live
  `excluded_display_indices`/layouts, same "restart required" contract
  the old modal had; only `save_pending_excludes()` persists it, for
  `runtime_excludes` above to pick up on the next launch.
  `shutdown()` unregisters the page.
- **1.1.0-rc.1** — `MultiHeadController(cfg, runtime_excludes=...)`: an
  optional list of SDL display indices that *replaces* config.toml's
  `window.exclude_display_indices` when given. Core (beta.113) passes the
  monitor editor's persisted choice (`multihead.monitor_editor.exclude_
  display_indices` in the runtime store) here on construction, so saving
  excludes in the Control Room's monitor editor finally takes effect on
  the next launch -- before this, nothing ever read that key (2026-09-05
  audit, finding #1). New read-only `excluded_display_indices` /
  `excludes_source` properties, and the drop-in's first test suite.
- **1.0.0-rc.1** — initial versioned release.
