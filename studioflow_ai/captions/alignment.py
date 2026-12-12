"""Deterministic alignment of recognized words to the approved script, grouping, SRT.

The approved script is authoritative: every caption word is a verbatim script token.
Recognized words supply timing only. Matching is character-level on normalized text,
so splits and merges ("G-code"/"G code", "XYZ"/"X Y Z", "G-one"/"G1") still align.
"""

from dataclasses import dataclass
from difflib import SequenceMatcher
import math
import re
from uuid import UUID

from .contracts import AlignmentWarning, Caption, CaptionGrouping, CaptionWord, TimingSource
from .recognizer import CaptionError, RecognizedWord


DIGIT_WORDS = dict(zip("0123456789", ("zero", "one", "two", "three", "four", "five", "six",
                                      "seven", "eight", "nine")))
SENTENCE_END = re.compile(r"[.?!][\"'”’)]*$")
CLAUSE_END = re.compile(r"[,;:—–][\"'”’)]*$")
FPS = 30


def normalize(token: str) -> str:
    """Lowercase letters/digits only; digits spelled out so "G1" matches "G-one"."""
    text = token.lower().replace("’", "'")
    return "".join(DIGIT_WORDS.get(char, char) for char in text if char.isalnum())


def script_tokens(text: str) -> list[str]:
    """Whitespace tokens; punctuation-only tokens (e.g. a dash) join the previous word."""
    tokens: list[str] = []
    for raw in text.split():
        if not normalize(raw) and tokens:
            tokens[-1] = f"{tokens[-1]} {raw}"
        elif tokens and not normalize(tokens[-1]):
            tokens[-1] = f"{tokens[-1]} {raw}"
        else:
            tokens.append(raw)
    if not tokens or not any(normalize(token) for token in tokens):
        raise CaptionError("A narration segment has no speakable words.")
    return tokens


@dataclass(frozen=True)
class AlignedWord:
    text: str
    start: float
    end: float
    source: TimingSource
    confidence: float | None
    recognized_text: str | None


@dataclass(frozen=True)
class SegmentResult:
    words: list[AlignedWord]
    warnings: list[AlignmentWarning]
    recognized_word_count: int


def _char_times(words: list[RecognizedWord]) -> tuple[str, list[tuple[int, float, float]]]:
    chars, times = [], []
    for index, word in enumerate(words):
        norm = normalize(word.text)
        span = max(word.end - word.start, 0.0)
        for k, char in enumerate(norm):
            chars.append(char)
            times.append((index, word.start + span * k / len(norm), word.start + span * (k + 1) / len(norm)))
    return "".join(chars), times


