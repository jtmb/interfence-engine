"""Saved-data diagnosis preserves failures and separate accounting categories."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from analyze_native_memory import analyze


class NativeMemoryAnalysisTests(unittest.TestCase):
    def fixture(self):
        owner={'pid':2,'created':1,'exe':'same.exe'}
        result={'engine_owner':owner,'status':'failed','retired':False}
        guard={'ownership':owner,'reason':'physical RAM admission/early-stop limit','retired':True}
        frames=[{'phase':'native_work','host':{'at':i+1,'committed_bytes':1000+i*100},
            'processes':{'buckets':{'model':{'private_bytes':500,'wset_sum_bytes':400-i*100}}},
            'unreadable_processes':1,'kernel_paged_bytes':50,'kernel_nonpaged_bytes':30} for i in range(2)]
        return result,guard,{'samples':frames,'retired':True,'error':None}

    def test_failed_raw_result_stays_failed_and_unobserved_client_is_not_zero(self):
        result,guard,host=self.fixture();value=analyze(result,guard,host,[])
        self.assertEqual(value['original_result_status'],'failed');self.assertFalse(value['original_clean_retired'])
        self.assertTrue(value['actual_guard_retired']);self.assertFalse(value['speed_qualified'])
        self.assertEqual(value['native_work_commit_increase_bytes'],100)
        self.assertEqual(value['observed_process_bucket_changes_to_commit_peak']['model']['private_bytes'],0)
        self.assertFalse(value['private_client']['available']);self.assertNotIn('sampled_peak_session_rss_sum_bytes',value['private_client'])

    def test_wrong_owner_reset_clock_and_mismatched_client_count_refuse(self):
        result,guard,host=self.fixture();guard['ownership']={**guard['ownership'],'created':2}
        with self.assertRaises(ValueError):analyze(result,guard,host,[])
        result,guard,host=self.fixture();host['samples'][1]['host']['at']=1
        with self.assertRaises(ValueError):analyze(result,guard,host,[])
        result,guard,host=self.fixture()
        with self.assertRaises(ValueError):analyze(result,guard,host,[{'at_monotonic':1,'session_rss_sum_bytes':10,'processes':[]}],{'samples':2})

    def test_client_sample_requires_same_private_session_identity(self):
        result,guard,host=self.fixture();identity={'pid':7,'sid':7,'pgid':7,'start_ticks':'10'}
        rows=[{'at_monotonic':1,'session_rss_sum_bytes':30,'processes':[{**identity,'VmSwap_bytes':5}]}]
        summary={'samples':1,'identity':identity,'status':'observed_client_exit'}
        self.assertEqual(analyze(result,guard,host,rows,summary)['private_client']['sampled_peak_session_rss_sum_bytes'],30)
        rows[0]['processes'][0]['start_ticks']='11'
        with self.assertRaises(ValueError):analyze(result,guard,host,rows,summary)


if __name__=='__main__':unittest.main()
