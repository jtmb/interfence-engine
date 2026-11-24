"""CPU-only wire/context gates; no OpenCode/model process is launched."""
from pathlib import Path
import copy
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from current_condition_native import correction_stop,final_timings,runtime_temp_command,validate_contexts,validate_routes,validate_terminal_engine


class NativeAcceptanceTests(unittest.TestCase):
    def test_terminal_guard_stop_is_not_hidden_by_retired_process_observer_error(self):
        state={'loaded':False,'model':'owned','load_memory_guard':{'report':'exact-report','reason':'commit headroom admission/early-stop limit'}}
        with self.assertRaisesRegex(RuntimeError,'Native engine stopped: commit headroom'):
            validate_terminal_engine(state,'owned','exact-report',1)
        with self.assertRaisesRegex(RuntimeError,'ownership changed'):
            validate_terminal_engine(state,'other','exact-report',1)
        healthy={**state,'loaded':True}
        with self.assertRaisesRegex(RuntimeError,'client exited unsuccessfully'):
            validate_terminal_engine(healthy,'owned','exact-report',1)
        validate_terminal_engine(healthy,'owned','exact-report',0)

    def test_reusing_cli_support_files_changes_only_child_temp_not_fixture_pwd(self):
        before=['env','PWD=/new-fixture','TMP=/new-fixture/tmp','TEMP=/new-fixture/tmp','TMPDIR=/new-fixture/tmp','python3']
        after=runtime_temp_command(before,'/owned-compatible/tmp')
        self.assertEqual(before[1],'PWD=/new-fixture')
        self.assertEqual(after,['env','PWD=/new-fixture','TMP=/owned-compatible/tmp','TEMP=/owned-compatible/tmp',
            'TMPDIR=/owned-compatible/tmp','python3'])

    def setUp(self):
        self.row={'sequence':1,'wire_model':'native-model','selected':{'providerID':'llamacpp','id':'selected'},
            'temperature':0.6,'top_p':0.95,'top_k':20,'min_p':0,'repeat_penalty':1,
            'presence_penalty':0,'frequency_penalty':0,'max_tokens':8192,'thinking':{'enable_thinking':True}}

    def test_finite_exact_native_wire_and_actual_plugin_context(self):
        validate_routes([self.row],'native-model')
        validate_contexts([{'sequence':1,'mcp_count':0,'plugins':[{'id':'agentic9b-private-screen'}]}],[self.row])

    def test_missing_changed_overspent_or_wrong_route_refuses(self):
        for key,value in [('sequence',2),('max_tokens',16384),('thinking',{}),('wire_model','other'),
                ('reasoning_budget_tokens',4096),('selected',{'providerID':'other','id':'selected'})]:
            row=copy.deepcopy(self.row);row[key]=value
            with self.assertRaises(RuntimeError):validate_routes([row],'native-model')
        for rows in ([],[self.row]*11):
            with self.assertRaises(RuntimeError):validate_routes(rows,'native-model')

    def test_missing_context_or_active_real_goal_mcp_refuses(self):
        for contexts in ([],[{'sequence':1,'mcp_count':0,'plugins':[]}],
                [{'sequence':1,'mcp_count':1,'plugins':[{'id':'agentic9b-private-screen'}]}],
                [{'sequence':1,'mcp_count':0,'plugins':[{'id':'agentic9b-private-screen'},{'id':'opencode.goal'}]}],
                [{'sequence':2,'mcp_count':0,'plugins':[{'id':'agentic9b-private-screen'}]}]):
            with self.assertRaises(RuntimeError):validate_contexts(contexts,[self.row])

    def test_only_final_native_timings_not_intermediate_peaks_are_admitted(self):
        row={'id':'request-1','model':'native-model','finish':['stop'],
            'timings':{'prompt_n':4000,'predicted_n':100,'draft_n':120,'draft_n_accepted':60},
            'usage':{'prompt_tokens':4000,'completion_tokens':100}}
        intermediate={**row,'finish':[],'timings':{**row['timings'],'predicted_n':1}}
        self.assertEqual(final_timings([intermediate,row],1,'native-model'),[row])
        for key,value in [('finish',['length']),('usage',{'prompt_tokens':4000,'completion_tokens':99}),
                ('model','other'),('id',''),('timings',{**row['timings'],'draft_n_accepted':0})]:
            bad={**row,key:value}
            with self.assertRaises(RuntimeError):final_timings([bad],1,'native-model')
        with self.assertRaises(RuntimeError):final_timings([row],2,'native-model')

    def test_cached_prompt_usage_equals_new_plus_reused_with_both_counts_checked(self):
        row={'id':'cached-request','model':'native-model','finish':['stop'],
            'timings':{'cache_n':4443,'prompt_n':907,'predicted_n':49,'draft_n':45,'draft_n_accepted':33},
            'usage':{'prompt_tokens':5350,'completion_tokens':49,'prompt_tokens_details':{'cached_tokens':4443}}}
        self.assertEqual(final_timings([row],1,'native-model'),[row])
        for bad in ({**row,'usage':{**row['usage'],'prompt_tokens':907}},
                {**row,'usage':{**row['usage'],'prompt_tokens_details':{'cached_tokens':4442}}},
                {**row,'timings':{**row['timings'],'cache_n':-1}}):
            with self.assertRaises(RuntimeError):final_timings([bad],1,'native-model')

    def test_corrected_stop_requires_native_message_identity_and_one_admission(self):
        check={'action':'check','messageID':'original','format':False,'tests_passed':True}
        admission={'action':'admit','sequence':1,'correction':1,'messageID':'original','sessionID':'owned'}
        events=[{'type':'step_finish','sessionID':'owned','part':{'messageID':'original','reason':'stop'}},
            {'type':'step_finish','sessionID':'owned','part':{'messageID':'final','reason':'stop'}}]
        self.assertEqual(correction_stop([check,admission],events,2),1)
        for receipts in ([admission],[{**check,'tests_passed':False},admission],
                [check,admission,admission],[check,{**admission,'sequence':2}],
                [check,{**admission,'messageID':'other'}],[check,admission,{'action':'halt'}]):
            with self.assertRaises(RuntimeError):correction_stop(receipts,events,2)
        timing={'model':'native-model','finish':['stop'],'timings':{'prompt_n':4,'predicted_n':2,'draft_n':3,'draft_n_accepted':1},
            'usage':{'prompt_tokens':4,'completion_tokens':2}}
        rows=[{**timing,'id':'one'},{**timing,'id':'two'}]
        with self.assertRaises(RuntimeError):final_timings(rows,2,'native-model')
        self.assertEqual(len(final_timings(rows,2,'native-model',corrected_stop=1)),2)


if __name__=='__main__':unittest.main()
