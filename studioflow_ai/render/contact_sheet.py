"""Whole-film contact sheets for any prepared production (Phase 5.6B.1). Read-only.

Samples representative frames across the whole production and tiles them into
labelled PNG pages, with a machine-readable `index.json`:

- ``per_beat`` (default): N frames per storyboard beat, at (k + 0.5) / N of
  the beat;
- ``every``: one frame every N frames.

Every tile is labelled with its beat ID (which carries the scene ID), frame
number and timestamp, and every page carries a header. Frames are decoded
from the rendered MP4 with FFmpeg. Labels use a built-in 5 x 7 pixel font, and
PNGs are written with zlib, so the sheet needs no new dependencies and no FFmpeg
text support. Nothing existing is ever overwritten.
"""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import zlib

from .production import PRODUCTION_SCHEMA

TILE_W, TILE_H = 216, 384          # 1/5 of 1080 x 1920
LABEL_H = 36
GAP = 8
HEADER_H = 52
BG = (11, 18, 32)
FG = (226, 232, 240)
ACCENT = (34, 211, 238)
CUT = (245, 158, 11)

# 5 x 7 glyphs, rows top to bottom ("#" = ink). Lower-case input is upper-cased.
_GLYPHS = {
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": [".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    "/": ["....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."],
    "#": [".#.#.", ".#.#.", "#####", ".#.#.", "#####", ".#.#.", ".#.#."],
    "(": ["...#.", "..#..", ".#...", ".#...", ".#...", "..#..", "...#."],
    ")": [".#...", "..#..", "...#.", "...#.", "...#.", "..#..", ".#..."],
    "|": ["..#..", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "_": [".....", ".....", ".....", ".....", ".....", ".....", "#####"],
    " ": ["....."] * 7,
}


class ContactSheetError(ValueError):
    pass


class Canvas:
    def __init__(self, width: int, height: int, color=BG):
        self.width, self.height = width, height
        self.pixels = bytearray(bytes(color) * (width * height))

    def fill(self, x: int, y: int, w: int, h: int, color) -> None:
        row = bytes(color) * w
        for yy in range(max(0, y), min(self.height, y + h)):
            start = (yy * self.width + x) * 3
            self.pixels[start:start + 3 * w] = row

    def paste_rgb(self, x: int, y: int, w: int, h: int, data: bytes) -> None:
        for yy in range(h):
            start = ((y + yy) * self.width + x) * 3
            self.pixels[start:start + 3 * w] = data[yy * w * 3:(yy + 1) * w * 3]

    def text(self, x: int, y: int, text: str, color=FG, scale: int = 2, max_width: int | None = None) -> None:
        advance = 6 * scale
        if max_width is not None and len(text) * advance > max_width:
            text = text[: max(1, max_width // advance - 1)] + "."
        for k, ch in enumerate(text.upper()):
            glyph = _GLYPHS.get(ch, _GLYPHS["#"])
            for gy, line in enumerate(glyph):
                for gx, cell in enumerate(line):
                    if cell == "#":
                        self.fill(x + k * advance + gx * scale, y + gy * scale, scale, scale, color)

    def png(self) -> bytes:
        raw = b"".join(b"\x00" + bytes(self.pixels[y * self.width * 3:(y + 1) * self.width * 3]) for y in range(self.height))

        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def sample_frames(manifest: dict, *, per_beat: int | None = 2, every: int | None = None) -> list[dict]:
    """Representative frames with scene/beat identity, in film order, de-duplicated."""
    fps = manifest["video"]["fps"]
    rows = []
    if every is not None:
        if every < 1:
            raise ContactSheetError("--every must be at least 1.")
        frames = [*range(0, manifest["video"]["duration_in_frames"], every), *(s["start_frame"] for s in manifest["scenes"])]
    else:
        if per_beat is None or not 1 <= per_beat <= 12:
            raise ContactSheetError("--per-beat must be between 1 and 12.")
        frames = [b["start_frame"] + min(b["end_frame"] - b["start_frame"] - 1,
                                         int((k + 0.5) * (b["end_frame"] - b["start_frame"]) / per_beat))
                  for s in manifest["scenes"] for b in s["beats"] for k in range(per_beat)]
    cuts = {s["start_frame"] for s in manifest["scenes"]}
    for frame in sorted(set(frames)):
        scene = next(s for s in manifest["scenes"] if s["start_frame"] <= frame < s["end_frame"])
        beat = next(b for b in scene["beats"] if b["start_frame"] <= frame < b["end_frame"])
        rows.append({"frame": frame, "timestamp_s": round(frame / fps, 3), "scene_id": scene["scene_id"],
                     "beat_id": beat["beat_id"], "beat_progress": round((frame - beat["start_frame"]) /
                                                                         (beat["end_frame"] - beat["start_frame"]), 3),
                     "scene_start": frame in cuts})
    return rows


def extract_tiles(video: Path, frames: list[int], ffmpeg: str = "ffmpeg") -> list[bytes]:
    """RGB tiles (TILE_W x TILE_H) for the given decoded frame numbers, in order."""
    out, size = [], TILE_W * TILE_H * 3
    for chunk_start in range(0, len(frames), 100):  # keep the select expression short
        part = frames[chunk_start:chunk_start + 100]
        expression = "+".join(f"eq(n\\,{f})" for f in part)
        completed = subprocess.run([ffmpeg, "-v", "error", "-i", str(video), "-map", "0:v:0", "-vf",
                                    f"select='{expression}',scale={TILE_W}:{TILE_H}:flags=area,format=rgb24",
                                    "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True)
        data = completed.stdout
        if completed.returncode != 0 or len(data) != size * len(part):
            raise ContactSheetError("Frames could not be extracted from the video.")
        out += [data[i:i + size] for i in range(0, len(data), size)]
    return out


def _count_frames(video: Path) -> int:
    completed = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                                "stream=nb_read_packets", "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    try:
        return int(completed.stdout.strip())
    except ValueError:
        raise ContactSheetError("The video could not be probed.") from None


def build_contact_sheet(video: Path, manifest_file: Path, output_dir: Path, *, per_beat: int | None = 2,
                        every: int | None = None, columns: int = 6, rows_per_page: int = 6) -> dict:
    video, manifest_file, output_dir = Path(video), Path(manifest_file), Path(output_dir)
    manifest = json.loads(manifest_file.read_text("utf-8"))
    if manifest.get("schema") != PRODUCTION_SCHEMA:
        raise ContactSheetError("Not a prepared production manifest.")
    if not 1 <= columns <= 12 or not 1 <= rows_per_page <= 12:
        raise ContactSheetError("Columns and rows per page must be between 1 and 12.")
    if output_dir.exists():
        raise ContactSheetError("The output folder already exists; nothing was overwritten.")
    total = manifest["video"]["duration_in_frames"]
    if _count_frames(video) != total:
        raise ContactSheetError("The video's frame count does not match the production manifest.")
    samples = sample_frames(manifest, per_beat=None if every else per_beat, every=every)
    tiles = extract_tiles(video, [s["frame"] for s in samples])
    per_page = columns * rows_per_page
    pages = [samples[i:i + per_page] for i in range(0, len(samples), per_page)]
    production = manifest["production"]["production_id"]
    output_dir.mkdir(parents=True)
    page_files = []
    for p, page in enumerate(pages, start=1):
        rows = (len(page) + columns - 1) // columns
        canvas = Canvas(GAP + columns * (TILE_W + GAP), HEADER_H + rows * (TILE_H + LABEL_H + GAP) + GAP)
        canvas.text(GAP, 10, f"PRODUCTION {production[:8]}  {manifest['identity']['project_id'][:8]}", ACCENT, 2)
        canvas.text(GAP, 30, f"PAGE {p}/{len(pages)}  FRAMES {page[0]['frame']}-{page[-1]['frame']} OF {total}  "
                             f"{manifest['video']['fps']} FPS", FG, 2)
        for k, sample in enumerate(page):
            col, row = k % columns, k // columns
            x, y = GAP + col * (TILE_W + GAP), HEADER_H + row * (TILE_H + LABEL_H + GAP)
            canvas.paste_rgb(x, y, TILE_W, TILE_H, tiles[(p - 1) * per_page + k])
            if sample["scene_start"]:
                canvas.fill(x, y, TILE_W, 4, CUT)
            canvas.text(x + 2, y + TILE_H + 3, sample["beat_id"], ACCENT, 2, TILE_W - 4)
            canvas.text(x + 2, y + TILE_H + 19, f"F{sample['frame']}  {sample['timestamp_s']:.2f}S", FG, 2, TILE_W - 4)
            sample.update({"page": p, "row": row, "column": col})
        name = f"contact-sheet-{p:02d}.png"
        (output_dir / name).write_bytes(canvas.png())
        page_files.append(name)
    index = {"schema": "studioflow.contact-sheet.v1", "created_at": datetime.now(timezone.utc).isoformat(),
             "video": {"path": str(video.resolve()), "sha256": sha256(video.read_bytes()).hexdigest(), "frames": total},
             "manifest": {"path": str(manifest_file.resolve()), "sha256": sha256(manifest_file.read_bytes()).hexdigest()},
             "identity": manifest["identity"], "production_id": production,
             "sampling": {"mode": "every" if every else "per_beat", "every": every, "per_beat": None if every else per_beat},
             "layout": {"columns": columns, "rows_per_page": rows_per_page, "tile": [TILE_W, TILE_H],
                        "scene_start_marker": "amber bar on the tile's top edge"},
             "pages": page_files, "tiles": samples}
    (output_dir / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return index
