"""Pure review validation: hardware/unknown/retirement failures remain fenced."""
import copy
import unittest
from test_qwen36_allocation_guard import sample
import review_cybertiel_volsnap as review
import interactive_guard_settings as settings


class ReviewTests(unittest.TestCase):
    def fixture(self):
        identity={'pid':123,'created':1.,'exe':'fixture','argv':['fixture']}
        marker=dict(model='cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp',state='stopped_requires_review',
                    reason='new WHEA/display/System error',process=identity)
        report=dict(status='stopped',reason=marker['reason'],retired=True,action_worker_retired=True,
                    telemetry_worker_retired=True,ownership=identity,allocations={'native_errors':None},
                    telemetry_errors=[],plan={'effective_interactive_policy':settings.resolve(settings.defaults())},
                    samples=[sample(),sample(100.5,new_errors=[dict(provider='Volsnap',id=25,level=2,record=193682)])])
        return marker,report

    def test_exact_storage_only_stop_is_reviewable(self):
        marker,report=self.fixture();before=copy.deepcopy((marker,report))
        result=review.validate_review(marker,report)
        self.assertEqual(result['reviewed_event_records'],[193682])
        self.assertEqual(result['preserved_samples_replayed'],2)
        self.assertEqual((marker,report),before)

    def test_unknown_hardware_and_incomplete_retirement_stay_fenced(self):
        marker,report=self.fixture()
        for changes in ({'retired':False},{'action_worker_retired':False},{'telemetry_worker_retired':False},
                        {'ownership':{}},{'telemetry_errors':['unavailable']},
                        {'allocations':{'native_errors':['VK_ERROR_DEVICE_LOST']}},
                        {'samples':[sample(new_errors=[dict(provider='Display',id=4101)])]},
                        {'samples':[]},{'samples':[sample()]}):
            with self.subTest(changes=changes),self.assertRaises(RuntimeError):
                review.validate_review(marker,{**report,**changes})
        report['samples'][1]['available_ram']=1
        with self.assertRaises(RuntimeError):review.validate_review(marker,report)


if __name__=='__main__':unittest.main()