def align_segment(
    segment_id: UUID, text: str, recognized: list[RecognizedWord], duration: float,
    *, low_confidence: float = 0.5,
) -> SegmentResult:
    """Times are relative to the segment audio and clamped to [0, duration]."""
    tokens = script_tokens(text)
    norms = [normalize(token) for token in tokens]
    recognized = [word for word in recognized if normalize(word.text)]
    warnings: list[AlignmentWarning] = []

    def warn(kind, detail, script=None, heard=None):
        warnings.append(AlignmentWarning(kind=kind, segment_id=segment_id, script_text=script,
                                         recognized_text=heard, detail=detail))

    script_str = "".join(norms)
    owner = [i for i, norm in enumerate(norms) for _ in norm]
    rec_str, rec_times = _char_times(recognized)
    matched: dict[int, list[int]] = {}
    for block in SequenceMatcher(None, script_str, rec_str, autojunk=False).get_matching_blocks():
        for offset in range(block.size):
            matched.setdefault(owner[block.a + offset], []).append(block.b + offset)

    slots: list[AlignedWord | None] = []
    for index, (token, norm) in enumerate(zip(tokens, norms)):
        hits = matched.get(index, [])
        ratio = len(hits) / len(norm) if norm else 0.0
        if ratio < 0.5:
            slots.append(None)
            continue
        sources = sorted({rec_times[j][0] for j in hits})
        probabilities = [recognized[i].probability for i in sources if recognized[i].probability is not None]
        slots.append(AlignedWord(
            text=token, start=rec_times[hits[0]][1], end=rec_times[hits[-1]][2],
            source="recognized" if ratio == 1 else "partial_match",
            confidence=min(max(min(probabilities), 0.0), 1.0) if probabilities else None,
            recognized_text=" ".join(recognized[i].text for i in sources),
        ))

    # Interpolate unmatched runs between neighbouring anchors, weighted by length.
    words: list[AlignedWord] = []
    index = 0
    while index < len(slots):
        if slots[index] is not None:
            words.append(slots[index])
            index += 1
            continue
        run_end = index
        while run_end < len(slots) and slots[run_end] is None:
            run_end += 1
        left = words[-1].end if words else 0.0
        right = slots[run_end].start if run_end < len(slots) else duration
        right = max(right, left)
        weights = [max(len(norms[i]), 1) for i in range(index, run_end)]
        cursor = left
        for i, weight in zip(range(index, run_end), weights):
            step = (right - left) * weight / sum(weights)
            words.append(AlignedWord(tokens[i], cursor, cursor + step, "interpolated", None, None))
            cursor += step
        index = run_end

    adjusted, previous, fixed = 0, 0.0, []
    for word in words:
        start = min(max(word.start, previous, 0.0), duration)
        end = min(max(word.end, start), duration)
        if (start, end) != (word.start, word.end):
            adjusted += 1
        fixed.append(AlignedWord(word.text, start, end, word.source, word.confidence, word.recognized_text))
        previous = end
    words = fixed

    if not recognized:
        warn("segment_not_recognized", "No words were recognized; all timings are estimated.")
    interpolated = [w.text for w in words if w.source == "interpolated"]
    if interpolated and recognized:
        warn("interpolated_timing", f"{len(interpolated)} word(s) have estimated timing.",
             script=" ".join(interpolated))
    low = [w.text for w in words if w.confidence is not None and w.confidence < low_confidence]
    if low:
        warn("low_confidence", f"{len(low)} word(s) below {low_confidence:g} recognition probability.",
             script=" ".join(low))
    if adjusted:
        warn("timing_adjusted", f"{adjusted} word time(s) were clamped to stay ordered and in range.")

    # Word-level report; splits/merges with identical letters are equivalent.
    heard = [normalize(w.text) for w in recognized]
    for op, a1, a2, b1, b2 in SequenceMatcher(None, norms, heard, autojunk=False).get_opcodes():
        if op == "equal" or "".join(norms[a1:a2]) == "".join(heard[b1:b2]):
            continue
        script_text = " ".join(tokens[a1:a2]) or None
        heard_text = " ".join(w.text for w in recognized[b1:b2]) or None
        if op == "insert":
            warn("extra_recognized_words", "Recognized words not in the approved script (not captioned).",
                 heard=heard_text)
        elif recognized:
            warn("recognition_mismatch", "Recognition differs from the approved script; script text is kept.",
                 script=script_text, heard=heard_text)
    return SegmentResult(words, warnings, len(recognized))


# ------------------------------------------------------------------ grouping

def wrap(words: list[str], max_line_chars: int, max_lines: int) -> list[str] | None:
    """Balanced wrapping into at most max_lines lines, or None if it cannot fit."""
    text = " ".join(words)
    if len(text) <= max_line_chars or len(words) == 1:
        return [text]
    if max_lines < 2:
        return None
    best = None
    for cut in range(1, len(words)):
        lines = [" ".join(words[:cut]), " ".join(words[cut:])]
        if max(map(len, lines)) <= max_line_chars and (best is None or max(map(len, lines)) < max(map(len, best))):
            best = lines
    return best


