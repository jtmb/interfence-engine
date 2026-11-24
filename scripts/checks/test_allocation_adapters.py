"""CPU-only allocation plans and Windows file mapping; never model inference."""
import copy
import mmap
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import allocation_adapters as adapters
import cybertiel_model as model
import guarded_qwen_backend as managed
import qwen36_allocation_guard as guard
import physical_residency as physical


def recipe():
    return {'argv':['--load-mode','none','--ctx-size','131072','--cache-type-k','q8_0',
                    '--threads','16','--n-gpu-layers','99','-m','future-model.gguf'],
            'load_mode_requested':'original allocated recipe',
            'allocation_capabilities':{'adapter':'llamacpp-file-backed-v1','interactive_default':'file-backed'}}


class AllocationTests(unittest.TestCase):
    def test_only_allocation_flag_changes_and_input_is_preserved(self):
        original=recipe();before=copy.deepcopy(original)
        plan=adapters.prepare_interactive_allocation(original)
        changed=[index for index,(a,b) in enumerate(zip(original['argv'],plan['argv'])) if a!=b]
        self.assertEqual(changed,[original['argv'].index('--load-mode')+1])
        self.assertEqual(plan['argv'][changed[0]],'mmap')
        self.assertEqual(original,before)
        self.assertEqual(adapters.restore_allocation_recipe(plan),original)

    def test_unknown_adapters_and_conflicting_or_tampered_recipes_fail_closed(self):
        unknown=recipe();unknown['allocation_capabilities']['adapter']='not-implemented'
        with self.assertRaisesRegex(ValueError,'No reviewed'):adapters.prepare_interactive_allocation(unknown)
        duplicate=recipe();duplicate['argv']+=['--load-mode','none']
        with self.assertRaises(ValueError):adapters.prepare_interactive_allocation(duplicate)
        plan=adapters.prepare_interactive_allocation(recipe())
        for key,value in (('--ctx-size','65536'),('--threads','4'),('--cache-type-k','q4_0'),('-m','other.gguf')):
            bad=copy.deepcopy(plan);bad['argv'][bad['argv'].index(key)+1]=value
            with self.assertRaises(ValueError):adapters.restore_allocation_recipe(bad)
        bad=copy.deepcopy(plan);bad['allocation_policy']['explanation']='not the reviewed transformation'
        with self.assertRaises(ValueError):adapters.restore_allocation_recipe(bad)

    def test_another_registered_backend_needs_no_generic_model_name_branch(self):
        with patch.dict(adapters.ADAPTERS,adapters.ADAPTERS.copy()):
            adapters.register_allocation_adapter(adapters.FileBackedWeights(
                id='future-protocol',flag='--weight-storage',source='private',target='file-backed'))
            plan={'argv':['--weight-storage','private'],
                  'allocation_capabilities':{'adapter':'future-protocol','interactive_default':'file-backed'}}
            changed=adapters.prepare_interactive_allocation(plan)
            self.assertEqual(changed['argv'],['--weight-storage','file-backed'])
            self.assertEqual(adapters.restore_allocation_recipe(changed),plan)

    def test_backend_without_reviewed_capabilities_keeps_saved_allocation(self):
        plan={'argv':['--load-mode','none'],'family':'unseen'}
        self.assertEqual(adapters.prepare_interactive_allocation(plan),plan)

    def test_managed_interactive_recipes_map_weights_without_profile_or_guard_changes(self):
        for identity in (model.MANAGED_FAST,model.MANAGED_FALLBACK,model.MANAGED_CACHE,model.MANAGED_ADAPTIVE):
            cfg=model.managed_profile(identity);before=copy.deepcopy(cfg)
            session=managed.GuardedQwen(cfg,model.NATIVE,19082,Mock(),'fixture')
            self.assertEqual(cfg,before)
            self.assertEqual(cfg['args'][cfg['args'].index('--load-mode')+1],'none')
            self.assertEqual(session.plan['argv'][session.plan['argv'].index('--load-mode')+1],'mmap')
            self.assertEqual(session.snapshot()['allocation_policy']['effective_mode'],'mmap')
            self.assertEqual(session.snapshot()['hard_commit_floor_bytes'],200000000)
            with patch.object(model,'verify_rebar_memory_capability',return_value={}):
                model.verify_artifact(session.plan)
                # Even a forged recomputed argv hash cannot bypass the original
                # pinned recipe's independent context/placement/asset validation.
                bad=copy.deepcopy(session.plan);bad['argv'][bad['argv'].index('--ctx-size')+1]='65536'
                reconstructed=list(bad['argv']);reconstructed[reconstructed.index('--load-mode')+1]='none'
                bad['allocation_policy']['original_argv_sha256']=adapters.argv_hash(reconstructed)
                with self.assertRaises(guard.GuardError):model.verify_artifact(bad)
            self.assertEqual((session.plan['context_capacity'],session.plan['target_kv'],session.plan['draft_kv']),
                              (131072,'q8_0','q8_0'))

    def test_adaptive_identity_preserves_the_entire_retained_speed_recipe(self):
        before=model.managed_candidate_plan(model.MANAGED_FASTEST)
        adaptive=model.managed_candidate_plan(model.MANAGED_ADAPTIVE)
        capabilities=adaptive.pop('allocation_capabilities')
        self.assertEqual(adaptive,before)
        self.assertNotIn('allocation_capabilities',model.managed_candidate_plan(model.MANAGED_FASTEST))
        self.assertEqual(capabilities['physical_residency_adapter'],'windows-pageable-working-set-v1')
        self.assertEqual(model.managed_profile(model.MANAGED_ADAPTIVE)['args'],
                         model.managed_profile(model.MANAGED_FASTEST)['args'])

    def test_new_interactive_identity_creates_the_owned_physical_controller(self):
        cfg=model.managed_profile(model.MANAGED_ADAPTIVE)
        session=managed.GuardedQwen(cfg,model.NATIVE,19082,Mock(),'fixture')
        factory=Mock(return_value='owned-physical-controller');verify=Mock();process=Mock()
        with patch.dict(physical.ADAPTERS,{'windows-pageable-working-set-v1':factory}):
            control=physical.create_physical_residency(session.plan,
                session.guard_options['interactive_policy'],process,verify)
        self.assertEqual(control,'owned-physical-controller')
        self.assertEqual(factory.call_args.args,(process,session.guard_options['interactive_policy'],verify))
        self.assertEqual(session.plan['argv'][session.plan['argv'].index('--cache-ram')+1],'4096')
        self.assertEqual(session.plan['argv'][session.plan['argv'].index('--ctx-checkpoints')+1],'8')
        self.assertEqual(session.plan['argv'][session.plan['argv'].index('--spec-draft-n-max')+1],'3')
        self.assertEqual(session.snapshot()['hard_ram_floor_bytes'],200000000)

    def test_new_benchmark_identity_does_not_enable_interactive_allocation(self):
        cfg=model.managed_profile(model.MANAGED_ADAPTIVE)
        session=managed.GuardedQwen(cfg,model.NATIVE,19082,Mock(),'fixture',benchmark_seconds=900)
        self.assertNotIn('allocation_policy',session.plan)
        self.assertEqual(session.plan['argv'][session.plan['argv'].index('--load-mode')+1],'none')
        transformed=adapters.prepare_interactive_allocation(session.plan)
        with self.assertRaisesRegex(guard.GuardError,'cannot alter a benchmark'):
            model.verify_artifact(transformed)

    def test_explicit_benchmarks_keep_the_original_none_load_recipe(self):
        cfg=model.managed_profile(model.MANAGED_FALLBACK)
        session=managed.GuardedQwen(cfg,model.NATIVE,19082,Mock(),'fixture',benchmark_seconds=900)
        self.assertNotIn('allocation_policy',session.plan)
        self.assertEqual(session.plan['argv'][session.plan['argv'].index('--load-mode')+1],'none')
        transformed=adapters.prepare_interactive_allocation(session.plan)
        with self.assertRaisesRegex(guard.GuardError,'cannot alter a benchmark'):model.verify_artifact(transformed)

    @unittest.skipUnless(sys.platform=='win32','Windows private-commit measurement')
    def test_read_only_file_mapping_does_not_allocate_a_full_private_copy(self):
        with tempfile.TemporaryDirectory(prefix='file-backed-allocation-',dir=os.environ.get('STRATA_TEST_TMP',r'D:\Codex\strata\state\tmp')) as folder:
            path=Path(folder)/'synthetic-zero-file.bin';size=64*2**20
            with path.open('xb') as stream:stream.truncate(size)
            process=psutil.Process();before=process.memory_info().private
            with path.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mapped:
                self.assertEqual(mapped[0],0);self.assertEqual(mapped[-1],0)
                delta=max(0,process.memory_info().private-before)
                self.assertLess(delta,8*2**20)
            print(f'Windows read-only mmap: file_bytes={size}, private_commit_delta_bytes={delta}')


if __name__=='__main__':unittest.main()
