"""CPU-only native-bundle and recipe-transform contracts; never an engine load."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import native_workspace_runtime as native
import allocation_adapters as allocation
import qwen36_allocation_guard as guard
import guarded_qwen_backend as managed


class NativeWorkspaceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='native-workspace-contract-',dir=r'D:\Codex\strata\state\tmp')
        self.root=Path(self.temp.name);self.base=self.root/'original';self.base.mkdir()
        self.runtime=self.root/'stage/runtime';self.runtime.mkdir(parents=True)
        for name,value in (('llama-server.exe',b'fixture server'),('ggml.dll',b'fixture core'),('ggml-vulkan.dll',b'original vulkan')):
            (self.base/name).write_bytes(value);(self.runtime/name).write_bytes(value)
        (self.runtime/'ggml-vulkan.dll').write_bytes(b'reviewed native fixture')
        self.manifest=self.root/'manifest.json';self.data={'state':'built_not_model_qualified',
            'native_policy_cpu_tests':True,'runtime_directory':str(self.runtime),'output_owner_root':str(self.root/'stage'),
            'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                     for p in sorted(self.runtime.iterdir())]}
        self.descriptor={'adapter':native.ADAPTER,'manifest':str(self.manifest),'mode':'measure'}
        self.save_manifest()
        self.owner=patch.object(native,'OWNED_STAGE_ROOT',self.root);self.owner.start()
        self.plan={'exe':str(self.base/'llama-server.exe'),'argv':['--load-mode','none','--ctx-size','131072','--alias','canonical-fixture'],
            'environment_overrides':{'EXISTING_RECIPE_FLAG':'unchanged'},'artifact_kind':'cybertiel-mtp-q4xl-v1',
            'allocation_capabilities':{'adapter':'llamacpp-file-backed-v1','interactive_default':'file-backed'}}
    def tearDown(self):
        self.owner.stop();self.temp.cleanup()
    def save_manifest(self):
        self.manifest.write_text(json.dumps(self.data));self.descriptor['manifest_sha256']=hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def test_round_trip_changes_only_native_exe_environment_and_private_alias(self):
        effective=native.prepare_plan(self.plan,self.descriptor,'future-model-private-diagnostic')
        self.assertEqual(effective['argv'][2:4],['--ctx-size','131072'])
        self.assertEqual(effective['environment_overrides']['EXISTING_RECIPE_FLAG'],'unchanged')
        self.assertEqual(native.restore_plan(effective),self.plan)
        self.assertNotIn('native_workspace_adapter',self.plan)

    def test_full_original_authority_is_checked_after_both_exact_adapters(self):
        prepared=native.prepare_plan(self.plan,self.descriptor,'private-fixture')
        mapped=allocation.prepare_interactive_allocation(prepared)
        with patch('cybertiel_model.verify_artifact') as verify:
            guard.verify_artifact(mapped)
            verify.assert_called_once()
            restored=verify.call_args.args[0]
            self.assertEqual(restored['exe'],self.plan['exe'])
            self.assertEqual(restored['argv'],self.plan['argv'])
            self.assertEqual(restored['environment_overrides'],self.plan['environment_overrides'])

    def test_private_selector_reuses_existing_canonical_model_adapter(self):
        config={'engine':'llamacpp','qwen_guard':'cybertiel-conservative-v1','model_name':'canonical-fixture',
                'native_workspace':self.descriptor}
        with patch.object(managed,'owned_profile',side_effect=lambda c:c),patch('cybertiel_model.runtime_plan',return_value=self.plan) as base:
            result=managed.runtime_plan(config,'private-selector',19082)
        expected={k:v for k,v in config.items() if k!='native_workspace'}
        base.assert_called_once_with(expected,'canonical-fixture',19082)
        self.assertEqual(result['argv'][-1],'private-selector')

    def test_mutated_settings_alias_mode_or_bundle_fail_closed(self):
        effective=native.prepare_plan(self.plan,self.descriptor,'private-selector')
        for mutation in ('context','alias','environment','exe'):
            broken=copy.deepcopy(effective)
            if mutation=='context':broken['argv'][3]='8192'
            elif mutation=='alias':broken['argv'][-1]='other'
            elif mutation=='environment':broken['environment_overrides'][native.MODE_ENV]='off'
            else:broken['exe']=str(self.base/'llama-server.exe')
            with self.assertRaises(ValueError):native.restore_plan(broken)
        (self.runtime/'ggml.dll').write_bytes(b'changed native dependency')
        with self.assertRaises(ValueError):native.restore_plan(effective)

    def test_unknown_backends_unqualified_or_escaping_roots_and_extra_members_rejected(self):
        for descriptor in ({**self.descriptor,'adapter':'unimplemented'}, {**self.descriptor,'mode':'disabled'},
                           {**self.descriptor,'unreviewed':True}):
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,descriptor,'diagnostic')
        self.data['output_owner_root']=str(self.root.parent);self.save_manifest()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'diagnostic')
        self.data['output_owner_root']=str(self.root/'stage');self.save_manifest()
        (self.runtime/'unreviewed.dll').write_bytes(b'not approved')
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'diagnostic')

    def test_benchmark_override_and_unreviewed_recipe_flags_are_not_bypassed(self):
        with self.assertRaises(ValueError):native.prepare_plan({**self.plan,'benchmark_guard':{}},self.descriptor,'diagnostic')
        with self.assertRaises(ValueError):native.prepare_plan({**self.plan,'environment_overrides':{native.MODE_ENV:'adaptive'}},self.descriptor,'diagnostic')


if __name__=='__main__':unittest.main()
