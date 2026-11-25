#pragma once
// Included in the owned llama library; exercises the real cache class without weights.
#include <cstdio>
#include <cstdlib>
#include <set>

namespace strata_llama_cache_test {
static void require(bool value,const char * message) {if (!value) throw std::runtime_error(message);}
static uint64_t hash(uint64_t h,const void * data,size_t bytes) {
    for (size_t i=0;i<bytes;++i) h=(h^static_cast<const uint8_t *>(data)[i])*1099511628211ULL;
    return h;
}
static float value(int which,size_t row,size_t c) {
    return c%32==0?127.0f/64:float(int((row*31+c*7+which*19)%253)-126)/64;
}
struct writer : llama_io_write_i {
    std::vector<uint8_t> bytes;
    size_t tensor_calls=0;
    void write(const void * p,size_t n) override {
        require(n<=1024*1024 && bytes.size()<=1024*1024-n,"Bounded llama state exceeded");
        const auto * ptr=static_cast<const uint8_t *>(p);bytes.insert(bytes.end(),ptr,ptr+n);
    }
    void write_tensor(ggml_tensor * t,size_t offset,size_t n) override {
        require(n<=1024*1024,"Bounded state tensor exceeded");std::vector<uint8_t> b(n);
        ggml_backend_tensor_get(t,b.data(),offset,n);write(b.data(),n);++tensor_calls;
    }
    size_t n_bytes() override {return bytes.size();}
};
struct reader : llama_io_read_i {
    const std::vector<uint8_t> & bytes;size_t at=0,tensor_calls=0;
    explicit reader(const std::vector<uint8_t> & b):bytes(b) {}
    void read(void * p,size_t n) override {
        require(at<=bytes.size() && n<=bytes.size()-at,"Truncated llama cache state");std::memcpy(p,bytes.data()+at,n);at+=n;
    }
    void read_tensor(ggml_tensor * t,size_t offset,size_t n) override {
        require(n<=1024*1024,"Bounded restore tensor exceeded");std::vector<uint8_t> b(n);read(b.data(),n);
        ggml_backend_tensor_set(t,b.data(),offset,n);++tensor_calls;
    }
    size_t n_bytes() override {return at;}
};
struct graph_owner {
    ggml_context * ctx=ggml_init({4*1024*1024,nullptr,true});
    ggml_backend_buffer_t gpu=nullptr,host=nullptr;
    ~graph_owner() {if (gpu) ggml_backend_buffer_free(gpu);if (host) ggml_backend_buffer_free(host);if (ctx) ggml_free(ctx);}
};
struct metadata_model : llama_model {
    metadata_model():llama_model(llama_model_default_params()) {}
    void load_stats(llama_model_loader &) override {throw std::runtime_error("Metadata fixture cannot load weights");}
    void load_hparams(llama_model_loader &) override {throw std::runtime_error("Metadata fixture cannot load weights");}
    void load_vocab(llama_model_loader &) override {throw std::runtime_error("Metadata fixture cannot load weights");}
    bool load_tensors(llama_model_loader &) override {throw std::runtime_error("Metadata fixture cannot load weights");}
    void load_arch_hparams(llama_model_loader &) override {throw std::runtime_error("Metadata fixture cannot load weights");}
    void load_arch_tensors(llama_model_loader &) override {throw std::runtime_error("Metadata fixture cannot load weights");}
    std::unique_ptr<llm_graph_context> build_arch_graph(const llm_graph_params &) const override {throw std::runtime_error("Metadata fixture cannot build inference");}
};
struct fixture {
    using caps_fn=bool (*)(ggml_backend_t,uint64_t *,size_t);
    using type_fn=ggml_backend_buffer_type_t (*)(ggml_backend_t);
    using free_fn=bool (*)(ggml_backend_buffer_type_t);
    using stats_fn=bool (*)(ggml_backend_buffer_t,uint64_t *,size_t);
    using policy_fn=bool (*)(ggml_backend_buffer_t,bool (*)(void *),void *,uint64_t);
    ggml_backend_t backend;
    bool sparse,cancelled=false;
    metadata_model model;
    llama_hparams hp{};
    ggml_backend_buffer_type_t type=nullptr;
    free_fn free_type=nullptr;stats_fn stats=nullptr;policy_fn policy=nullptr;
    std::unique_ptr<llama_kv_cache> cache;
    std::vector<std::pair<uint32_t,uint32_t>> rows;
    std::vector<uint8_t> saved;
    uint64_t refs=0,packed=0,refusals=0,output_hash=0,state_hash=0,writer_calls=0,reader_calls=0;
    bool restored=false;
    explicit fixture(ggml_backend_t b,bool s):backend(b),sparse(s) {
        auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(b));
        auto get=[&](const char * name) {auto p=ggml_backend_reg_get_proc_address(reg,name);require(p,"Cache backend capability missing");return p;};
        auto caps=reinterpret_cast<caps_fn>(get("strata_sparse_kv_capabilities_v1"));uint64_t values[6]{};
        require(caps(b,values,6) && values[0]==1 && values[1]>=34*1024*1024 && values[4]==7 && values[5]==1,"Required cache capabilities unsupported");
        stats=reinterpret_cast<stats_fn>(get("strata_sparse_kv_stats_v1"));policy=reinterpret_cast<policy_fn>(get("strata_sparse_kv_policy_v1"));
        free_type=reinterpret_cast<free_fn>(get("strata_sparse_kv_buffer_type_free_v1"));
        type=sparse?reinterpret_cast<type_fn>(get("strata_sparse_kv_buffer_type_v1"))(b):ggml_backend_get_default_buffer_type(b);
        require(type,"Cache buffer type unavailable");
        try {
            model.attn_rot=false;
            hp.n_embd=128;hp.n_layer_all=2;hp.n_embd_head_k_full=64;hp.n_embd_head_v_full=64;
            hp.n_head_arr.fill(2);hp.n_head_kv_arr.fill(1);
            llama_cache_buffer_adapter adapter=[&](ggml_backend_buffer_type_t,ggml_type k,ggml_type v,uint32_t streams,bool transposed) {
                require(k==GGML_TYPE_Q8_0 && v==GGML_TYPE_Q8_0 && streams==1 && !transposed,"Fixture metadata outside discovered capability");return type;
            };
            cache=std::make_unique<llama_kv_cache>(model,false,hp,GGML_TYPE_Q8_0,GGML_TYPE_Q8_0,false,false,true,131072,1,0,LLAMA_SWA_TYPE_NONE,nullptr,llama_kv_cache::layer_filter_cb{},llama_kv_cache::layer_reuse_cb{},llama_kv_cache::layer_share_cb{},"fixture_",adapter);
            require(backed()==(sparse?0:34ULL*1024*1024),"High-level cache did not use selected allocator");
            if (sparse) require(!free_type(type),"Live cache buffer-type lifetime guard failed");
        } catch (...) {cache.reset();if (sparse) free_type(type);type=nullptr;throw;}
    }
    ~fixture() {cache.reset();if (sparse && type) free_type(type);}
    ggml_backend_buffer_t buffer() const {return cache->get_k_storage(0)->buffer;}
    uint64_t backed() const {uint64_t values[6]{};require(stats(buffer(),values,6),"Cache stats unavailable");return values[1];}
    void set_policy(bool cancel,uint64_t reserve=0) {
        if (!sparse) return;cancelled=cancel;
        require(policy(buffer(),[](void * p) {return static_cast<fixture *>(p)->cancelled;},this,reserve),"Sparse policy callback refused");
    }
    llama_kv_cache::slot_info slot(const std::vector<uint32_t> & physical) const {
        llama_kv_cache::slot_info info{};info.s0=0;info.s1=0;info.strm={0};info.idxs={physical};return info;
    }
    ggml_status write_rows(uint32_t first,uint32_t count,uint32_t logical,bool commit) {
        graph_owner own;require(own.ctx,"Graph metadata unavailable");
        std::vector<uint32_t> physical(count);std::vector<llama_pos> positions(count);std::vector<int32_t> nseq(count,1);
        llama_seq_id seq=0;std::vector<llama_seq_id *> seqs(count,&seq);
        for (uint32_t i=0;i<count;++i) {physical[i]=first+i;positions[i]=logical+i;}
        auto sinfo=slot(physical);llama_ubatch batch{};batch.n_tokens=count;batch.n_pos=1;batch.n_seq_tokens=count;batch.n_seqs=1;
        batch.pos=positions.data();batch.n_seq_id=nseq.data();batch.seq_id=seqs.data();
        auto ids_k=cache->build_input_k_idxs(own.ctx,batch),ids_v=cache->build_input_v_idxs(own.ctx,batch);
        own.host=ggml_backend_alloc_ctx_tensors_from_buft(own.ctx,ggml_backend_cpu_buffer_type());require(own.host,"Host indices allocation failed");
        cache->set_input_k_idxs(ids_k,&batch,sinfo);cache->set_input_v_idxs(ids_v,&batch,sinfo);
        auto device_ids_k=ggml_dup_tensor(own.ctx,ids_k),device_ids_v=ggml_dup_tensor(own.ctx,ids_v);
        auto graph=ggml_new_graph_custom(own.ctx,64,false);std::vector<std::pair<ggml_tensor *,std::vector<float>>> inputs;
        for (int il=0;il<2;++il) {
            auto k=ggml_new_tensor_3d(own.ctx,GGML_TYPE_F32,64,1,count),v=ggml_new_tensor_3d(own.ctx,GGML_TYPE_F32,64,1,count);
            for (int which=0;which<2;++which) {
                std::vector<float> data(64*count);for (uint32_t r=0;r<count;++r) for (int c=0;c<64;++c) data[r*64+c]=value(which,logical+r,c);
                inputs.push_back({which?v:k,std::move(data)});
            }
            ggml_build_forward_expand(graph,cache->cpy_k(own.ctx,k,device_ids_k,il,sinfo));
            ggml_build_forward_expand(graph,cache->cpy_v(own.ctx,v,device_ids_v,il,sinfo));
        }
        own.gpu=ggml_backend_alloc_ctx_tensors(own.ctx,backend);require(own.gpu,"Write tensor allocation failed");
        // The full scheduler normally performs these host-index transfers.
        for (auto tensors:{std::make_pair(ids_k,device_ids_k),std::make_pair(ids_v,device_ids_v)}) {
            ggml_backend_tensor_copy(tensors.first,tensors.second);
            std::vector<int64_t> actual(count);ggml_backend_tensor_get(tensors.second,actual.data(),0,actual.size()*8);
            for (uint32_t i=0;i<count;++i) require(actual[i]==physical[i],"Generated cache indices changed during GPU transfer");
        }
        for (const auto & input:inputs) ggml_backend_tensor_set(input.first,input.second.data(),0,input.second.size()*4);
        const auto status=ggml_backend_graph_compute(backend,graph);ggml_backend_synchronize(backend);
        if (status==GGML_STATUS_SUCCESS && commit) {
            cache->apply_ubatch(sinfo,batch);for (uint32_t i=0;i<count;++i) rows.push_back({physical[i],logical+i});
        }
        return status;
    }
    void verify() {
        graph_owner own;require(own.ctx,"Verify metadata unavailable");auto sinfo=slot({0});
        auto graph=ggml_new_graph_custom(own.ctx,32,false);std::vector<ggml_tensor *> outputs;
        auto query=ggml_new_tensor_4d(own.ctx,GGML_TYPE_F32,64,4,2,1);auto mask=ggml_new_tensor_2d(own.ctx,GGML_TYPE_F16,32,4);
        for (int il=0;il<2;++il) {
            auto k=ggml_permute(own.ctx,cache->get_k(own.ctx,il,32,sinfo),0,2,1,3);
            auto v=ggml_permute(own.ctx,cache->get_v(own.ctx,il,32,sinfo),0,2,1,3);
            auto output=ggml_flash_attn_ext(own.ctx,query,k,v,mask,0.125f,0,0);outputs.push_back(output);ggml_build_forward_expand(graph,output);
        }
        own.gpu=ggml_backend_alloc_ctx_tensors(own.ctx,backend);require(own.gpu,"Verify tensor allocation failed");
        std::vector<float> q(512),actual(512);std::vector<ggml_fp16_t> m(128);
        for (int i=0;i<512;++i) q[i]=float((i*3)%29-14)/128;
        for (int b=0;b<4;++b) for (int r=0;r<32;++r) m[b*32+r]=ggml_fp32_to_fp16(r<12+b?0:-std::numeric_limits<float>::infinity());
        ggml_backend_tensor_set(query,q.data(),0,q.size()*4);ggml_backend_tensor_set(mask,m.data(),0,m.size()*2);
        require(ggml_backend_graph_compute(backend,graph)==GGML_STATUS_SUCCESS,"Normal backend cache preflight/compute failed");ggml_backend_synchronize(backend);
        output_hash=1469598103934665603ULL;
        for (auto * out:outputs) {
            ggml_backend_tensor_get(out,actual.data(),0,actual.size()*4);
            for (int b=0;b<4;++b) for (int h=0;h<2;++h) {
                std::vector<double> w(12+b);double top=-1e300,sum=0;
                for (size_t r=0;r<w.size();++r) {double dot=0;for (int c=0;c<64;++c) dot+=double(value(0,r,c))*q[(h*4+b)*64+c];w[r]=dot*.125;top=std::max(top,w[r]);}
                for (auto & x:w) {x=std::exp(x-top);sum+=x;}
                for (int c=0;c<64;++c) {double ref=0;for (size_t r=0;r<w.size();++r) ref+=w[r]*value(1,r,c)/sum;
                    require(std::isfinite(actual[(b*2+h)*64+c]) && std::abs(actual[(b*2+h)*64+c]-ref)<=0.002,"High-level independent attention mismatch");++refs;}
            }
            output_hash=hash(output_hash,actual.data(),actual.size()*4);
        }
        for (int il=0;il<2;++il) for (int which=0;which<2;++which) {
            auto t=which?cache->get_v(own.ctx,il,131072,sinfo):cache->get_k_storage(il);
            for (const auto & row:rows) {
                std::vector<float> source(64);for (int c=0;c<64;++c) source[c]=value(which,row.second,c);
                uint8_t expected[68],got[68];ggml_quantize_chunk(GGML_TYPE_Q8_0,source.data(),expected,0,1,64,nullptr);
                ggml_backend_tensor_get(t,got,size_t(row.first)*68,68);require(std::memcmp(got,expected,68)==0,"Real cache packed Q8 row differs");packed+=68;
            }
        }
    }
    void operation(const std::string & command) {
        if (command=="write") {require(rows.empty(),"Duplicate initial write");require(write_rows(0,16,0,true)==GGML_STATUS_SUCCESS,"Initial high-level write failed");}
        else if (command=="verify") verify();
        else if (command=="refuse") {
            if (sparse) {
                const auto old=backed();writer original;cache->state_write(original);
                for (bool cancellation:{true,false}) {
                    set_policy(cancellation,cancellation?0:128ULL*1024*1024*1024);
                    const auto status=write_rows(65000,1,16,false);set_policy(false);
                    require(status==(cancellation?GGML_STATUS_ABORTED:GGML_STATUS_ALLOC_FAILED),"Cancellation/pressure refusal status differs");
                    require(backed()==old,"Refused graph grew cache backing");writer current;cache->state_write(current);
                    require(current.bytes==original.bytes,"Refused graph changed real cache state");++refusals;
                }
            }
        } else if (command=="grow") require(write_rows(65000,1,16,true)==GGML_STATUS_SUCCESS,"Admitted high-level growth failed");
        else if (command=="save") {writer io;cache->state_write(io);saved=io.bytes;writer_calls=io.tensor_calls;state_hash=hash(1469598103934665603ULL,saved.data(),saved.size());}
        else if (command=="clear") {require(!saved.empty(),"Save before clear");cache->clear(true);require(cache->get_cells(0).get_used()==0,"Cache metadata clear failed");}
        else if (command=="restore") {
            reader io(saved);cache->state_read(io);require(io.at==saved.size(),"Llama state reader did not consume all bytes");reader_calls=io.tensor_calls;
            writer roundtrip;cache->state_write(roundtrip);require(roundtrip.bytes==saved,"Canonical llama cache state did not round-trip");
            for (size_t i=0;i<rows.size();++i) rows[i].first=i;restored=true;
        } else require(command=="idle","Unknown real-cache operation");
    }
    void snapshot(uint64_t * out) const {
        uint64_t native[6]{};require(stats(buffer(),native,6),"Real-cache native stats unavailable");
        out[0]=native[0];out[1]=native[1];out[2]=native[3];out[3]=refs;out[4]=packed;out[5]=refusals;out[6]=saved.size();out[7]=output_hash;
        out[8]=state_hash;out[9]=cache->get_cells(0).get_used();out[10]=writer_calls;out[11]=reader_calls;out[12]=restored;out[13]=native[4];
    }
};
}
extern "C" LLAMA_API bool strata_llama_cache_fixture_v1(ggml_backend_t backend,const char * command,bool sparse,uint64_t * out,size_t count) {
    static std::unique_ptr<strata_llama_cache_test::fixture> owner;
    const char * flag=std::getenv("STRATA_LLAMA_SPARSE_CACHE_FIXTURE");
    if (!flag || std::strcmp(flag,"1")!=0 || !command || !out || count<14) return false;
    try {
        std::fill(out,out+count,0);
        if (std::strcmp(command,"create")==0) {strata_llama_cache_test::require(!owner,"Duplicate cache owner");owner=std::make_unique<strata_llama_cache_test::fixture>(backend,sparse);}
        else if (std::strcmp(command,"release")==0) {owner.reset();return true;}
        else if (owner) owner->operation(command);
        else strata_llama_cache_test::require(std::strcmp(command,"idle")==0,"Create cache first");
        if (owner) owner->snapshot(out);return true;
    } catch (const std::exception & error) {std::fprintf(stderr,"LLAMA_CACHE_FIXTURE_FAILED %s\n",error.what());return false;}
}
