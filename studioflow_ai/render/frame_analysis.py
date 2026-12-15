"""Rendered-frame motion and flash diagnostics (Phase 5.6B.1). Local FFmpeg + stdlib; read-only.

Frames are decoded once at 54 x 96 (area-averaged grey, 1/20 of 1080 x 1920) and
split into a 6 x 8 grid of cells, so every cell covers 180 x 240 canvas pixels.

- **Discontinuities.** A transition (frame i-1 -> i) is a *spike* in a cell when
  its change is large in absolute terms and several times larger than both
  neighbouring transitions. A spike surrounded by motion is a suspected
  ``position_jump``; one surrounded by stillness is an ``abrupt_change`` (a pop
  or abrupt opacity change). At a scene start it is an ``intentional_cut``.
  Spikes on the 10-frame clock of the catalog's stepped motor rotation are
  supported motion.
- **Flashing.** This approximates WCAG 2.2 SC 2.3.1 (general flash). A
  *transition* is a monotonic change in relative luminance of at least 0.1
  where the darker state is below 0.8. More than 6 transitions (3 flashes)
  within any 30 frames is flagged, both full frame and per region of 2 x 2
  cells (about 1/12 of the screen).

The thresholds are heuristics calibrated on the LiDAR review render (see
docs/QUALITY_DIAGNOSTICS.md). Findings are advisory. Nothing is ever modified.
"""

from bisect import bisect_right
from operator import sub
from pathlib import Path
import subprocess

W, H = 54, 96
CELL_W, CELL_H = 9, 12
COLS, ROWS = W // CELL_W, H // CELL_H
SCALE = 1080 / W  # canvas px per analysed px

SPIKE_MIN = 6.0       # mean |delta| grey levels in a cell
SPIKE_RATIO = 3.0     # versus the larger neighbouring transition
SPIKE_FLOOR = 0.75    # neighbour floor so stillness does not divide by ~0
MOVING = 1.5          # neighbouring change that counts as ongoing motion
FLASH_DELTA = 0.1
FLASH_DARK = 0.8
FLASH_WINDOW = 30
FLASH_MAX_TRANSITIONS = 6
STEP_PERIOD = 10      # technical_diagram motor: 30 degrees every 10 frames


class FrameAnalysisError(RuntimeError):
    pass


