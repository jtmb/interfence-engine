"""Compile the actual MTP input-row block against bounded CPU-only dependencies.

This is a cold-boundary unit test, not real target/draft graph or model evidence.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SOURCE=Path(__file__).resolve().parents[2]/'native/llama.cpp/common/speculative.cpp'
CXX=os.environ.get('STRATA_TEST_CXX') or shutil.which('c++')
RESET='''                // A full prefill has no hidden state from a preceding token.
                if (k == i_batch_beg[seq_id] && t.pos[0] == 0) {
                    std::fill(pending_h[seq_id].begin(), pending_h[seq_id].end(), 0.0f);
                }

'''


def input_block(text):
    driver=text.split('struct common_speculative_impl_draft_mtp :',1)[1].split('struct common_speculative_impl_ngram_simple :',1)[0]
    start=driver.index('                const llama_seq_id seq_id = t.seq_id;')
    end=driver.index('                batch.set_embd_state(idx, { h_row, 1, (size_t) n_embd });',start)
    return driver[start:end]+'                batch.set_embd_state(idx, { h_row, 1, (size_t) n_embd });'


HARNESS=r'''
#include <algorithm>
#include <array>
#include <cstdio>
#include <stdexcept>
#include <vector>
using llama_seq_id=int;
constexpr int LLAMA_TOKEN_NULL=-1;
struct input_token {int seq_id;int id;std::vector<int> pos;float embd;};
struct state_view {const float * data;size_t rows;size_t width;};
struct captured_batch {
    std::vector<float> state;
    int add(int,int,int,bool) {return 0;}
    int add_embd(float,const int *,int,bool) {return 0;}
    void set_embd_state(int,state_view view) {state.assign(view.data,view.data+view.width);}
};
struct fixture {
    int n_embd=8;
    std::array<std::vector<float>,2> pending_h={std::vector<float>(8,9),std::vector<float>(8,7)};
    std::array<int,2> i_batch_beg={0,1};
    std::vector<float> target=std::vector<float>(24,3);
    captured_batch batch;
    void process_row(int k,const input_token & t) {
        const float * h_tgt=target.data();
BLOCK
    }
};
void require(bool ok) {if(!ok)throw std::runtime_error("Cold-boundary input row changed incorrectly");}
int main() {
    fixture cold;cold.process_row(0,{0,1,{0},0});
    require(cold.batch.state==std::vector<float>(8,EXPECT_COLD));
    require(cold.pending_h[1]==std::vector<float>(8,7));
    fixture continuation;continuation.process_row(0,{0,1,{4},0});
    require(continuation.batch.state==std::vector<float>(8,9));
    require(continuation.pending_h[0]==std::vector<float>(8,9));
    fixture later;later.process_row(1,{0,1,{1},0});
    require(later.batch.state==std::vector<float>(8,3));
    require(later.pending_h[0]==std::vector<float>(8,9));
    fixture peer;peer.process_row(1,{1,1,{0},0});
    require(peer.batch.state==std::vector<float>(8,EXPECT_PEER));
    require(peer.pending_h[0]==std::vector<float>(8,9));
    fixture vision;vision.process_row(0,{0,LLAMA_TOKEN_NULL,{0},0});
    require(vision.batch.state==std::vector<float>(8,EXPECT_COLD));
    std::puts("MTP_INPUT_BOUNDARY_CHECKS_PASSED");
}
'''


class ColdBoundaryTests(unittest.TestCase):
    @unittest.skipUnless(CXX,'Existing C++ compiler required for CPU-only input block check')
    def test_original_consumes_old_hidden_row_but_candidate_only_resets_cold_sequence(self):
        text=SOURCE.read_text(encoding='utf-8');self.assertEqual(text.count(RESET),1)
        for label,source,cold,peer in [('original',text.replace(RESET,''),9,7),('candidate',text,0,0)]:
            with self.subTest(label=label),tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
                root=Path(directory);cpp=root/'fixture.cpp';exe=root/('fixture.exe' if os.name=='nt' else 'fixture')
                cpp.write_text(HARNESS.replace('BLOCK',input_block(source)).replace('EXPECT_COLD',str(cold)).replace('EXPECT_PEER',str(peer)))
                command=([CXX,'/nologo','/std:c++17','/EHsc','/O2','/MD',str(cpp),'/Fo'+str(root/'fixture.obj'),'/Fe'+str(exe)]
                    if Path(CXX).name.lower()=='cl.exe' else [CXX,'-std=c++17','-O2',str(cpp),'-o',str(exe)])
                built=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=30)
                self.assertEqual(built.returncode,0,built.stderr)
                run=subprocess.run([str(exe)],capture_output=True,text=True,timeout=5)
                self.assertEqual(run.returncode,0,run.stderr)
                self.assertIn('MTP_INPUT_BOUNDARY_CHECKS_PASSED',run.stdout)


if __name__=='__main__':unittest.main()
