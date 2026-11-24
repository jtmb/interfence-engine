"""Compile actual backup/rollback boundary blocks; no model or GPU execution."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SOURCE=Path(__file__).resolve().parents[2]/'native/llama.cpp/tools/server/server-context.cpp'
CXX=os.environ.get('STRATA_TEST_CXX') or shutil.which('c++')


def blocks(text):
    start=text.index('                // At least one token is accepted, so rollback cannot exceed n_draft.')
    end=text.index('\n\n                GGML_ASSERT(spec_i_batch.size()',start)
    rollback_start=text.index('                const uint32_t n_rollback =',end)
    rollback_end=text.index('\n\n                // check for partial draft acceptance',rollback_start)
    return text[start:end],text[rollback_start:rollback_end]


HARNESS=r'''
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <random>
#include <stdexcept>
#include <vector>
enum {COMMON_CONTEXT_SEQ_RM_TYPE_NO,COMMON_CONTEXT_SEQ_RM_TYPE_FULL,COMMON_CONTEXT_SEQ_RM_TYPE_PARTIAL,COMMON_CONTEXT_SEQ_RM_TYPE_RS};
#define SRV_INF(...) std::printf(__VA_ARGS__)
struct context {int rs;};
int llama_n_rs_seq(context * ctx) {return ctx->rs;}
struct sampler {std::mt19937 rng{42};std::vector<uint32_t> candidates=std::vector<uint32_t>(1024,7);};
using common_sampler_ptr=std::unique_ptr<sampler>;
int clones=0;
sampler * common_sampler_clone(sampler * src) {++clones;return new sampler(*src);}
struct slot_type {common_sampler_ptr smpl{new sampler};std::vector<int> spec_draft;};
void require(bool ok) {if(!ok)throw std::runtime_error("Sampler backup boundary changed");}
void exercise(int type,int states,int drafts,int accept_count) {
    context ctx{states};context * ctx_tgt=&ctx;int ctx_tgt_seq_rm_type=type;
    slot_type slot;slot.spec_draft.resize(drafts);const size_t n_draft=slot.spec_draft.size();
    sampler original=*slot.smpl;const int before=clones;
BACKUP
    std::vector<int> accepted;
    for(int i=0;i<accept_count;++i)accepted.push_back(static_cast<int>(slot.smpl->rng()));
ROLLBACK
    const bool expected_checkpoint=type==COMMON_CONTEXT_SEQ_RM_TYPE_FULL ||
        (type==COMMON_CONTEXT_SEQ_RM_TYPE_RS && drafts+1-accept_count>states);
    require(use_ckpt_tgt==expected_checkpoint);
    if(n_rollback>0 && use_ckpt_tgt) {
        require(smpl_save!=nullptr);*slot.smpl=*smpl_save;
        require(slot.smpl->rng()==original.rng());
    } else {
        for(int i=0;i<accept_count;++i)require(accepted[i]==static_cast<int>(original.rng()));
        require(slot.smpl->rng()==original.rng());
    }
    const bool expected_backup=type==COMMON_CONTEXT_SEQ_RM_TYPE_FULL ||
        (type==COMMON_CONTEXT_SEQ_RM_TYPE_RS && drafts>states);
    require(clones-before==(BASELINE?1:static_cast<int>(expected_backup)));
    require(slot.smpl->candidates==std::vector<uint32_t>(1024,7));
}
int main() {
    int cases=0;
    for(int type=0;type<4;++type)for(int states=0;states<=6;++states)
        for(int drafts=1;drafts<=6;++drafts)for(int accepted=1;accepted<=drafts+1;++accepted) {
            exercise(type,states,drafts,accepted);++cases;
        }
    std::printf("SAMPLER_BACKUP_BOUNDARY_PASSED cases=%d clones=%d\n",cases,clones);
}
'''


class SamplerBackupTests(unittest.TestCase):
    @unittest.skipUnless(CXX,'Existing C++ compiler required')
    def test_actual_boundary_skips_only_unusable_backup_and_keeps_rng_and_restore_paths(self):
        text=SOURCE.read_text(encoding='utf-8');backup,rollback=blocks(text)
        self.assertEqual(text.count('GGML_ASSERT(smpl_save);'),1)
        for label,body,baseline in [('original','common_sampler_ptr smpl_save(common_sampler_clone(slot.smpl.get()));',1),
                ('default',backup,1),('candidate',backup,0)]:
            with self.subTest(label=label),tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
                root=Path(directory);cpp=root/'fixture.cpp';exe=root/('fixture.exe' if os.name=='nt' else 'fixture')
                cpp.write_text(HARNESS.replace('\nBACKUP\n','\n'+body+'\n').replace('\nROLLBACK\n','\n'+rollback+'\n').replace('BASELINE',str(baseline)))
                command=([CXX,'/nologo','/std:c++17','/EHsc','/O2','/MD',str(cpp),'/Fo'+str(root/'fixture.obj'),'/Fe'+str(exe)]
                    if Path(CXX).name.lower()=='cl.exe' else [CXX,'-std=c++17','-O2',str(cpp),'-o',str(exe)])
                built=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=30)
                self.assertEqual(built.returncode,0,built.stdout+built.stderr)
                environment=dict(os.environ);environment.pop('VEYRA_SKIP_UNUSED_SAMPLER_BACKUP',None)
                if label=='candidate':environment['VEYRA_SKIP_UNUSED_SAMPLER_BACKUP']='1'
                run=subprocess.run([str(exe)],capture_output=True,text=True,env=environment,timeout=5)
                self.assertEqual(run.returncode,0,run.stderr)
                self.assertIn('SAMPLER_BACKUP_BOUNDARY_PASSED cases=756',run.stdout)


if __name__=='__main__':unittest.main()
