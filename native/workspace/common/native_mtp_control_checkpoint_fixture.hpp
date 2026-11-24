// Included separately in the actual sampler and speculative translation units.
#if defined(STRATA_SAMPLER_CHECKPOINT_TEST)
namespace strata_checkpoint_sampler_test {
static void require(bool ok,const char * message) {if (!ok) throw std::runtime_error(message);}
static int tracked_owners=0;
static llama_sampler * tracked_clone(const llama_sampler *);
static llama_sampler_i tracked_iface=[]() {
    llama_sampler_i iface{};iface.apply=[](llama_sampler *,llama_token_data_array *){};iface.clone=tracked_clone;
    iface.free=[](llama_sampler * p) {delete static_cast<int *>(p->ctx);--tracked_owners;};return iface;
}();
static llama_sampler * tracked_clone(const llama_sampler *) {++tracked_owners;return llama_sampler_init(&tracked_iface,new int(1));}
static llama_sampler_i refusing_iface=[]() {
    llama_sampler_i iface{};iface.apply=[](llama_sampler *,llama_token_data_array *){};return iface;
}();
static llama_sampler_i throwing_iface=[]() {
    llama_sampler_i iface{};iface.apply=[](llama_sampler *,llama_token_data_array *){};
    iface.clone=[](const llama_sampler *)->llama_sampler * {throw std::runtime_error("injected sampler clone failure");};return iface;
}();
}
extern "C" bool strata_test_sampler_checkpoint(uint64_t * out,size_t count) {
    using namespace strata_checkpoint_sampler_test;
    if (!out || count<6) return false;std::fill(out,out+count,0);
    try {
        auto source=strata_sampler_owner_test::make();std::string error;size_t used=0;
        auto checkpoint=common_sampler_checkpoint_clone(source.get(),1024*1024,error,&used);
        require(bool(checkpoint) && error.empty() && used>0,"Checked sampler capture failed");
        common_sampler_ptr oracle(common_sampler_clone(source.get()));common_sampler_copy(source.get(),oracle.get());source.reset();
        for (int step=0;step<128;++step) {
            require(checkpoint->rng()==oracle->rng(),"Checkpoint rejection RNG changed");
            std::array<llama_token_data,16> a{},b{};for (int i=0;i<16;++i) a[i]=b[i]={i,float((i*11+step*3)%29)/32,0};
            llama_token_data_array aa{a.data(),a.size(),-1,false},bb{b.data(),b.size(),-1,false};
            llama_sampler_apply(checkpoint->rbudget,&aa);llama_sampler_apply(oracle->rbudget,&bb);llama_sampler_apply(checkpoint->chain,&aa);llama_sampler_apply(oracle->chain,&bb);
            require(aa.data[aa.selected].id==bb.data[bb.selected].id,"Checkpoint native sampler continuation changed");
            common_sampler_accept(checkpoint.get(),aa.data[aa.selected].id,true);common_sampler_accept(oracle.get(),bb.data[bb.selected].id,true);
            require(checkpoint->prev.to_vector()==oracle->prev.to_vector() && common_reasoning_budget_get_state(checkpoint->rbudget)==common_reasoning_budget_get_state(oracle->rbudget),"Checkpoint native history/budget changed");++out[0];
        }
        int opaque=1;auto unsupported=strata_sampler_owner_test::make();llama_sampler_chain_add(unsupported->chain,llama_sampler_init(&refusing_iface,&opaque));
        require(!common_sampler_checkpoint_clone(unsupported.get(),1024*1024,error,&used) && error=="sampler clone capability unsupported" && common_sampler_last(unsupported.get())==2,"Unclonable sampler was invoked or source changed");out[1]=1;
        auto throwing=strata_sampler_owner_test::make();throwing->grmr=tracked_clone(nullptr);llama_sampler_free(throwing->chain);throwing->chain=llama_sampler_init(&throwing_iface,&opaque);
        const int before=tracked_owners;bool refused=false;
        try {common_sampler_ptr unexpected(common_sampler_clone(throwing.get()));} catch (const std::runtime_error &) {refused=true;}
        std::fprintf(stderr,"CLONE_CLEANUP refused=%d before=%d after=%d\n",int(refused),before,tracked_owners);
        require(refused && tracked_owners==before,"Partial clone leaked an already cloned owner");throwing.reset();require(tracked_owners==0,"Original tracked sampler owner leaked");out[2]=1;
        auto nested=strata_sampler_owner_test::make();llama_sampler_chain_add(nested->chain,tracked_clone(nullptr));llama_sampler_chain_add(nested->chain,llama_sampler_init(&throwing_iface,&opaque));
        const int nested_before=tracked_owners;require(!common_sampler_checkpoint_clone(nested.get(),1024*1024,error,&used) && tracked_owners==nested_before && common_sampler_last(nested.get())==2,"Partial native chain clone leaked owner or changed source");nested.reset();require(tracked_owners==0,"Nested source owner leaked");++out[2];
        auto bounded=strata_sampler_owner_test::make();require(!common_sampler_checkpoint_clone(bounded.get(),1,error,&used) && used==0,"Sampler budget refusal failed");out[3]=1;
        bounded->grmr=tracked_clone(nullptr);require(!common_sampler_checkpoint_clone(bounded.get(),1024*1024,error,&used) && error=="grammar sampler checkpoint not qualified","Unqualified grammar was snapshotted");out[4]=1;bounded.reset();require(tracked_owners==0,"Grammar refusal leaked source owner");
        auto backend=strata_sampler_owner_test::make();backend->params.backend_sampling=true;require(!common_sampler_checkpoint_clone(backend.get(),1024*1024,error,&used) && error=="backend sampler checkpoint unsupported","Unqualified backend sampler was snapshotted");out[5]=1;return true;
    } catch (const std::exception & e) {std::fprintf(stderr,"SAMPLER_CHECKPOINT_REFUSED %s\n",e.what());return false;}
}
#else
namespace strata_mtp_checkpoint_test {
static void require(bool ok,const char * message) {if (!ok) throw std::runtime_error(message);}
static llama_token sample(common_sampler * sampler,int step) {
    std::array<llama_token_data,16> values{};for (int i=0;i<16;++i) values[i]={i,float((i*11+step*7)%31)/32,0};
    llama_token_data_array candidates{values.data(),values.size(),-1,false};llama_sampler_apply(common_sampler_get(sampler),&candidates);
    require(candidates.selected>=0 && size_t(candidates.selected)<candidates.size,"MTP sampler selected invalid token");auto token=candidates.data[candidates.selected].id;common_sampler_accept(sampler,token,true);return token;
}
}
extern "C" bool strata_test_mtp_checkpoint(uint64_t * out,size_t count) {
    using namespace strata_mtp_checkpoint_test;
    if (!out || count<15) return false;std::fill(out,out+count,0);
    try {
        strata_mtp_owner_test::metadata_model model;auto cp=llama_context_default_params();cp.n_ctx=256;cp.n_batch=8;cp.n_ubatch=4;cp.n_seq_max=2;cp.kv_unified=true;
        llama_context target(model,cp);cp.ctx_type=LLAMA_CONTEXT_TYPE_MTP;llama_context draft(model,cp);
        require(target.get_sched()==nullptr && draft.get_sched()==nullptr,"Checkpoint fixture unexpectedly owns compute");
        common_params_speculative params;params.draft.ctx_tgt=&target;params.draft.ctx_dft=&draft;params.draft.n_max=3;params.draft.backend_sampling=false;
        common_speculative_impl_draft_mtp driver(params,2),peer(params,2);driver.smpls_cfg.resize(2);driver.chain_h.resize(2);
        const std::string original_pattern="checkpoint-placement-pattern-longer-than-inline-storage";std::string placement_pattern=original_pattern;
        driver.params.tensor_buft_overrides={{placement_pattern.c_str(),nullptr},{nullptr,nullptr}};
        for (int seq=0;seq<2;++seq) {
            driver.verify_h_rows[seq]=3;driver.verify_h[seq].resize(3*128);
            for (size_t i=0;i<driver.verify_h[seq].size();++i) driver.verify_h[seq][i]=float(seq*1000+i)/64;
            driver.pending_h[seq].assign(128,float(seq+1));driver.chain_h[seq].assign(256,float(seq+3));driver.i_batch_beg[seq]=seq*3;driver.i_batch_end[seq]=seq*3+2;driver.i_last[seq]=seq;
            driver.smpls_cfg[seq].seed=42+seq;common_sampler_accept(driver.smpls[seq].get(),seq+1,true);
        }
        driver.n_call_begin=3;driver.n_call_draft=4;driver.n_call_accept=5;driver.n_gen_drafts=6;driver.n_acc_drafts=7;driver.n_gen_tokens=8;driver.n_acc_tokens=9;driver.n_acc_tokens_per_pos={2,3};driver.t_begin_us=10;driver.t_draft_us=11;driver.t_accept_us=12;
        std::vector<float> embedded(128,0.25f),hidden(128,0.5f);llama_pos pos=0;
        const int row=driver.batch.add_embd({embedded.data(),1,128},&pos,0,true);require(row==0,"Native MTP batch embedding preparation failed");
        require(driver.batch.set_embd_state(row,{hidden.data(),1,128}),"Native MTP batch state preparation failed");driver.batch.get();
        const auto pending=driver.pending_h,verification=driver.verify_h,chain=driver.chain_h;const auto begin=driver.i_batch_beg,end=driver.i_batch_end,rows=driver.verify_h_rows,last=driver.i_last;
        std::string error;size_t used=0;auto oracle0=common_sampler_checkpoint_clone(driver.smpls[0].get(),1024*1024,error,&used),oracle1=common_sampler_checkpoint_clone(driver.smpls[1].get(),1024*1024,error,&used);require(oracle0 && oracle1,"Native sampler oracle failed");
        auto checkpoint=strata_mtp_control_checkpoint::capture(driver,91,1024*1024,error);require(bool(checkpoint) && error.empty(),"MTP control capture failed");out[0]=1;out[1]=checkpoint->tracked_visible_bytes();
        const auto identity=driver.checkpoint_identity;
        require(!strata_mtp_control_checkpoint::capture(driver,92,1,error) && driver.checkpoint_identity==identity && driver.pending_h==pending,"Budget refusal mutated checkpoint/source");out[4]=1;
        const auto peer_pending=peer.pending_h;require(!checkpoint->restore(peer,91,error) && peer.pending_h==peer_pending && !checkpoint->restore(driver,92,error) && driver.pending_h==pending,"Foreign or wrong request owner restored");out[3]=2;
        driver.params.ctx_tgt=&draft;require(!checkpoint->restore(driver,91,error) && driver.pending_h==pending,"Changed target context accepted snapshot");driver.params.ctx_tgt=&target;++out[10];
        ++driver.n_embd;require(!checkpoint->restore(driver,91,error) && driver.pending_h==pending,"Changed hidden geometry accepted snapshot");--driver.n_embd;++out[10];
        driver.accept(0,1,false);driver.verify_h[1].assign(128,99);driver.verify_h_rows[1]=1;driver.chain_h.clear();driver.i_batch_beg.assign(2,99);driver.i_batch_end.assign(2,99);driver.i_last.assign(2,99);
        driver.smpls_cfg[0].seed=999;common_sampler_accept(driver.smpls[0].get(),12,true);sample(driver.smpls[1].get(),7);driver.n_call_begin=99;driver.n_call_draft=99;driver.n_call_accept=99;driver.n_gen_drafts=99;driver.n_acc_drafts=99;driver.n_gen_tokens=99;driver.n_acc_tokens=99;driver.n_acc_tokens_per_pos={99};driver.t_begin_us=99;driver.t_draft_us=99;driver.t_accept_us=99;
        embedded.assign(128,-7);hidden.assign(128,-9);placement_pattern.assign(4096,'X');driver.batch.clear();
        require(checkpoint->restore(driver,91,error),"MTP control restore failed");out[2]=1;
        require(driver.pending_h==pending && driver.verify_h==verification && driver.chain_h==chain && driver.i_batch_beg==begin && driver.i_batch_end==end && driver.verify_h_rows==rows && driver.i_last==last,"MTP control rows/indices not restored");
        require(driver.n_call_begin==3 && driver.n_call_draft==4 && driver.n_call_accept==5 && driver.n_gen_drafts==6 && driver.n_acc_drafts==7 && driver.n_gen_tokens==8 && driver.n_acc_tokens==9 && driver.n_acc_tokens_per_pos==std::vector<size_t>({2,3}) && driver.t_begin_us==10 && driver.t_draft_us==11 && driver.t_accept_us==12 && driver.smpls_cfg[0].seed==42,"MTP counters/configuration not restored");
        checkpoint.reset();require(driver.batch.tokens.size()==1 && driver.batch.tokens[0].embd.data!=embedded.data() && driver.batch.tokens[0].state.data!=hidden.data(),"Restored batch still borrows retired input");
        for (size_t i=0;i<128;++i) require(driver.batch.tokens[0].embd.data[i]==0.25f && driver.batch.tokens[0].state.data[i]==0.5f,"Restored batch input lifetime lost");
        require(driver.batch.batch && driver.batch.batch->embd==std::vector<float>(128,0.25f) && driver.batch.batch->state==std::vector<float>(128,0.5f),"Rendered native batch was not deep restored");out[7]=1;
        require(driver.params.tensor_buft_overrides.size()==2 && driver.params.tensor_buft_overrides[0].pattern!=placement_pattern.c_str() && std::string(driver.params.tensor_buft_overrides[0].pattern)==original_pattern && driver.params.tensor_buft_overrides[1].pattern==nullptr,"Borrowed configuration pattern was not deep restored");out[12]=1;
        for (int step=0;step<64;++step) {require(sample(driver.smpls[0].get(),step)==sample(oracle0.get(),step) && sample(driver.smpls[1].get(),step)==sample(oracle1.get(),step),"Restored MTP sampler continuation diverged");++out[6];}
        auto consumed=strata_mtp_control_checkpoint::capture(driver,93,1024*1024,error);require(consumed && consumed->restore(driver,93,error) && !consumed->restore(driver,93,error),"Consumed checkpoint replay accepted");out[9]=1;
        auto older=strata_mtp_control_checkpoint::capture(driver,96,1024*1024,error),newer=strata_mtp_control_checkpoint::capture(driver,97,1024*1024,error);
        require(older && newer && !older->restore(driver,96,error) && newer->restore(driver,97,error),"New capture did not invalidate older snapshot");out[11]=1;
        const auto safe_identity=driver.checkpoint_identity;
        driver.batch.tokens[0].embd.n_rows=SIZE_MAX;require(!strata_mtp_control_checkpoint::capture(driver,98,1024*1024,error) && driver.checkpoint_identity==safe_identity,"Overflow-sized embedding accepted or replaced owner");driver.batch.tokens[0].embd.n_rows=1;++out[13];
        driver.batch.batch->tokens.resize(4097);require(!strata_mtp_control_checkpoint::capture(driver,98,1024*1024,error) && driver.checkpoint_identity==safe_identity,"Oversized rendered batch accepted or replaced owner");driver.batch.batch->tokens.resize(1);++out[13];
        auto stale=strata_mtp_control_checkpoint::capture(driver,94,1024*1024,error);require(bool(stale),"Stale-owner fixture capture failed");driver.begin(0,{});const auto current_pending=driver.pending_h;require(!stale->restore(driver,94,error) && driver.pending_h==current_pending,"New begin accepted stale checkpoint");out[8]=1;
        auto backend_restore=strata_mtp_control_checkpoint::capture(driver,99,1024*1024,error);require(bool(backend_restore),"Backend refusal fixture capture failed");
        driver.backend_chains[0]=llama_sampler_chain_init(llama_sampler_chain_default_params());llama_sampler_chain_add(driver.backend_chains[0],llama_sampler_init_top_k(10));
        require(!backend_restore->restore(driver,99,error) && error=="active backend sampler restore unsupported" && driver.pending_h==current_pending,"Backend-active restore accepted or changed source");out[14]=1;
        require(!strata_mtp_control_checkpoint::capture(driver,95,1024*1024,error) && error=="active backend sampler checkpoint unsupported","Active backend was silently snapshotted");llama_sampler_free(driver.backend_chains[0]);driver.backend_chains[0]=nullptr;out[5]=1;
        return true;
    } catch (const std::exception & e) {std::fprintf(stderr,"MTP_CONTROL_CHECKPOINT_REFUSED %s\n",e.what());return false;}
}
#endif
