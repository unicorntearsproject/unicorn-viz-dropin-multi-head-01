"""multi-head-01 audit 2026-11-27 P3-20 and P3-21.

P3-20: ``resolve_display_mode()`` did not refresh the active layouts, so
excludes applied only at the next display enumeration.  P3-21: core wrote
and read private fields; these public methods carry the same semantics.
Hermetic: a stub Config and hand-set display caches, no SDL, no GL.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path

_MOD_PATH = Path(__file__).resolve().parents[1] / 'multihead.py'
_SPEC = importlib.util.spec_from_file_location('multihead_p3crfx', _MOD_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)
MultiHeadController = _MOD.MultiHeadController


class _Cfg:
    def __init__(self, **window):
        self._window = window

    def get(self, section, key, default=None):
        if section == 'window':
            return self._window.get(key, default)
        return default


def _three_displays(mh) -> None:
    mh._display_layouts_all = [(0, 0, 100, 50), (100, 0, 100, 50), (200, 0, 100, 50)]
    mh._display_ids_all = [0, 1, 2]
    mh._refresh_active_layouts()  # as the last enumeration did, in 'single'


def test_resolve_display_mode_applies_excludes_to_cached_layouts() -> None:
    mh = MultiHeadController(
        _Cfg(display_mode='span_included', exclude_display_indices=[2]),
    )
    _three_displays(mh)
    assert mh.active_display_indices == [0, 1, 2]
    assert mh.resolve_display_mode() == 'span_included'
    assert mh.active_display_indices == [0, 1]
    assert mh.display_layouts == [(0, 0, 100, 50), (100, 0, 100, 50)]


def test_resolve_before_any_enumeration_stays_quiet(caplog) -> None:
    mh = MultiHeadController(
        _Cfg(display_mode='span_included', exclude_display_indices=[0]),
    )
    with caplog.at_level(logging.WARNING):
        mh.resolve_display_mode()
    assert not caplog.records
    assert mh.active_display_indices == []


def test_public_setters_match_the_fields_core_used_to_write() -> None:
    mh = MultiHeadController(_Cfg())
    mh.set_display_mode('mirror_all')
    assert (mh.requested_mode, mh.display_mode) == ('mirror_all', 'mirror_all')
    mh.set_display_index(2)
    assert mh._display_index_requested == 2
    assert mh.display_index == 2


def test_active_display_indices_is_a_copy() -> None:
    mh = MultiHeadController(_Cfg())
    _three_displays(mh)
    mh.active_display_indices.append(9)
    assert mh.active_display_indices == [0, 1, 2]
