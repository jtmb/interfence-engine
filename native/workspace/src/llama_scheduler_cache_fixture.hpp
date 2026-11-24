#pragma once
#include <fstream>

namespace strata_scheduler_cache_test {
using strata_llama_cache_test::require;
using strata_llama_cache_test::hash;
using strata_llama_cache_test::writer;
using strata_llama_cache_test::reader;
using strata_llama_cache_test::metadata_model;

struct recipe {
    uint32_t target,draft,width,heads,kv_heads,cells,rot_k,rot_v;
    explicit recipe(const char * path) {
        require(path,"Explicit saved-cache recipe required");std::ifstream in(path);
        uint64_t v[8]{};for (auto & n:v) require(bool(in>>n),"Incomplete cache recipe");
        std::string extra;require(!(in>>extra),"Extra cache recipe fields");
        require(v[0]>0 && v[0]<=64 && v[1]>0 && v[1]<=64 && v[2]>0 && v[2]<=512 && v[2]%64==0 &&
            v[3]>0 && v[3]<=32 && v[4]>0 && v[4]<=v[3] && v[3]%v[4]==0 && v[5]>=65536 && v[5]<=131072 &&
            v[6]==v[2] && v[7]==64,"Unsupported bounded scheduler recipe");
        target=v[0];draft=v[1];width=v[2];heads=v[3];kv_heads=v[4];cells=v[5];rot_k=v[6];rot_v=v[7];
        require(capacity()<=2ULL*1024*1024*1024 && row_bytes()*cells<=256ULL*1024*1024,"Cache recipe exceeds explicit safety ceiling");
    }
    size_t row_bytes() const {return size_t(width)*kv_heads/32*34;}
    uint64_t capacity() const {return 2ULL*(target+draft)*row_bytes()*cells;}
};
struct component {
    metadata_model model;
    llama_hparams hp{};
    std::unique_ptr<llama_kv_cache> cache;
    uint32_t layers;
    component(const recipe & r,uint32_t n,ggml_backend_buffer_type_t type):layers(n) {
        hp.n_embd=r.width*r.heads;hp.n_layer_all=n;hp.n_embd_head_k_full=r.width;hp.n_embd_head_v_full=r.width;
        hp.n_head_arr.fill(r.heads);hp.n_head_kv_arr.fill(r.kv_heads);
        llama_cache_buffer_adapter adapter=[type](ggml_backend_buffer_type_t,ggml_type k,ggml_type v,uint32_t streams,bool transposed) {
            require(k==GGML_TYPE_Q8_0 && v==GGML_TYPE_Q8_0 && streams==1 && !transposed,"Unsupported full-cache metadata");return type;
        };
        cache=std::make_unique<llama_kv_cache>(model,false,hp,GGML_TYPE_Q8_0,GGML_TYPE_Q8_0,false,false,true,r.cells,1,0,
            LLAMA_SWA_TYPE_NONE,nullptr,llama_kv_cache::layer_filter_cb{},llama_kv_cache::layer_reuse_cb{},llama_kv_cache::layer_share_cb{},"scheduler_",adapter);
        ggml_context_ptr ctx{ggml_init({64*ggml_tensor_overhead(),nullptr,true})};require(bool(ctx),"Rotation metadata context failed");
        auto k=cache->build_input_k_rot(ctx.get()),v=cache->build_input_v_rot(ctx.get());
        require(k && v && k->ne[0]==r.rot_k && v->ne[0]==r.rot_v,"Original cache rotation metadata changed");
    }
};
struct graph_owner {
    ggml_backend_sched_t sched;
    ggml_context * ctx=nullptr;
    ggml_backend_buffer_t host=nullptr;
    explicit graph_owner(ggml_backend_sched_t s):sched(s) {
        ggml_backend_sched_synchronize(sched);ggml_backend_sched_reset(sched);
        ctx=ggml_init({8*1024*1024,nullptr,true});require(ctx,"Scheduler graph context allocation failed");
    }
    ~graph_owner() {
        ggml_backend_sched_synchronize(sched);ggml_backend_sched_reset(sched);
        if (host) ggml_backend_buffer_free(host);if (ctx) ggml_free(ctx);
    }
};
struct fixture {
    using stats_fn=bool (*)(ggml_backend_buffer_t,uint64_t *,size_t);
    using policy_fn=bool (*)(ggml_backend_buffer_t,bool (*)(void *),void *,uint64_t);
    using free_fn=bool (*)(ggml_backend_buffer_type_t);
    using abort_fn=void (*)(ggml_backend_t,bool (*)(void *),void *);
    recipe r;
    ggml_backend_t gpu,cpu=nullptr;
    ggml_backend_sched_t sched=nullptr;
    ggml_backend_buffer_type_t type=nullptr;
    bool sparse;
    stats_fn stats=nullptr;policy_fn policy=nullptr;free_fn free_type=nullptr;abort_fn set_abort=nullptr;
    std::vector<std::unique_ptr<component>> parts;
    std::set<ggml_backend_buffer_t> buffers;
    std::vector<std::pair<uint32_t,uint32_t>> rows;
    std::vector<std::vector<uint8_t>> saved;
    uint64_t refs=0,packed=0,refusals=0,output_hash=0,state_hash=0,state_bytes=0;
    uint64_t submitted=0,synchronized=0,retired=0,abort_checks=0,host_checks=0,splits=0;
    bool restored=false;
    struct request {
        fixture & f;bool cancelled;uint64_t checks=0;
        request(fixture & owner,bool cancel):f(owner),cancelled(cancel) {
            ggml_backend_sched_synchronize(f.sched);
            f.set_abort(f.gpu,[](void * ptr) {auto & self=*static_cast<request *>(ptr);++self.checks;return self.cancelled;},this);
        }
        ~request() {
            ggml_backend_sched_synchronize(f.sched);++f.synchronized;
            f.set_abort(f.gpu,nullptr,nullptr);f.abort_checks+=checks;++f.retired;
        }
    };
    fixture(ggml_backend_t backend,bool s,const char * path):r(path),gpu(backend),sparse(s) {
        auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(gpu));
        auto get=[&](const char * n) {auto p=ggml_backend_reg_get_proc_address(reg,n);require(p,"Scheduler cache capability absent");return p;};
        using caps_fn=bool (*)(ggml_backend_t,uint64_t *,size_t);uint64_t caps[7]{};
        require(reinterpret_cast<caps_fn>(get("strata_sparse_kv_capabilities_v2"))(gpu,caps,7) && caps[0]==2 && r.capacity()<=caps[1],"Full cache capability unsupported");
        stats=reinterpret_cast<stats_fn>(get("strata_sparse_kv_stats_v1"));policy=reinterpret_cast<policy_fn>(get("strata_sparse_kv_policy_v1"));
        free_type=reinterpret_cast<free_fn>(get("strata_sparse_kv_buffer_type_free_v1"));set_abort=reinterpret_cast<abort_fn>(get("ggml_backend_set_abort_callback"));
        using type_fn=ggml_backend_buffer_type_t (*)(ggml_backend_t,uint64_t);
        type=sparse?reinterpret_cast<type_fn>(get("strata_sparse_kv_buffer_type_v2"))(gpu,r.capacity()):ggml_backend_get_default_buffer_type(gpu);
        require(type,"Explicit large-cache allocator refused");
        try {
            auto dev=ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_CPU);require(dev,"Scheduler requires real CPU backend");
            cpu=ggml_backend_dev_init(dev,nullptr);require(cpu,"CPU backend initialization failed");
            ggml_backend_t backends[]={gpu,cpu};sched=ggml_backend_sched_new(backends,nullptr,2,1024,false,true);require(sched,"Real scheduler unavailable");
            parts.push_back(std::make_unique<component>(r,r.target,type));parts.push_back(std::make_unique<component>(r,r.draft,type));
            ggml_context_ptr ctx{ggml_init({1024*ggml_tensor_overhead(),nullptr,true})};require(bool(ctx),"Cache census metadata failed");
            auto sinfo=slot({0});
            for (const auto & part:parts) for (uint32_t il=0;il<part->layers;++il) {
                auto k=part->cache->get_k_storage(il),v=part->cache->get_v(ctx.get(),il,r.cells,sinfo);
                buffers.insert(k->buffer);buffers.insert(v->view_src?v->view_src->buffer:v->buffer);
            }
            require(!buffers.count(nullptr),"Unknown cache buffer ownership");
            require(total(false)==r.capacity() && total(true)==(sparse?0:r.capacity()),"Full cache allocation footprint differs");
            if (sparse) require(!free_type(type),"Live buffer-type release was not refused");
        } catch (...) {cleanup();throw;}
    }
    ~fixture() {cleanup();}
    void cleanup() {
        if (sched) {ggml_backend_sched_synchronize(sched);set_abort(gpu,nullptr,nullptr);ggml_backend_sched_free(sched);sched=nullptr;}
        parts.clear();buffers.clear();if (sparse && type) {free_type(type);type=nullptr;}
        if (cpu) {ggml_backend_free(cpu);cpu=nullptr;}
    }
    static llama_kv_cache::slot_info slot(const std::vector<uint32_t> & physical) {
        llama_kv_cache::slot_info info{};info.s0=0;info.s1=0;info.strm={0};info.idxs={physical};return info;
    }
    uint64_t total(bool backing) const {
        uint64_t sum=0;for (auto buffer:buffers) {uint64_t v[6]{};require(stats(buffer,v,6),"Cache buffer stats unavailable");sum+=v[backing?1:0];}return sum;
    }
    uint64_t addresses() const {
        uint64_t h=1469598103934665603ULL;for (auto b:buffers) {uint64_t v[6]{};require(stats(b,v,6),"Cache address stats missing");h=hash(h,&v[3],8);}return h;
    }
    static float value(int which,uint32_t row,uint32_t c) {return strata_llama_cache_test::value(which,row,c);}
    std::vector<std::vector<uint8_t>> state() const {
        std::vector<std::vector<uint8_t>> result;
        for (const auto & part:parts) {writer io;part->cache->state_write(io);result.push_back(std::move(io.bytes));}return result;
    }
    ggml_status write_rows(uint32_t first,uint32_t count,uint32_t logical,bool commit,bool cancel=false) {
        graph_owner own(sched);
        std::vector<uint32_t> physical(count);std::vector<llama_pos> positions(count);std::vector<int32_t> nseq(count,1);
        llama_seq_id seq=0;std::vector<llama_seq_id *> seqs(count,&seq);
        for (uint32_t i=0;i<count;++i) {physical[i]=first+i;positions[i]=logical+i;}
        auto sinfo=slot(physical);llama_ubatch batch{};batch.n_tokens=count;batch.n_pos=1;batch.n_seq_tokens=count;batch.n_seqs=1;
        batch.pos=positions.data();batch.n_seq_id=nseq.data();batch.seq_id=seqs.data();
        std::vector<std::pair<ggml_tensor *,ggml_tensor *>> ids;
        for (const auto & part:parts) ids.push_back({part->cache->build_input_k_idxs(own.ctx,batch),part->cache->build_input_v_idxs(own.ctx,batch)});
        auto k=ggml_new_tensor_3d(own.ctx,GGML_TYPE_F32,r.width,r.kv_heads,count),v=ggml_dup_tensor(own.ctx,k);
        ggml_set_input(k);ggml_set_input(v);
        own.host=ggml_backend_alloc_ctx_tensors_from_buft(own.ctx,ggml_backend_cpu_buffer_type());require(own.host,"Host input allocation failed");
        for (size_t i=0;i<parts.size();++i) {parts[i]->cache->set_input_k_idxs(ids[i].first,&batch,sinfo);parts[i]->cache->set_input_v_idxs(ids[i].second,&batch,sinfo);}
        const size_t columns=r.width*r.kv_heads;std::vector<float> inputs[2];
        for (int which=0;which<2;++which) {
            inputs[which].resize(count*columns);for (uint32_t row=0;row<count;++row) for (size_t c=0;c<columns;++c) inputs[which][row*columns+c]=value(which,logical+row,c);
            ggml_backend_tensor_set(which?v:k,inputs[which].data(),0,inputs[which].size()*4);
        }
        auto graph=ggml_new_graph_custom(own.ctx,512,false);
        for (size_t p=0;p<parts.size();++p) for (uint32_t il=0;il<parts[p]->layers;++il) {
            auto a=parts[p]->cache->cpy_k(own.ctx,k,ids[p].first,il,sinfo),b=parts[p]->cache->cpy_v(own.ctx,v,ids[p].second,il,sinfo);
            ggml_backend_sched_set_tensor_backend(sched,a,gpu);ggml_backend_sched_set_tensor_backend(sched,b,gpu);
            ggml_build_forward_expand(graph,a);ggml_build_forward_expand(graph,b);
        }
        require(ggml_backend_sched_alloc_graph(sched,graph),"Scheduler cache-write allocation failed");
        ggml_status status;
        {
            request owner(*this,cancel);++submitted;status=ggml_backend_sched_graph_compute_async(sched,graph);
            splits+=ggml_backend_sched_get_n_splits(sched);
            ggml_backend_sched_synchronize(sched);
            if (sparse) require(owner.checks>0,"Request abort userdata did not reach Vulkan submission");
        }
        for (size_t p=0;p<ids.size();++p) for (auto t:{ids[p].first,ids[p].second}) {
            std::vector<int64_t> got(count);ggml_backend_tensor_get(t,got.data(),0,count*8);
            for (uint32_t i=0;i<count;++i) {require(got[i]==physical[i],"Scheduler modified generated host indices");++host_checks;}
        }
        for (int which=0;which<2;++which) {
            std::vector<float> got(inputs[which].size());ggml_backend_tensor_get(which?v:k,got.data(),0,got.size()*4);
            require(got==inputs[which],"Scheduler modified read-only host KV inputs");host_checks+=got.size();
        }
        if (status==GGML_STATUS_SUCCESS && commit) {
            for (auto & part:parts) part->cache->apply_ubatch(sinfo,batch);
            for (uint32_t i=0;i<count;++i) rows.push_back({physical[i],logical+i});
        }
        return status;
    }
    void verify() {
        graph_owner own(sched);auto sinfo=slot({0});
        auto query=ggml_new_tensor_4d(own.ctx,GGML_TYPE_F32,r.width,4,r.heads,1),mask=ggml_new_tensor_2d(own.ctx,GGML_TYPE_F16,32,4);
        ggml_set_input(query);ggml_set_input(mask);
        own.host=ggml_backend_alloc_ctx_tensors_from_buft(own.ctx,ggml_backend_cpu_buffer_type());require(own.host,"Host attention input allocation failed");
        const size_t size=size_t(r.width)*4*r.heads;std::vector<float> q(size);std::vector<ggml_fp16_t> m(128);
        for (size_t i=0;i<size;++i) q[i]=float(int((i*3)%29)-14)/128;
        for (int b=0;b<4;++b) for (int row=0;row<32;++row) m[b*32+row]=ggml_fp32_to_fp16(row<12+b?0:-std::numeric_limits<float>::infinity());
        ggml_backend_tensor_set(query,q.data(),0,q.size()*4);ggml_backend_tensor_set(mask,m.data(),0,m.size()*2);
        auto graph=ggml_new_graph_custom(own.ctx,512,false);std::vector<ggml_tensor *> outputs;
        for (const auto & part:parts) for (uint32_t il=0;il<part->layers;++il) {
            auto k=ggml_permute(own.ctx,part->cache->get_k(own.ctx,il,32,sinfo),0,2,1,3),v=ggml_permute(own.ctx,part->cache->get_v(own.ctx,il,32,sinfo),0,2,1,3);
            auto out=ggml_flash_attn_ext(own.ctx,query,k,v,mask,0.125f,0,0);outputs.push_back(out);
            ggml_backend_sched_set_tensor_backend(sched,out,gpu);ggml_build_forward_expand(graph,out);
        }
        require(ggml_backend_sched_alloc_graph(sched,graph),"Scheduler attention allocation failed");
        std::vector<std::vector<float>> actual(outputs.size(),std::vector<float>(size));
        {
            request owner(*this,false);++submitted;
            require(ggml_backend_sched_graph_compute_async(sched,graph)==GGML_STATUS_SUCCESS,"Scheduler attention failed");splits+=ggml_backend_sched_get_n_splits(sched);
            for (size_t i=0;i<outputs.size();++i) ggml_backend_tensor_get_async(gpu,outputs[i],actual[i].data(),0,size*4);
            ggml_backend_sched_synchronize(sched);
        }
        output_hash=1469598103934665603ULL;
        for (const auto & output:actual) {
            for (int b=0;b<4;++b) for (uint32_t h=0;h<r.heads;++h) {
                std::vector<double> weights(12+b);double top=-1e300,sum=0;const uint32_t kv_head=h/(r.heads/r.kv_heads);
                for (size_t row=0;row<weights.size();++row) {double dot=0;for (uint32_t c=0;c<r.width;++c) dot+=double(value(0,row,kv_head*r.width+c))*q[(h*4+b)*r.width+c];weights[row]=dot*.125;top=std::max(top,weights[row]);}
                for (auto & w:weights) {w=std::exp(w-top);sum+=w;}
                for (uint32_t c=0;c<r.width;++c) {
                    double expected=0;for (size_t row=0;row<weights.size();++row) expected+=weights[row]*value(1,row,kv_head*r.width+c)/sum;
                    const float got=output[(b*r.heads+h)*r.width+c];
                    require(std::isfinite(got) && std::abs(got-expected)<=0.002,"Full-footprint scheduler attention mismatch");++refs;
                }
            }
            output_hash=hash(output_hash,output.data(),output.size()*4);
        }
        for (const auto & part:parts) for (uint32_t il=0;il<part->layers;++il) for (int which=0;which<2;++which) {
            auto t=which?part->cache->get_v(own.ctx,il,r.cells,sinfo):part->cache->get_k_storage(il);
            for (const auto & row:rows) {
                std::vector<float> source(r.width*r.kv_heads);for (size_t c=0;c<source.size();++c) source[c]=value(which,row.second,c);
                std::vector<uint8_t> expected(r.row_bytes()),got(r.row_bytes());ggml_quantize_chunk(GGML_TYPE_Q8_0,source.data(),expected.data(),0,1,source.size(),nullptr);
                ggml_backend_tensor_get(t,got.data(),size_t(row.first)*r.row_bytes(),got.size());require(got==expected,"Scheduler cache packed bytes differ");packed+=got.size();
            }
        }
    }
    void operation(const std::string & command) {
        if (command=="write") {require(rows.empty(),"Duplicate scheduler write");require(write_rows(0,16,0,true)==GGML_STATUS_SUCCESS,"Initial scheduled write failed");}
        else if (command=="verify") verify();
        else if (command=="refuse" && sparse) {
            const auto before=state();const auto backing=total(true),address=addresses();
            for (bool cancel:{true,false}) {
                for (auto b:buffers) require(policy(b,nullptr,nullptr,cancel?0:128ULL*1024*1024*1024),"Policy admission failed");
                const auto status=write_rows(65000,1,16,false,cancel);
                for (auto b:buffers) require(policy(b,nullptr,nullptr,0),"Policy retirement failed");
                require(status==(cancel?GGML_STATUS_ABORTED:GGML_STATUS_ALLOC_FAILED),"Scheduler did not propagate exact refusal status");
                require(total(true)==backing && addresses()==address && state()==before,"Refused scheduler owner changed canonical state/backing");++refusals;
            }
        } else if (command=="grow") require(write_rows(65000,1,16,true)==GGML_STATUS_SUCCESS,"Next request owner failed after refusal");
        else if (command=="save") {saved=state();state_hash=1469598103934665603ULL;state_bytes=0;for (auto & bytes:saved) {state_hash=hash(state_hash,bytes.data(),bytes.size());state_bytes+=bytes.size();}}
        else if (command=="clear") {require(!saved.empty(),"Save first");for (auto & part:parts) {part->cache->clear(true);require(part->cache->get_cells(0).get_used()==0,"Metadata clear failed");}}
        else if (command=="restore") {
            require(saved.size()==parts.size(),"Missing component state");
            for (size_t i=0;i<parts.size();++i) {reader io(saved[i]);parts[i]->cache->state_read(io);require(io.n_bytes()==saved[i].size(),"State reader did not consume component");}
            require(state()==saved,"Full-footprint canonical cache state differs after restore");for (size_t i=0;i<rows.size();++i) rows[i].first=i;restored=true;
        } else require(command=="idle" || command=="refuse","Unknown scheduler-cache operation");
    }
    void snapshot(uint64_t * out) const {
        out[0]=r.capacity();out[1]=total(true);out[2]=addresses();out[3]=refs;out[4]=packed;out[5]=refusals;out[6]=state_bytes;out[7]=output_hash;out[8]=state_hash;
        out[9]=parts[0]->cache->get_cells(0).get_used();out[10]=submitted;out[11]=synchronized;out[12]=retired;out[13]=abort_checks;out[14]=host_checks;out[15]=splits;
        out[16]=buffers.size();out[17]=r.target+r.draft;out[18]=r.width;out[19]=r.heads;out[20]=r.kv_heads;out[21]=r.cells;out[22]=r.rot_k;out[23]=r.rot_v;out[24]=restored;
    }
};
}
extern "C" LLAMA_API bool strata_scheduler_cache_fixture_v1(ggml_backend_t backend,const char * command,bool sparse,const char * recipe,uint64_t * out,size_t count) {
    static std::unique_ptr<strata_scheduler_cache_test::fixture> owner;
    const char * flag=std::getenv("STRATA_LLAMA_SCHEDULER_CACHE_FIXTURE");
    if (!flag || std::strcmp(flag,"1")!=0 || !command || !out || count<25) return false;
    try {
        std::fill(out,out+count,0);
        if (std::strcmp(command,"create")==0) {strata_scheduler_cache_test::require(!owner,"Duplicate scheduler owner");owner=std::make_unique<strata_scheduler_cache_test::fixture>(backend,sparse,recipe);}
        else if (std::strcmp(command,"release")==0) {owner.reset();return true;}
        else if (owner) owner->operation(command);
        else strata_scheduler_cache_test::require(std::strcmp(command,"idle")==0,"Create scheduler cache first");
        if (owner) owner->snapshot(out);return true;
    } catch (const std::exception & error) {std::fprintf(stderr,"SCHEDULER_CACHE_FIXTURE_FAILED %s\n",error.what());return false;}
}