def decode(video: Path, ffmpeg: str = "ffmpeg") -> list[bytes]:
    completed = subprocess.run([ffmpeg, "-v", "error", "-i", str(video), "-map", "0:v:0", "-vf",
                                f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"],
                               capture_output=True)
    if completed.returncode != 0:
        raise FrameAnalysisError("The video could not be decoded.")
    size = W * H
    data = completed.stdout
    if not data or len(data) % size:
        raise FrameAnalysisError("Decoded frame data is incomplete.")
    return [data[i:i + size] for i in range(0, len(data), size)]


CAPTION_ROWS = range(1320 // 20, 1580 // 20)  # catalog caption_reserved_area, analysed px
CAPTION_CELL0 = COLS * ROWS                      # caption cells follow the visual cells, one per column
N_CELLS = COLS * ROWS + COLS


def is_caption_cell(cell: int) -> bool:
    return cell >= CAPTION_CELL0


def _cell(x: int, y: int) -> int:
    return CAPTION_CELL0 + x // CELL_W if y in CAPTION_ROWS else (y // CELL_H) * COLS + x // CELL_W


_AREAS = [0] * N_CELLS
for _y in range(H):
    for _c in range(COLS):
        _AREAS[_cell(_c * CELL_W, _y)] += CELL_W


def cell_diffs(frames: list[bytes]) -> list[list[float]]:
    """diffs[i][cell] = mean |frame i - frame i-1| in that cell (row 0 is all zero).

    Visual cells exclude the caption band; captions get their own cells so
    supported caption page/word changes never mask or mimic visual defects."""
    out = [[0.0] * N_CELLS]
    for prev, cur in zip(frames, frames[1:]):
        sums = [0] * N_CELLS
        for y in range(H):
            base = y * W
            for col in range(COLS):
                s = base + col * CELL_W
                sums[_cell(col * CELL_W, y)] += sum(map(abs, map(sub, cur[s:s + CELL_W], prev[s:s + CELL_W])))
        out.append([v / a for v, a in zip(sums, _AREAS)])
    return out


def _linear(grey: float) -> float:
    v = grey / 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def region_luminance(frames: list[bytes]) -> dict[str, list[float]]:
    """Mean relative luminance per frame: full frame and 2 x 2-cell regions."""
    table = [_linear(g) for g in range(256)]
    regions: dict[str, list[float]] = {"full": []}
    rw, rh = CELL_W * 2, CELL_H * 2
    keys = [(rx, ry) for ry in range(H // rh) for rx in range(W // rw)]
    for key in keys:
        regions[f"r{key[1]}c{key[0]}"] = []
    for frame in frames:
        totals = {key: 0.0 for key in keys}
        for y in range(H):
            row = frame[y * W:(y + 1) * W]
            for rx in range(W // rw):
                totals[(rx, y // rh)] += sum(table[b] for b in row[rx * rw:(rx + 1) * rw])
        for key, total in totals.items():
            regions[f"r{key[1]}c{key[0]}"].append(total / (rw * rh))
        regions["full"].append(sum(totals.values()) / (W * H))
    return regions


def flash_transitions(series: list[float]) -> list[int]:
    """Frames at which a qualifying luminance transition completes."""
    out, anchor, direction = [], 0, 0
    for i in range(1, len(series)):
        step = series[i] - series[i - 1]
        sign = (step > 0) - (step < 0)
        if sign and direction and sign != direction:
            anchor = i - 1  # reversal: a new monotonic run starts at the extreme
        if sign:
            direction = sign
        delta = series[i] - series[anchor]
        if abs(delta) >= FLASH_DELTA and min(series[i], series[anchor]) < FLASH_DARK:
            out.append(i)
            anchor = i
    return out


def flash_windows(transitions: list[int]) -> list[tuple[int, int, int]]:
    """(start, end, count) for 30-frame windows exceeding three flashes; merged."""
    hits = []
    for k, frame in enumerate(transitions):
        j = bisect_right(transitions, frame + FLASH_WINDOW - 1)
        if j - k > FLASH_MAX_TRANSITIONS:
            hits.append((frame, transitions[j - 1], j - k))
    merged: list[tuple[int, int, int]] = []
    for start, end, count in hits:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]), max(count, merged[-1][2]))
        else:
            merged.append((start, end, count))
    return merged


def spikes(diffs: list[list[float]]) -> list[dict]:
    """Per-transition spike cells with local context."""
    out = []
    for i in range(1, len(diffs)):
        cells, moving = [], False
        for c in range(N_CELLS):
            here = diffs[i][c]
            if here < SPIKE_MIN:
                continue
            before = diffs[i - 1][c] if i > 1 else 0.0
            after = diffs[i + 1][c] if i + 1 < len(diffs) else 0.0
            if here >= SPIKE_RATIO * max(before, after, SPIKE_FLOOR):
                cells.append(c)
                moving |= max(before, after) > MOVING
        if cells:
            out.append({"frame": i, "cells": cells, "moving": moving, "peak": round(max(diffs[i][c] for c in cells), 2)})
    return out


def cells_rect(cells: list[int]) -> tuple[float, float, float, float]:
    """Canvas-pixel bounding box of visual cells (caption cells map to the caption band)."""
    boxes = []
    for c in cells:
        if is_caption_cell(c):
            x = (c - CAPTION_CELL0) * CELL_W * SCALE
            boxes.append((x, 1320.0, x + CELL_W * SCALE, 1580.0))
        else:
            x, y = (c % COLS) * CELL_W * SCALE, (c // COLS) * CELL_H * SCALE
            boxes.append((x, y, x + CELL_W * SCALE, y + CELL_H * SCALE))
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return x0, y0, max(b[2] for b in boxes) - x0, max(b[3] for b in boxes) - y0
