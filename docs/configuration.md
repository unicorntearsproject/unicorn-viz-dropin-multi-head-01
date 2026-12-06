# multi-head-01 Configuration

Owner: Drop-in Maintainers
Status: active
Last updated: 2026-12-05

## Purpose

Reference for multi-head display policy keys.

## Config Block

```toml
[window]
display_mode = "single"         # single | span_included | span_all | mirror_included | mirror_all
display_index = 0
exclude_display_indices = [0]    # optional, *_included modes only
```

## Key Notes

- `display_mode` supports: `single`, `span_included`, `span_all`,
  `mirror_included`, `mirror_all`.
- Legacy aliases are accepted: `span` -> `span_included`,
  `mirror` -> `mirror_included`.
- `exclude_display_indices` applies to `span_included` and `mirror_included` only.
- `single` mode still uses full display list semantics.
- `span_all` and `mirror_all` always use all detected displays.
- If excludes remove all displays in an included-mode, the controller falls
  back to using all displays.
- Only a display at the **edge** of the arrangement can be excluded.  The show
  window is one rectangle around the included displays, so a display sitting
  between two included ones stays covered (span draws across it, mirror leaves
  it black).  The Displays page refuses to save such a selection, and an
  interior exclude in `config.toml` logs a warning at every display
  enumeration.

## Related Docs

- ../README.md
- operations.md
- integration.md
- troubleshooting.md