def group_words(texts: list[str], grouping: CaptionGrouping, max_lines: int) -> list[list[int]]:
    """Indices of readable caption groups within one segment (never across segments)."""
    groups, current = [], []
    for index, text in enumerate(texts):
        candidate = current + [index]
        if current and (len(candidate) > grouping.max_words or wrap(
                [texts[i] for i in candidate], grouping.max_line_chars, max_lines) is None):
            groups.append(current)
            candidate = [index]
        current = candidate
        if SENTENCE_END.search(text) or (len(current) >= grouping.min_words and CLAUSE_END.search(text)):
            groups.append(current)
            current = []
    if current:
        groups.append(current)

    def fits(group):
        return len(group) <= grouping.max_words and wrap(
            [texts[i] for i in group], grouping.max_line_chars, max_lines) is not None

    # Avoid orphans: merge a short group into its predecessor, or borrow words from it.
    index = 1
    while index < len(groups):
        previous, short = groups[index - 1], groups[index]
        if len(short) < grouping.min_words:
            if fits(previous + short):
                groups[index - 1:index + 1] = [previous + short]
                continue
            while (len(short) < grouping.min_words and len(previous) > grouping.min_words
                   and fits([previous[-1]] + short)):
                short.insert(0, previous.pop())
        index += 1
    if len(groups) > 1 and len(groups[0]) < grouping.min_words and fits(groups[0] + groups[1]):
        groups[:2] = [groups[0] + groups[1]]
    return groups


def build_captions(
    segments: list[tuple[UUID, int, float, list[AlignedWord]]], grouping: CaptionGrouping,
    *, max_lines: int, duration: float,
) -> list[Caption]:
    """segments: (segment_id, order, global offset, words). Returns non-overlapping captions."""
    planned = []
    word_index = 0
    for segment_id, order, offset, words in segments:
        texts = [word.text for word in words]
        for group in group_words(texts, grouping, max_lines):
            caption_words = [CaptionWord(
                index=word_index + i, text=words[i].text,
                start_seconds=round(min(offset + words[i].start, duration), 3),
                end_seconds=round(min(offset + words[i].end, duration), 3),
                timing_source=words[i].source, confidence=words[i].confidence,
                recognized_text=words[i].recognized_text,
            ) for i in group]
            planned.append((segment_id, order, caption_words,
                            wrap([words[i].text for i in group], grouping.max_line_chars, max_lines)))
        word_index += len(words)

    captions, total_frames = [], math.ceil(round(duration * FPS, 6))
    previous_end, previous_frame = 0.0, 0
    for number, (segment_id, order, words, lines) in enumerate(planned, start=1):
        next_start = planned[number][2][0].start_seconds if number < len(planned) else duration
        start = max(words[0].start_seconds, previous_end)
        end = max(words[-1].end_seconds + grouping.hold_seconds, start + grouping.min_display_seconds)
        end = min(end, next_start, duration)
        if end <= start:
            end = min(start + 1 / FPS, duration)
        if end <= start:
            raise CaptionError("Caption timing collapsed; no captions were saved.")
        start_frame = max(round(start * FPS), previous_frame)
        end_frame = min(max(round(end * FPS), start_frame + 1), total_frames)
        if end_frame <= start_frame:
            raise CaptionError("Caption timing collapsed; no captions were saved.")
        # A clamped first word must not start before its caption.
        words = [word if word.start_seconds >= start else word.model_copy(update={
            "start_seconds": round(start, 3), "end_seconds": round(max(word.end_seconds, start), 3)})
            for word in words]
        sources = {word.timing_source for word in words}
        captions.append(Caption(
            caption_id=f"cap-{number:03d}", sequence_order=number, segment_id=segment_id,
            segment_order=order, text=" ".join(word.text for word in words), lines=tuple(lines),
            start_seconds=round(start, 3), end_seconds=round(end, 3), start_frame=start_frame,
            end_frame=end_frame, words=tuple(words),
            timing_source=("recognized" if sources == {"recognized"} else
                           "estimated" if sources == {"interpolated"} else "mixed"),
        ))
        previous_end, previous_frame = round(end, 3), end_frame
    return captions


def _timestamp(seconds: float) -> str:
    millis = round(seconds * 1000)
    hours, rest = divmod(millis, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def to_srt(captions: list[Caption]) -> str:
    blocks = [f"{c.sequence_order}\n{_timestamp(c.start_seconds)} --> {_timestamp(c.end_seconds)}\n"
              + "\n".join(c.lines) for c in captions]
    return "\n\n".join(blocks) + "\n"
