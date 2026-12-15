"""Advisory creative heuristics; no timing, identity or composition mutations."""
from dataclasses import asdict, dataclass
import math
import re

from .collisions import beat_windows, presence, regions, step_window


def tokens(text):
    return re.findall(r"[\w]+", text.casefold())


@dataclass(frozen=True)
class CreativeThresholds:
    mention_gap_seconds: float = 1.5
    reading_words_per_second: float = 3.0
    reading_base_seconds: float = 0.5
    minimum_hold_seconds: float = 1.0
    parked_seconds: float = 3.0
    start_delay_seconds: float = 1.0
    max_text_blocks: int = 4
    max_headings: int = 1
    unused_vertical_fraction: float = 0.65
    position_change_fraction: float = 0.4
    label_distance_px: float = 240.0

    def __post_init__(self):
        for key, value in asdict(self).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid creative threshold: {key}")
        if self.unused_vertical_fraction >= 1 or self.position_change_fraction >= 1:
            raise ValueError("Creative fractions must be below one")
        if type(self.max_text_blocks) is not int or type(self.max_headings) is not int:
            raise ValueError("Creative block thresholds must be integers")


def creative_findings(composition, outline, manifest, *, bindings=(), thresholds=None):
    """bindings: explicit scene_id/object_key/element_id records; never inferred from text."""
    t = thresholds or CreativeThresholds()
    fps = manifest['video']['fps']
    windows = beat_windows(outline)
    rows = {s['scene_id']: s for s in manifest['scenes']}
    out = []

    def add(code, scene, elements, interval, reason, suggestion, confidence='uncertain', severity='low'):
        out.append(dict(code=code, severity=severity, confidence=confidence, scene_id=scene,
                        element_ids=elements, scene_frames=[round(interval[0], 2), round(interval[1], 2)],
                        reason=reason, suggestion=suggestion))

    for scene in composition.scenes:
        row, beats = rows[scene.scene_id], windows[scene.scene_id]
        end = max(b for a, b in beats.values())
        entries, activity = [], []
        for e in scene.elements:
            p = presence(e, beats)
            labels = list(dict.fromkeys(r.label for r in regions(e) if r.kind == 'text' and r.label and r.precision != 'coarse'))
            count = sum(len(tokens(s)) for s in labels)
            required = max(t.minimum_hold_seconds, t.reading_base_seconds + count / t.reading_words_per_second)
            if labels:
                entries.append((e, p, count, required))
                hold = max(0, p.leaving - p.settled) / fps
                if hold < required:
                    add('insufficient_readable_hold', scene.scene_id, [e.element_id], (p.settled, max(p.settled, p.leaving)),
                        f'{count} words have {hold:.2f}s settled hold; heuristic needs {required:.2f}s.',
                        'Reveal earlier or shorten the visible wording through a reviewed edit.', 'likely')
                visible = max(0, p.end - p.start) / fps
                if count > visible * t.reading_words_per_second:
                    add('too_many_words_for_duration', scene.scene_id, [e.element_id], (p.start, p.end),
                        f'{count} words exceed the reading allowance for {visible:.2f}s including fades.',
                        'Reduce competing text or allocate more of the existing beat to reading.')
            for step in e.animations:
                if step.operation != 'exit':
                    activity.append(step_window(step, beats))
            # Match complete label token sequences, never individual narration words.
            words = [w for c in manifest.get('captions', {}).get('items', []) for w in c.get('words', [])
                     if row['start_frame'] <= w['start_seconds'] * fps < row['end_frame']]
            stream = [(token, w) for w in words for token in tokens(w.get('text', ''))]
            for label in labels:
                phrase = tokens(label)
                if not phrase or (len(phrase) == 1 and len(phrase[0]) < 5):
                    continue
                matches = [i for i in range(len(stream) - len(phrase) + 1)
                           if [a for a, _ in stream[i:i+len(phrase)]] == phrase]
                if not matches:
                    continue
                i = matches[0]
                mention = stream[i][1]['start_seconds'] * fps - row['start_frame']
                gap = (p.start - mention) / fps
                confidence = 'likely' if all(w.get('timing_source') == 'recognized' for _, w in stream[i:i+len(phrase)]) else 'uncertain'
                if abs(gap) > t.mention_gap_seconds:
                    add('reveal_far_from_mention', scene.scene_id, [e.element_id], (min(p.start, mention), max(p.start, mention)),
                        f'Exact label match is revealed {abs(gap):.2f}s {"after" if gap > 0 else "before"} its first mention in this scene.',
                        'Align the meaningful reveal with the matching narrated phrase inside the existing beat.', confidence)
            if labels and (end - p.settled) / fps < required:
                add('late_reveal_for_comprehension', scene.scene_id, [e.element_id], (p.settled, end),
                    'The scene ends before the estimated reading interval after this reveal.',
                    'Finish the entrance earlier within the storyboard timing.')
        if activity:
            first, last = min(a for a, b in activity), max(b for a, b in activity)
            narration_start = max(0, row.get('narration_start_seconds', row['start_frame']/fps)*fps-row['start_frame'])
            if first - narration_start > t.start_delay_seconds * fps:
                add('delayed_visual_activity', scene.scene_id, [], (narration_start, first),
                    f'Visual activity starts {(first-narration_start)/fps:.2f}s after narration.',
                    'Begin an explanatory entrance or action nearer the narrated introduction.')
            reading_end = max((p.settled + required*fps for e,p,count,required in entries), default=last)
            park = max(last, reading_end)
            narration_end = min(end, row.get('narration_end_seconds', row['end_frame']/fps)*fps-row['start_frame'])
            if narration_end - park > t.parked_seconds*fps:
                add('parked_scene', scene.scene_id, [], (park, narration_end),
                    f'No declared meaningful animation for {(narration_end-park)/fps:.2f}s after reading allowance.',
                    'Consider a relevant progressive reveal within existing beat windows; a deliberate hold may be appropriate.')
        # Sweep settled intervals, not whole-beat presence; whitespace alone never warns.
        seen = set()
        for frame in sorted({p.settled for e,p,c,r in entries}):
            active = [(e,p,c,r) for e,p,c,r in entries if p.settled <= frame < p.leaving]
            headings = [e for e,p,c,r in active if e.component.type == 'animated_text' and e.component.text_style in {'display','heading'}]
            ids = [e.element_id for e,p,c,r in active]
            until = min((p.leaving for e,p,c,r in active), default=frame)
            for code, condition, reason, suggestion in [
                ('excessive_text_blocks', len(active)>t.max_text_blocks, 'Too many simultaneous text-bearing elements.', 'Stagger text reveals or simplify the information shown at once.'),
                ('competing_headings', len(headings)>t.max_headings, 'Multiple simultaneous large headings compete for attention.', 'Keep one primary heading and subordinate supporting labels.'),
                ('weak_visual_hierarchy', len(active)>t.max_text_blocks and not headings, 'Many text blocks have no clear primary heading.', 'Emphasize the main idea and reduce peer-level supporting text.')]:
                signature=(code,tuple(ids))
                if condition and signature not in seen:
                    seen.add(signature); add(code,scene.scene_id,ids,(frame,until),reason,suggestion)
            if len(active)>t.max_text_blocks:
                safe = manifest.get('safe_areas',{}).get('content', {'y':220,'height':1060})
                span = max(e.box.y+e.box.height for e,p,c,r in active)-min(e.box.y for e,p,c,r in active)
                if 1-span/safe['height'] > t.unused_vertical_fraction and ('vertical',tuple(ids)) not in seen:
                    seen.add(('vertical',tuple(ids)))
                    add('crowded_with_unused_vertical_space',scene.scene_id,ids,(frame,until),
                        'Simultaneous text is clustered while most vertical safe-area height is unused.',
                        'Redistribute supporting labels within the safe area; preserve intentional whitespace.')
        graphics=[e for e in scene.elements if e.component.type != 'animated_text']
        for e,p,c,r in entries:
            if e.component.type != 'animated_text' or e.component.text_style != 'body' or c>5 or not graphics:
                continue
            near=[g for g in graphics if max(p.start,presence(g,beats).start)<min(p.end,presence(g,beats).end)]
            if near and min(math.hypot(e.box.x+e.box.width/2-g.box.x-g.box.width/2,
                                      e.box.y+e.box.height/2-g.box.y-g.box.height/2) for g in near)>t.label_distance_px:
                add('label_far_from_graphic',scene.scene_id,[e.element_id],(p.settled,p.leaving),
                    'Short body text is far from every co-visible graphic; its target is unknown.',
                    'If this is an object label, place it nearer its target.', 'uncertain')

    previous={}
    for scene in composition.scenes:
        elements={e.element_id:e for e in scene.elements}
        grouped={}
        for b in bindings:
            if b['scene_id']==scene.scene_id:
                grouped.setdefault(b['object_key'],[]).append(b['element_id'])
        for key, ids in sorted(grouped.items()):
            overlapping = [(a, b) for n, a in enumerate(ids) for b in ids[n+1:]
                           if a != b and a in elements and b in elements
                           and max(presence(elements[a], windows[scene.scene_id]).start,
                                   presence(elements[b], windows[scene.scene_id]).start)
                           < min(presence(elements[a], windows[scene.scene_id]).end,
                                 presence(elements[b], windows[scene.scene_id]).end)]
            if overlapping:
                kinds = {elements[i].component.type for i in ids}
                add('contradictory_recurring_representation' if len(kinds)>1 else 'repeated_recurring_representation',
                    scene.scene_id, ids, (0,1), f'Explicit object key {key} has multiple simultaneous representations.',
                    'Confirm these represent one object deliberately; otherwise consolidate or correct bindings.')
            if len(ids)!=1 or ids[0] not in elements:
                add('ambiguous_recurring_object',scene.scene_id,[i for i in ids if i in elements],(0,1),
                    f'Explicit object key {key} has missing or multiple targets; comparison skipped.',
                    'Review the recurring-object bindings before comparing appearance.')
                continue
            e=elements[ids[0]]; c=e.component.model_dump(mode='json')
            labels=tuple(r.label for r in regions(e) if r.kind=='text' and r.label and r.role!='tag')
            colors=tuple(sorted((k,v) for k,v in c.items() if k.endswith('color_role')))
            shape=(c['type'],tuple((p['part_id'],p['kind']) for p in c.get('parts',[])))
            center=(e.box.x+e.box.width/2,e.box.y+e.box.height/2)
            if key in previous:
                old=previous[key]
                for code,condition,reason in [
                    ('recurring_label_changed',labels!=old[0],'The explicitly bound object has different visible labels.'),
                    ('recurring_color_changed',colors!=old[1],'The explicitly bound object changes color roles.'),
                    ('recurring_identity_changed',shape!=old[2],'The explicitly bound object changes component or part identity.'),
                    ('recurring_position_changed',math.dist(center,old[3])>t.position_change_fraction*1060,'The explicitly bound object moves substantially between scenes; intent is unknown.')]:
                    if condition:add(code,scene.scene_id,[e.element_id],(0,1),f'{key}: {reason}',
                                     'Confirm the change is intentional; otherwise preserve the recurring identity.',
                                     'uncertain' if code.endswith('position_changed') else 'likely')
            previous[key]=(labels,colors,shape,center)
    return out
