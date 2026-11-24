"""Actual Windows priority function with mocked APIs and a fixture-only proposal."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SOURCE=Path(__file__).resolve().parents[2]/'native/llama.cpp/ggml/src/ggml-cpu/ggml-cpu.c'
CXX=os.environ.get('STRATA_TEST_CXX') or shutil.which('c++')
FLAG='GGML_CPU_SKIP_REDUNDANT_THREAD_POLICY'
ORIGINAL='''        if (!SetThreadInformation(GetCurrentThread(), ThreadPowerThrottling, &t, sizeof(t))) {'''
PROPOSAL='''        bool throttling_matches = false;
        const char * skip = getenv("GGML_CPU_SKIP_REDUNDANT_THREAD_POLICY");
        if (skip && strcmp(skip, "1") == 0) {
            THREAD_POWER_THROTTLING_STATE current;
            ZeroMemory(&current, sizeof(current));
            current.Version = THREAD_POWER_THROTTLING_CURRENT_VERSION;
            throttling_matches = GetThreadInformation(GetCurrentThread(), ThreadPowerThrottling, &current, sizeof(current)) &&
                current.Version == t.Version && current.ControlMask == t.ControlMask && current.StateMask == t.StateMask;
        }

        if (!throttling_matches && !SetThreadInformation(GetCurrentThread(), ThreadPowerThrottling, &t, sizeof(t))) {'''


def priority_function(text):
    start=text.index('static bool ggml_thread_apply_priority(int32_t prio) {')
    end=text.index('\n\n#elif defined(__APPLE__)',start)
    body=text[start:end]
    if body.count(ORIGINAL)!=1:raise ValueError('Original priority boundary differs; inspect before proposing a change')
    return body


HARNESS=r'''
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#define _WIN32_WINNT 0x0A00
using DWORD=uint32_t;
enum {GGML_SCHED_PRIO_LOW=-1,GGML_SCHED_PRIO_NORMAL,GGML_SCHED_PRIO_MEDIUM,GGML_SCHED_PRIO_HIGH,GGML_SCHED_PRIO_REALTIME};
enum {THREAD_PRIORITY_NORMAL=0,THREAD_PRIORITY_BELOW_NORMAL=-1,THREAD_PRIORITY_ABOVE_NORMAL=1,THREAD_PRIORITY_HIGHEST=2,THREAD_PRIORITY_TIME_CRITICAL=15};
enum {THREAD_POWER_THROTTLING_CURRENT_VERSION=1,THREAD_POWER_THROTTLING_EXECUTION_SPEED=1,ThreadPowerThrottling=3};
struct THREAD_POWER_THROTTLING_STATE {DWORD Version,ControlMask,StateMask;};
struct calls {int queries=0,sets=0,priorities=0,logs=0;DWORD priority=99;THREAD_POWER_THROTTLING_STATE current{1,1,0},written{};};
calls observed;bool query_ok=true,set_ok=true,priority_ok=true;const char * flag=nullptr;
void require(bool ok) {if(!ok)throw std::runtime_error("Thread policy behavior differs");}
int GetCurrentThread() {return 1;}
int GetLastError() {return 123;}
void ZeroMemory(void * data,size_t size) {std::memset(data,0,size);}
const char * mock_getenv(const char * name) {require(std::strcmp(name,"GGML_CPU_SKIP_REDUNDANT_THREAD_POLICY")==0);return flag;}
bool GetThreadInformation(int thread,int kind,void * state,size_t size) {
    require(thread==1&&kind==3&&size==sizeof(THREAD_POWER_THROTTLING_STATE));++observed.queries;
    require(static_cast<THREAD_POWER_THROTTLING_STATE *>(state)->Version==1);
    if(query_ok)*static_cast<THREAD_POWER_THROTTLING_STATE *>(state)=observed.current;
    return query_ok;
}
bool SetThreadInformation(int thread,int kind,void * state,size_t size) {
    require(thread==1&&kind==3&&size==sizeof(THREAD_POWER_THROTTLING_STATE));++observed.sets;
    observed.written=*static_cast<THREAD_POWER_THROTTLING_STATE *>(state);
    require(observed.written.Version==1&&observed.written.ControlMask==1&&observed.written.StateMask==0);
    if(set_ok)observed.current=observed.written;
    return set_ok;
}
bool SetThreadPriority(int thread,DWORD priority) {require(thread==1);++observed.priorities;observed.priority=priority;return priority_ok;}
#define getenv mock_getenv
#define GGML_LOG_DEBUG(...) (++observed.logs)
#define fprintf(...) (++observed.logs)
BASELINE
CANDIDATE
#undef fprintf
#undef getenv
int main() {
    int cases=0;
    const char * flags[]={nullptr,"0","1","2","01"};
    for(int prio=-2;prio<=4;++prio)for(int version=0;version<3;++version)
    for(int control=0;control<4;++control)for(int state=0;state<4;++state)
    for(int query=0;query<2;++query)for(int setting=0;setting<2;++setting)
    for(int priority=0;priority<2;++priority)for(const char * value:flags) {
        query_ok=query;set_ok=setting;priority_ok=priority;flag=value;
        calls initial;initial.current={DWORD(version),DWORD(control),DWORD(state)};
        observed=initial;bool baseline=baseline_priority(prio);calls original=observed;
        observed=initial;bool candidate=candidate_priority(prio);calls changed=observed;
        bool skip=value&&std::strcmp(value,"1")==0&&query&&version==1&&control==1&&state==0&&prio!=-1;
        if(skip) {
            require(changed.sets==0&&changed.logs==(prio!=0&&!priority_ok?1:0));
            require(candidate==(prio==0||priority_ok));
            require(changed.priorities==(prio==0?0:1));
        } else {
            require(candidate==baseline&&changed.sets==original.sets&&changed.priorities==original.priorities);
            require(changed.logs==original.logs&&changed.priority==original.priority);
            require(std::memcmp(&changed.current,&original.current,sizeof(changed.current))==0);
        }
        require(changed.queries==((value&&std::strcmp(value,"1")==0&&prio!=-1)?1:0));
        ++cases;
    }
    flag="1";query_ok=set_ok=priority_ok=true;observed=calls{};
    require(candidate_priority(0)&&observed.sets==0);
    observed.current.ControlMask=2;
    require(candidate_priority(0)&&observed.sets==1&&observed.current.ControlMask==1);
    query_ok=false;
    require(candidate_priority(0)&&observed.sets==2);
    std::printf("THREAD_POLICY_MOCK_PASSED cases=%d drift_and_unknown_fallback=passed\n",cases);
}
'''


class ThreadPolicyTests(unittest.TestCase):
    @unittest.skipUnless(CXX,'Existing C++ compiler required')
    def test_actual_original_and_readback_proposal_preserve_policy_priority_and_fallback(self):
        original=priority_function(SOURCE.read_text());candidate=original.replace(ORIGINAL,PROPOSAL)
        body=HARNESS.replace('BASELINE',original.replace('ggml_thread_apply_priority','baseline_priority')).replace(
            'CANDIDATE',candidate.replace('ggml_thread_apply_priority','candidate_priority'))
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            root=Path(directory);cpp=root/'fixture.cpp';cpp.write_text(body);exe=root/('fixture.exe' if os.name=='nt' else 'fixture')
            command=([CXX,'/nologo','/std:c++17','/EHsc','/O2','/MD',str(cpp),'/Fo'+str(root/'fixture.obj'),'/Fe'+str(exe)]
                if Path(CXX).name.lower()=='cl.exe' else [CXX,'-std=c++17','-O2',str(cpp),'-o',str(exe)])
            built=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=30)
            self.assertEqual(built.returncode,0,built.stdout+built.stderr)
            run=subprocess.run([str(exe)],capture_output=True,text=True,timeout=10)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('THREAD_POLICY_MOCK_PASSED cases=13440',run.stdout)


if __name__=='__main__':unittest.main()
