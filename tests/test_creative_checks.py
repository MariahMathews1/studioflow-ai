"""Synthetic creative diagnostics; no provider, media or production mutations."""
from copy import deepcopy
import json
import unittest
import tempfile
from pathlib import Path
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.scene_workflow import run_scenes, assemble_saved
from studioflow_ai.visual.scene_agent import RecurringGraphic
from studioflow_ai.visual.service import load_result
from studioflow_ai.render.quality_report import build_quality_report

from test_quality_diagnostics import fixture, text, step, manifest_for, codes, marker
from studioflow_ai.visual.creative_checks import CreativeThresholds, creative_findings
from studioflow_ai.visual.scene_agent import SceneOperation, SceneRequest, SceneCompositionAgent, SCENE_GUIDANCE_VERSION, build_scene_request
from studioflow_ai.visual.demo import demo_inputs
from studioflow_ai.providers import MockAIProvider
from scripts.visual_scenes import mock_content


class CreativeChecksTests(unittest.TestCase):
    def run_checks(self, elements, *, mention=None, duration_beats=6, bindings=(), second=None, thresholds=None):
        comp, outline = fixture(elements, *([second] if second else []), beats_per_scene=duration_beats)
        manifest = manifest_for(comp, outline)
        if mention is not None:
            manifest['captions']['items'] = [{'words':[{'text':'Signal travels', 'start_seconds':mention, 'end_seconds':mention+.5, 'timing_source':'recognized'}]}]
        before=comp.model_dump_json(), outline.model_dump_json(), deepcopy(manifest)
        found=creative_findings(comp,outline,manifest,bindings=bindings,thresholds=thresholds)
        self.assertEqual(before,(comp.model_dump_json(),outline.model_dump_json(),manifest))
        return found

    def element(self, start=0, end=.2, **kwargs):
        return text('a',1,[step('enter',start,end)],**kwargs)

    def test_early_late_and_synchronized_reveal(self):
        early=self.run_checks([self.element()],mention=4)
        self.assertIn('reveal_far_from_mention',codes(early))
        late=self.run_checks([text('a',1,[step('enter',0,.2,'scene-01-beat-04')])],mention=.5)
        self.assertIn('reveal_far_from_mention',codes(late))
        self.assertNotIn('reveal_far_from_mention',codes(self.run_checks([self.element()],mention=.1)))
        self.assertNotIn('reveal_far_from_mention',codes(self.run_checks([self.element()],mention=None)))

    def test_late_reveal_and_delayed_activity(self):
        found=self.run_checks([text('a',1,[step('enter',.8,1,'scene-01-beat-06')])])
        self.assertIn('late_reveal_for_comprehension',codes(found))
        self.assertIn('delayed_visual_activity',codes(found))

    def test_insufficient_and_adequate_reading_time(self):
        short=text('a',1,[step('enter',0,.2),step('exit',.3,.4)],text_value='A few words need time to read')
        self.assertIn('insufficient_readable_hold',codes(self.run_checks([short])))
        self.assertIn('too_many_words_for_duration',codes(self.run_checks([short])))
        self.assertNotIn('insufficient_readable_hold',codes(self.run_checks([self.element()])))

    def test_crowding_headings_and_unused_vertical_space(self):
        elements=[text(f't{i}',i,[step('enter',0,.2)],y=400,height=100) for i in range(5)]
        found=codes(self.run_checks(elements))
        self.assertIn('excessive_text_blocks',found)
        self.assertIn('competing_headings',found)
        self.assertIn('crowded_with_unused_vertical_space',found)
        for e in elements:e['component']['text_style']='body'
        self.assertIn('weak_visual_hierarchy',codes(self.run_checks(elements)))

    def test_whitespace_alone_does_not_warn(self):
        self.assertNotIn('crowded_with_unused_vertical_space',codes(self.run_checks([self.element(y=600)])))

    def test_disjoint_text_windows_are_not_crowding(self):
        elements=[text(f't{i}',i,[step('enter',0,.1,f'scene-01-beat-{i+1:02d}'),step('exit',.8,1,f'scene-01-beat-{i+1:02d}')]) for i in range(5)]
        self.assertNotIn('excessive_text_blocks',codes(self.run_checks(elements)))

    def test_static_scene_and_reading_allowance(self):
        self.assertIn('parked_scene',codes(self.run_checks([self.element()])))
        self.assertNotIn('parked_scene',codes(self.run_checks([self.element()],duration_beats=1)))

    def test_recurring_objects_and_ambiguous_matches(self):
        binding=[dict(scene_id=f'scene-{i:02d}',object_key='signal',element_id='a') for i in (1,2)]
        stable=self.run_checks([self.element()],second=[self.element()],bindings=binding)
        self.assertFalse([f for f in stable if f['code'].startswith('recurring_')])
        changed=self.element(y=1000,text_value='Changed signal')
        found=codes(self.run_checks([self.element(y=300)],second=[changed],bindings=binding))
        self.assertIn('recurring_label_changed',found)
        self.assertIn('recurring_position_changed',found)
        self.assertFalse([f for f in self.run_checks([self.element()],second=[changed]) if f['code'].startswith('recurring_')])
        ambiguous=self.run_checks([self.element()],bindings=[binding[0],binding[0]])
        self.assertIn('ambiguous_recurring_object',codes(ambiguous))
        self.assertEqual(next(f for f in ambiguous if f['code']=='ambiguous_recurring_object')['confidence'],'uncertain')

    def test_explicit_color_and_identity_change(self):
        a=marker('a',1,[(0,0),(1,1)],[step('enter',0,.2)])
        b=deepcopy(a); b['component']['color_role']='secondary'
        bindings=[dict(scene_id=f'scene-{i:02d}',object_key='pulse',element_id='a') for i in (1,2)]
        self.assertIn('recurring_color_changed',codes(self.run_checks([a],second=[b],bindings=bindings)))
        self.assertIn('recurring_identity_changed',codes(self.run_checks([a],second=[self.element()],bindings=bindings)))

    def test_duplicate_and_contradictory_explicit_representations(self):
        b=self.element();b['element_id']='b'
        binds=[dict(scene_id='scene-01',object_key='pulse',element_id=i) for i in ('a','b')]
        self.assertIn('repeated_recurring_representation',codes(self.run_checks([self.element(),b],bindings=binds)))
        b=marker('b',2,[(0,0),(1,1)],[step('enter',0,.2)])
        self.assertIn('contradictory_recurring_representation',codes(self.run_checks([self.element(),b],bindings=binds)))

    def test_explicit_representations_in_separate_windows_are_not_duplicates(self):
        a=text('a',1,[step('enter',0,.1),step('exit',.3,.4)])
        b=text('b',2,[step('enter',.5,.6)])
        binds=[dict(scene_id='scene-01',object_key='pulse',element_id=i) for i in ('a','b')]
        found=codes(self.run_checks([a,b],bindings=binds))
        self.assertNotIn('repeated_recurring_representation',found)
        self.assertIn('ambiguous_recurring_object',found)

    def test_report_recovers_validated_binding_history(self):
        request,_=demo_inputs(scene_count=6)
        operation=SceneOperation(request=request,recurring_objects=(
            RecurringGraphic(object_key='ray',label='Ray',component='path_tracing',color='primary'),))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=SceneStore.create(root,operation)
            provider=MockAIProvider([mock_content(operation,f'scene-{n:02d}') for n in range(1,7)])
            run_scenes(store,lambda *_:provider)
            saved=assemble_saved(store)
            result_path=Path(saved['result_file'])
            result=load_result(result_path)
            manifest=root/'production-manifest.json'
            manifest.write_text(json.dumps(manifest_for(result.composition,result.outline)))
            report=build_quality_report(manifest,root/'review',visual_result=result_path)
            self.assertEqual(report['creative_diagnostics']['bound_objects'],6)
            self.assertEqual(report['creative_diagnostics']['continuity_metadata'],'explicit selected-scene bindings')

    def test_threshold_validation_and_configuration(self):
        for kwargs in ({'parked_seconds':0},{'parked_seconds':float('nan')},{'max_text_blocks':1.5}):
            with self.assertRaises(ValueError):CreativeThresholds(**kwargs)
        self.assertNotIn('parked_scene',codes(self.run_checks([self.element()],thresholds=CreativeThresholds(parked_seconds=20))))

    def test_scene_guidance_with_mock_provider_preserves_contract(self):
        request,_=demo_inputs(scene_count=6)
        operation=SceneOperation(request=request)
        provider=MockAIProvider([mock_content(operation,'scene-01')])
        result=SceneCompositionAgent(provider).run(SceneRequest(operation=operation,scene_id='scene-01'))
        generated=provider.requests[0]
        old=build_scene_request(SceneRequest(operation=operation,scene_id='scene-01'),guidance_version='scene-creative-v1')
        self.assertNotIn(SCENE_GUIDANCE_VERSION,old.system_instructions)
        self.assertEqual(old.output_schema,generated.output_schema)
        self.assertEqual(old.user_prompt,generated.user_prompt)
        with self.assertRaises(ValueError):
            build_scene_request(SceneRequest(operation=operation,scene_id='scene-01'),guidance_version='unknown')
        self.assertIn(SCENE_GUIDANCE_VERSION,generated.system_instructions)
        for code in ('insufficient_readable_hold','competing_headings','recurring_identity_changed','parked_scene'):
            self.assertIn(code,generated.system_instructions)
        self.assertEqual(set(generated.output_schema['properties']),{'elements','object_bindings'})
        self.assertEqual(result.scene.scene_id,'scene-01')
        self.assertEqual(result.publication_status,'not_authorized')
        self.assertEqual(operation.max_output_tokens,4096)


if __name__=='__main__':unittest.main()
