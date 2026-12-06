"""Regression tests for the 2026-11-27 multi-head audit (wave 4).

docs/audits/2026-11-27-control-room-and-multi-head-audit.md:

- P2-9: the Displays page (drawn on the Control Room's raster thread) called
  SDL display queries off the main thread on every tick.
- P2-11: excluding a display between two included ones saved fine, but the
  span/mirror window (the union rectangle) still covered it.
- P3-18: a display whose bounds query failed was skipped, so list position no
  longer matched the SDL display index.

Hermetic: SDL's two display queries are replaced by a scripted fake that
records the calling thread; no real display is queried and no window opens.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

_MOD_PATH = Path(__file__).resolve().parents[1] / 'multihead.py'
_SPEC = importlib.util.spec_from_file_location('multihead_w4_under_test', _MOD_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)
MultiHeadController = _MOD.MultiHeadController

_THREE = [(0, 0, 1920, 1080), (1920, 0, 1920, 1080), (3840, 0, 1920, 1080)]


class _Cfg:
    def __init__(self, **window) -> None:
        self._window = window

    def get(self, section, key, default=None):
        return self._window.get(key, default) if section == 'window' else default


class _FakeSdlDisplays:
    """Scripted SDL_GetNumVideoDisplays / SDL_GetDisplayBounds."""

    def __init__(self, rects: list[tuple[int, int, int, int]], failing: frozenset[int] = frozenset()) -> None:
        self.rects = rects
        self.failing = failing
        self.threads: list[str] = []

    def count(self) -> int:
        self.threads.append(threading.current_thread().name)
        return len(self.rects)

    def bounds(self, idx: int, rect) -> int:
        self.threads.append(threading.current_thread().name)
        if idx in self.failing or not 0 <= idx < len(self.rects):
            return -1
        rect.x, rect.y, rect.w, rect.h = self.rects[idx]
        return 0


@pytest.fixture
def sdl(monkeypatch):
    def install(rects, failing=frozenset()):
        fake = _FakeSdlDisplays(rects, frozenset(failing))
        monkeypatch.setattr(_MOD.sdl2, 'SDL_GetNumVideoDisplays', fake.count)
        monkeypatch.setattr(_MOD.sdl2, 'SDL_GetDisplayBounds', fake.bounds)
        monkeypatch.setattr(_MOD.sdl2, 'SDL_GetError', lambda: b'fake failure')
        return fake
    return install


class _FakeVJApi:
    def __init__(self) -> None:
        self.store: dict = {}
        self.modes: list[str] = []

    def register_operator_page(self, page) -> None:
        pass

    def set_runtime_state(self, key, value) -> bool:
        self.store[key] = value
        return True

    def set_display_mode(self, mode: str) -> str:
        self.modes.append(mode)
        return mode


class _Canvas:
    def __init__(self) -> None:
        self.rect = (0, 0, 900, 520)
        self.theme = SimpleNamespace(
            accent=(0, 160, 255), accent_2=(220, 120, 40), panel=(15, 25, 35), panel_alt=(10, 20, 30),
            line=(40, 50, 60), text=(255, 255, 255), text_dim=(150, 150, 150), warn=(255, 160, 0),
            danger=(255, 60, 60), success=(60, 200, 100),
        )
        self.fonts = {k: object() for k in ('title', 'heading', 'body', 'small')}
        self.hotspots: list[tuple] = []
        self.texts: list[str] = []
        canvas = self

        class _Draw:
            def rounded_rectangle(self, *_a, **_kw) -> None:
                pass

            def text(self, _xy, text, **_kw) -> None:
                canvas.texts.append(str(text))

            def textbbox(self, _xy, text, font=None):
                return (0, 0, len(str(text)) * 6, 12)
        self.draw = _Draw()

    def add_hotspot(self, action, payload, rect) -> None:
        self.hotspots.append((action, payload, rect))


# ----------------------------------------------------------------- P2-9

def test_displays_page_draw_makes_no_sdl_call_off_the_main_thread(sdl) -> None:
    fake = sdl(_THREE)
    mh = MultiHeadController(_Cfg())
    mh.log_video_displays(1920, 1080)                 # main thread, as core does
    canvas = _Canvas()
    worker = threading.Thread(target=mh._draw_displays_page, args=(canvas,), name='ControlRoomRender')
    worker.start()
    worker.join()
    assert set(fake.threads) == {threading.main_thread().name}, fake.threads
    assert sorted(p for a, p, _r in canvas.hotspots if a == 'select') == [0, 0, 1, 1, 2, 2]


def test_hot_plug_reenumeration_reaches_the_page(sdl) -> None:
    sdl(_THREE[:2])
    mh = MultiHeadController(_Cfg())
    mh.log_video_displays(1920, 1080)
    sdl(_THREE)
    mh.rebuild_multihead_outputs(1920, 1080)          # core's SDL_DISPLAYEVENT path
    canvas = _Canvas()
    mh._draw_displays_page(canvas)
    assert any(t.startswith('D2 ') for t in canvas.texts)


# ---------------------------------------------------------------- P2-11

@pytest.mark.parametrize('excluded,expected', [
    ({1}, [1]),               # middle of three: covered
    ({2}, []),                # right edge: freed
    ({0, 1}, []),             # left two: freed
    ({0, 1, 2}, []),          # nothing included: handled elsewhere
])
def test_covered_excludes_side_by_side(excluded, expected) -> None:
    displays = [(i, *r) for i, r in enumerate(_THREE)]
    assert _MOD.covered_excludes(set(excluded), displays) == expected


def test_covered_excludes_grid_corner_is_still_covered() -> None:
    grid = [(0, 0, 0, 100, 100), (1, 100, 0, 100, 100), (2, 0, 100, 100, 100), (3, 100, 100, 100, 100)]
    assert _MOD.covered_excludes({3}, grid) == [3]   # bounding box of 0..2 still spans it
    assert _MOD.covered_excludes({2, 3}, grid) == []


def test_saving_an_interior_exclude_is_refused(sdl) -> None:
    sdl(_THREE)
    mh = MultiHeadController(_Cfg(display_mode='span_included'))
    api = _FakeVJApi()
    mh.set_vj_api(api)
    mh.toggle_pending_exclude(1)
    message = mh._displays_page_action('save_excludes', None)
    assert message.startswith('Not saved') and 'display 1' in message
    assert api.store == {} and api.modes == []
    assert mh.excluded_display_indices == set()
    mh.toggle_pending_exclude(1)
    mh.toggle_pending_exclude(2)                      # an edge display saves as before
    assert mh._displays_page_action('save_excludes', None) == 'Monitor excludes saved'
    assert api.store['multihead.monitor_editor.exclude_display_indices'] == [2]


def test_staged_interior_exclude_is_flagged_on_the_page(sdl) -> None:
    sdl(_THREE)
    mh = MultiHeadController(_Cfg())
    mh.log_video_displays(1920, 1080)
    mh.toggle_pending_exclude(1)
    canvas = _Canvas()
    mh._draw_displays_page(canvas)
    assert any('D1: between included displays' in t for t in canvas.texts)


def test_interior_exclude_from_config_warns_at_enumeration(sdl, caplog) -> None:
    sdl(_THREE)
    mh = MultiHeadController(_Cfg(display_mode='mirror_included', exclude_display_indices=[1]))
    mh.resolve_display_mode()
    with caplog.at_level(logging.WARNING, logger=_MOD.log.name):
        mh.log_video_displays(1920, 1080)
    assert any('still covers them' in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------- P3-18

def test_failed_bounds_query_keeps_sdl_indices(sdl) -> None:
    sdl(_THREE, failing={1})
    mh = MultiHeadController(_Cfg(display_mode='span_included', exclude_display_indices=[2]))
    mh.resolve_display_mode()
    mh.log_video_displays(1920, 1080)
    assert mh.display_layouts == [_THREE[0]], 'excluding display 2 must exclude display 2'
    assert mh._active_display_indices == [0]
    assert mh.display_bounds(1, 1920, 1080) is None
    bounds = mh.display_bounds(2, 1920, 1080)
    assert (bounds.x, bounds.y, bounds.w, bounds.h) == _THREE[2]
    assert [d[0] for d in mh._detected_displays] == [0, 2]
