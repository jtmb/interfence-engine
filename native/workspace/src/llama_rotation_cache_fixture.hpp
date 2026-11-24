#pragma once
#include <filesystem>

namespace strata_rotation_cache_test {
using strata_scheduler_cache_test::recipe;
using strata_scheduler_cache_test::require;
using strata_scheduler_cache_test::hash;
using base_fixture=strata_scheduler_cache_test::fixture;

static void capture(const std::string & name,const void * data,size_t bytes) {
    const char * root=std::getenv("STRATA_ROTATION_CAPTURE_DIR");if (!root) return;
    require(bytes<=4*1024*1024,"Rotation capture extent exceeded");auto path=std::filesystem::path(root)/(name+".bin");
    require(!std::filesystem::exists(path),"Preserve previous rotation input capture");
    std::ofstream out(path,std::ios::binary);require(bool(out),"Rotation capture open failed");out.write(static_cast<const char *>(data),bytes);require(bool(out),"Rotation capture write failed");
}
static void capture_attention_tensor(const char * name,const ggml_tensor * tensor) {
    require(tensor && (tensor->type==GGML_TYPE_F32 || tensor->type==GGML_TYPE_F16),"Captured attention tensor type differs");
    const size_t bytes=ggml_nbytes(tensor);require(bytes<=4*1024*1024,"Attention tensor capture bound exceeded");
    std::vector<uint8_t> data(bytes);ggml_backend_tensor_get(tensor,data.data(),0,bytes);capture(name,data.data(),bytes);
    std::fprintf(stderr,"STRATA_ATTN_TENSOR {\"name\":\"%s\",\"type\":%d,\"bytes\":%zu,\"ne\":[%lld,%lld,%lld,%lld],\"nb\":[%zu,%zu,%zu,%zu]}\n",name,int(tensor->type),bytes,
        (long long)tensor->ne[0],(long long)tensor->ne[1],(long long)tensor->ne[2],(long long)tensor->ne[3],tensor->nb[0],tensor->nb[1],tensor->nb[2],tensor->nb[3]);
}

static int sign(uint32_t row,uint32_t col) {
    uint32_t bits=row&col;int result=1;while (bits) {result=-result;bits&=bits-1;}return result;
}
static std::vector<float> rotate(const std::vector<float> & input,uint32_t n) {
    require(n && input.size()%n==0,"Independent rotation extent differs");std::vector<float> output(input.size());
    const double scale=1/std::sqrt(double(n));
    for (size_t block=0;block<input.size();block+=n) for (uint32_t row=0;row<n;++row) {
        double sum=0;for (uint32_t col=0;col<n;++col) sum+=sign(row,col)*double(input[block+col]);output[block+row]=float(sum*scale);
    }
    return output;
}
static std::vector<float> quantized_row(const recipe & r,int which,uint32_t row,std::vector<uint8_t> * bytes=nullptr) {
    std::vector<float> input(r.width*r.kv_heads);
    for (size_t c=0;c<input.size();++c) input[c]=base_fixture::value(which,row,c);
    auto transformed=rotate(input,which?r.rot_v:r.rot_k);std::vector<uint8_t> packed(r.row_bytes());
    ggml_quantize_chunk(GGML_TYPE_Q8_0,transformed.data(),packed.data(),0,1,transformed.size(),nullptr);
    std::vector<float> result(input.size());
    for (size_t block=0;block<input.size()/32;++block) {
        ggml_fp16_t half;std::memcpy(&half,packed.data()+block*34,2);const float scale=ggml_fp16_to_fp32(half);
        for (size_t c=0;c<32;++c) {int8_t q;std::memcpy(&q,packed.data()+block*34+2+c,1);result[block*32+c]=scale*q;}
    }
    if (bytes) *bytes=std::move(packed);return result;
}
struct graph_owner {
    base_fixture & f;
    llm_graph_result result{2048};
    ggml_backend_buffer_t host=nullptr;
    std::vector<std::unique_ptr<llama_kv_cache_context>> contexts;
    std::vector<std::unique_ptr<llm_graph_input_attn_kv>> inputs;
    explicit graph_owner(base_fixture & fixture):f(fixture) {ggml_backend_sched_synchronize(f.sched);ggml_backend_sched_reset(f.sched);}
    ~graph_owner() {ggml_backend_sched_synchronize(f.sched);ggml_backend_sched_reset(f.sched);if (host) ggml_backend_buffer_free(host);}
};
struct fixture : base_fixture {
    uint64_t rotation_graphs=0,full_builder_graphs=0;
    fixture(ggml_backend_t b,bool s,const char * path):base_fixture(b,s,path) {}
    llm_graph_params params(graph_owner & own,uint32_t count) {
        llm_graph_params p{};p.hparams=parts[0]->hp;p.cparams.flash_attn=true;p.cparams.offload_kqv=true;p.cparams.n_ctx=r.cells;
        p.ubatch.n_tokens=count;p.ubatch.n_pos=1;p.ubatch.n_seq_tokens=count;p.ubatch.n_seqs=1;p.sched=sched;p.backend_cpu=cpu;p.res=&own.result;return p;
    }
    void fill_rotation(llama_kv_cache & cache,ggml_tensor * k,ggml_tensor * v) {
        cache.set_input_k_rot(k);cache.set_input_v_rot(v);
        for (auto t:{k,v}) {
            require(t && t->type==GGML_TYPE_F32 && t->ne[0]==t->ne[1],"Real rotation input tensor missing");
            std::vector<float> matrix(ggml_nelements(t));ggml_backend_tensor_get(t,matrix.data(),0,matrix.size()*4);
            const uint32_t n=t->ne[0];const float scale=float(1/std::sqrt(double(n)));
            for (uint32_t row=0;row<n;++row) for (uint32_t col=0;col<n;++col) {
                require(matrix[row*n+col]==sign(row,col)*scale,"Native Hadamard input differs from independent matrix");++host_checks;
            }
        }
    }
    void check_outputs(const std::vector<std::vector<float>> & outputs,uint32_t count,const char * path,uint32_t n_kv) {
        std::vector<std::vector<float>> keys,values;
        for (uint32_t row=0;row<16;++row) {keys.push_back(quantized_row(r,0,row));values.push_back(quantized_row(r,1,row));}
        std::vector<float> expected(size_t(r.width)*r.heads*count);double maximum=0;
        for (uint32_t b=0;b<count;++b) for (uint32_t h=0;h<r.heads;++h) {
            std::vector<float> query(r.width);for (uint32_t c=0;c<r.width;++c) query[c]=float(int((((h*count+b)*r.width+c)*3)%29)-14)/128;
            query=rotate(query,r.rot_k);const uint32_t kv=h/(r.heads/r.kv_heads),valid=std::min<uint32_t>(12+b,16);
            std::vector<double> w(valid);double top=-1e300,total=0;
            for (uint32_t row=0;row<valid;++row) {double sum=0;for (uint32_t c=0;c<r.width;++c) sum+=double(query[c])*keys[row][kv*r.width+c];w[row]=sum*.125;top=std::max(top,w[row]);}
            for (auto & v:w) {v=std::exp(v-top);total+=v;}
            std::vector<float> rotated(r.width);
            for (uint32_t c=0;c<r.width;++c) {double sum=0;for (uint32_t row=0;row<valid;++row) sum+=w[row]*values[row][kv*r.width+c]/total;rotated[c]=float(sum);}
            auto result=rotate(rotated,r.rot_v);std::copy(result.begin(),result.end(),expected.begin()+(b*r.heads+h)*r.width);
        }
        if (std::getenv("STRATA_ROTATION_CAPTURE_DIR")) {
            const std::string tag=std::string(path)+"-queries-"+std::to_string(count)+"-span-"+std::to_string(n_kv);
            capture(tag+"-CPU-attention",expected.data(),expected.size()*4);
            for (size_t i=0;i<outputs.size();++i) capture(tag+"-GPU-attention-"+std::to_string(i),outputs[i].data(),outputs[i].size()*4);
        }
        output_hash=1469598103934665603ULL;
        for (const auto & output:outputs) {
            require(output.size()==expected.size(),"Native rotated attention output size differs");
            for (size_t i=0;i<output.size();++i) {
                double error=std::abs(double(output[i])-expected[i]);maximum=std::max(maximum,error);
                if (!std::isfinite(output[i]) || error>0.002) {
                    std::fprintf(stderr,"ROTATION_NUMERIC_FAILED path=%s index=%zu actual=%.9g expected=%.9g error=%.9g tolerance=0.002\n",path,i,output[i],expected[i],error);
                    throw std::runtime_error("Native rotation attention differs from quantized CPU reference");
                }
                ++refs;
            }
            output_hash=hash(output_hash,output.data(),output.size()*4);
        }
        std::fprintf(stderr,"ROTATION_REFERENCE path=%s queries=%u n_kv=%u layers=%zu checks=%zu max_abs_error=%.9g tolerance=0.002\n",path,count,n_kv,outputs.size(),outputs.size()*expected.size(),maximum);
    }
    void read_outputs(const std::vector<ggml_tensor *> & tensors,std::vector<std::vector<float>> & values) {
        for (size_t i=0;i<tensors.size();++i) {
            values[i].resize(ggml_nelements(tensors[i]));ggml_backend_tensor_get_async(gpu,tensors[i],values[i].data(),0,values[i].size()*4);
        }
        ggml_backend_sched_synchronize(sched);
    }
    ggml_status write_rotated(uint32_t first,uint32_t count,uint32_t logical,bool cancel=false) {
        graph_owner own(*this);auto ctx=own.result.get_ctx();
        std::vector<uint32_t> physical(count);std::vector<llama_pos> positions(count);std::vector<int32_t> nseq(count,1);
        llama_seq_id seq=0;std::vector<llama_seq_id *> seqs(count,&seq);
        for (uint32_t i=0;i<count;++i) {physical[i]=first+i;positions[i]=logical+i;}
        auto sinfo=slot(physical);llama_ubatch batch{};batch.n_tokens=count;batch.n_pos=1;batch.n_seq_tokens=count;batch.n_seqs=1;
        batch.pos=positions.data();batch.n_seq_id=nseq.data();batch.seq_id=seqs.data();
        auto p=params(own,count);p.ubatch=batch;llm_graph_context graph(p);
        for (auto & part:parts) {
            own.contexts.push_back(std::make_unique<llama_kv_cache_context>(part->cache.get(),llama_kv_cache::slot_info_vec_t{sinfo},std::vector<llama_ubatch>{batch}));
            require(own.contexts.back()->apply(),"Real cache batch context apply failed");
            auto inp=std::make_unique<llm_graph_input_attn_kv>(part->hp,p.cparams,own.contexts.back().get());
            inp->self_k_idxs=part->cache->build_input_k_idxs(ctx,batch);inp->self_v_idxs=part->cache->build_input_v_idxs(ctx,batch);
            inp->self_k_rot=part->cache->build_input_k_rot(ctx);inp->self_v_rot=part->cache->build_input_v_rot(ctx);
            inp->self_kq_mask=ggml_new_tensor_2d(ctx,GGML_TYPE_F16,own.contexts.back()->get_n_kv(),count);ggml_set_input(inp->self_kq_mask);inp->self_kq_mask_cnv=inp->self_kq_mask;
            own.inputs.push_back(std::move(inp));
        }
        auto q=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,r.width,r.heads,count),k=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,r.width,r.kv_heads,count),v=ggml_dup_tensor(ctx,k);
        for (auto t:{q,k,v}) ggml_set_input(t);
        own.host=ggml_backend_alloc_ctx_tensors_from_buft(ctx,ggml_backend_cpu_buffer_type());require(own.host,"Rotation host allocation failed");
        for (size_t i=0;i<parts.size();++i) {
            auto & cache=*parts[i]->cache;auto & inp=*own.inputs[i];cache.set_input_k_idxs(inp.self_k_idxs,&batch,sinfo);cache.set_input_v_idxs(inp.self_v_idxs,&batch,sinfo);
            fill_rotation(cache,inp.self_k_rot,inp.self_v_rot);
            const uint32_t n=inp.self_kq_mask->ne[0];std::vector<ggml_fp16_t> mask(size_t(n)*count);
            for (uint32_t b=0;b<count;++b) for (uint32_t row=0;row<n;++row) mask[b*n+row]=ggml_fp32_to_fp16(row<std::min<uint32_t>(12+b,16)?0:-std::numeric_limits<float>::infinity());
            ggml_backend_tensor_set(inp.self_kq_mask,mask.data(),0,mask.size()*2);
        }
        std::vector<float> input_q(size_t(r.width)*r.heads*count),input_k(size_t(r.width)*r.kv_heads*count),input_v(input_k.size());
        for (uint32_t b=0;b<count;++b) {
            for (uint32_t h=0;h<r.heads;++h) for (uint32_t c=0;c<r.width;++c) input_q[(b*r.heads+h)*r.width+c]=float(int((((h*count+b)*r.width+c)*3)%29)-14)/128;
            for (uint32_t c=0;c<r.width*r.kv_heads;++c) {input_k[b*r.width*r.kv_heads+c]=value(0,logical+b,c);input_v[b*r.width*r.kv_heads+c]=value(1,logical+b,c);}
        }
        for (auto pair:{std::make_pair(q,&input_q),std::make_pair(k,&input_k),std::make_pair(v,&input_v)}) ggml_backend_tensor_set(pair.first,pair.second->data(),0,pair.second->size()*4);
        std::vector<ggml_tensor *> outputs;
        for (size_t i=0;i<parts.size();++i) for (uint32_t il=0;il<parts[i]->layers;++il) {
            auto output=graph.build_attn(own.inputs[i].get(),nullptr,nullptr,nullptr,q,k,v,nullptr,nullptr,nullptr,.125f,il);
            ggml_build_forward_expand(own.result.get_gf(),output);ggml_backend_sched_set_tensor_backend(sched,output,gpu);ggml_set_output(output);outputs.push_back(output);
        }
        std::vector<ggml_tensor *> prequant;
        ggml_tensor * captured_attention=nullptr;
        if (std::getenv("STRATA_ROTATION_ATTN_CAPTURE")) {
            require(std::getenv("STRATA_ROTATION_CAPTURE_DIR"),"Owned attention capture directory required");
            for (int i=0;i<ggml_graph_n_nodes(own.result.get_gf());++i) {
                auto node=ggml_graph_node(own.result.get_gf(),i);
                if (node->op==GGML_OP_FLASH_ATTN_EXT) {captured_attention=node;break;}
            }
            require(captured_attention,"Native flash-attention graph node missing");
            ggml_set_output(captured_attention);ggml_set_output(captured_attention->src[0]);ggml_set_output(captured_attention->src[3]);
        }
        if (std::getenv("STRATA_ROTATION_CAPTURE_DIR")) for (int i=0;i<ggml_graph_n_nodes(own.result.get_gf());++i) {
            auto node=ggml_graph_node(own.result.get_gf(),i);
            if (node->op==GGML_OP_SET_ROWS) {require(node->src[0]->type==GGML_TYPE_F32,"Captured rotation input type differs");ggml_set_output(node->src[0]);prequant.push_back(node->src[0]);}
        }
        require(ggml_backend_sched_alloc_graph(sched,own.result.get_gf()),"Native rotated graph allocation failed");
        std::vector<std::vector<float>> actual(outputs.size());ggml_status status;
        {
            request owner(*this,cancel);++submitted;status=ggml_backend_sched_graph_compute_async(sched,own.result.get_gf());splits+=ggml_backend_sched_get_n_splits(sched);
            ggml_backend_sched_synchronize(sched);if (status==GGML_STATUS_SUCCESS) read_outputs(outputs,actual);
        }
        if (status!=GGML_STATUS_SUCCESS) {for (auto & part:parts) require(part->cache->seq_rm(0,logical,-1),"Native failed-ubatch metadata cleanup failed");return status;}
        if (captured_attention) {
            capture_attention_tensor("attention-query",captured_attention->src[0]);
            capture_attention_tensor("attention-mask",captured_attention->src[3]);
            capture_attention_tensor("attention-output-before-inverse-V",captured_attention);
            if (std::getenv("STRATA_ATTN_MATH_TRACE")) {
                using read_fn=bool (*)(ggml_backend_t,void *,size_t);
                auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(gpu));
                auto read=reinterpret_cast<read_fn>(ggml_backend_reg_get_proc_address(reg,"strata_attention_math_read_v1"));
                std::vector<uint8_t> data(128*1024);require(read && read(gpu,data.data(),data.size()),"Actual attention arithmetic capture unavailable");
                capture("attention-arithmetic",data.data(),data.size());
            }
            if (std::getenv("STRATA_ROTATION_PARTIAL_CAPTURE")) {
                using read_fn=bool (*)(ggml_backend_t,void *,size_t,uint64_t *);
                auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(gpu));
                auto read=reinterpret_cast<read_fn>(ggml_backend_reg_get_proc_address(reg,"strata_attention_partial_read_v1"));
                uint64_t bytes=0;require(read && read(gpu,nullptr,0,&bytes) && bytes<=4*1024*1024,"Existing attention split buffer unavailable");
                std::vector<uint8_t> data(bytes);require(read(gpu,data.data(),data.size(),&bytes),"Synchronized attention split readback failed");
                capture("attention-split-partials",data.data(),data.size());
            }
        }
        for (size_t i=0;i<prequant.size();++i) {
            std::vector<float> data(ggml_nelements(prequant[i]));ggml_backend_tensor_get(prequant[i],data.data(),0,data.size()*4);
            capture("write-"+std::to_string(first)+"-"+std::to_string(count)+"-prequant-"+std::to_string(i),data.data(),data.size()*4);
        }
        if (std::getenv("STRATA_ROTATION_CAPTURE_DIR")) for (size_t p=0;p<parts.size();++p) for (uint32_t il=0;il<parts[p]->layers;++il) for (int which=0;which<2;++which) {
            auto tensor=which?parts[p]->cache->get_v(ctx,il,r.cells,sinfo):parts[p]->cache->get_k_storage(il);
            std::vector<uint8_t> got(count*r.row_bytes()),expected;
            for (uint32_t i=0;i<count;++i) {
                std::vector<uint8_t> row;quantized_row(r,which,logical+i,&row);expected.insert(expected.end(),row.begin(),row.end());
                ggml_backend_tensor_get(tensor,got.data()+i*r.row_bytes(),size_t(first+i)*r.row_bytes(),r.row_bytes());
            }
            const std::string tag="write-"+std::to_string(first)+"-part-"+std::to_string(p)+"-layer-"+std::to_string(il)+"-which-"+std::to_string(which);
            capture(tag+"-GPU-packed",got.data(),got.size());capture(tag+"-CPU-packed",expected.data(),expected.size());
        }
        if (std::getenv("STRATA_Q8_QUANT_TRACE") && first==0 && count==16) {
            using read_fn=bool (*)(ggml_backend_t,uint32_t *,size_t);
            auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(gpu));
            auto read=reinterpret_cast<read_fn>(ggml_backend_reg_get_proc_address(reg,"strata_q8_quant_trace_read_v1"));
            std::vector<uint32_t> words(1024);require(read && read(gpu,words.data(),words.size()),"Actual Q8 shader arithmetic capture unavailable");
            capture("quantizer-intermediates",words.data(),words.size()*4);
        }
        check_outputs(actual,count,"full-builder",own.contexts[0]->get_n_kv());++full_builder_graphs;++rotation_graphs;
        for (uint32_t i=0;i<count;++i) rows.push_back({physical[i],logical+i});return status;
    }
    void verify_rotated() {
        graph_owner own(*this);auto ctx=own.result.get_ctx();auto p=params(own,4);llm_graph_context graph(p);auto sinfo=slot({0});
        const uint32_t n_kv=parts[0]->cache->get_n_kv(sinfo);
        auto q=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,r.width,r.heads,4),mask=ggml_new_tensor_2d(ctx,GGML_TYPE_F16,n_kv,4);
        auto k_rot=parts[0]->cache->build_input_k_rot(ctx),v_rot=parts[0]->cache->build_input_v_rot(ctx);
        ggml_set_input(q);ggml_set_input(mask);own.host=ggml_backend_alloc_ctx_tensors_from_buft(ctx,ggml_backend_cpu_buffer_type());require(own.host,"Read-only rotation input allocation failed");
        fill_rotation(*parts[0]->cache,k_rot,v_rot);
        std::vector<float> query(size_t(r.width)*r.heads*4);std::vector<ggml_fp16_t> mask_data(size_t(n_kv)*4);
        for (uint32_t b=0;b<4;++b) {
            for (uint32_t h=0;h<r.heads;++h) for (uint32_t c=0;c<r.width;++c) query[(b*r.heads+h)*r.width+c]=float(int((((h*4+b)*r.width+c)*3)%29)-14)/128;
            for (uint32_t row=0;row<n_kv;++row) mask_data[b*n_kv+row]=ggml_fp32_to_fp16(row<12+b?0:-std::numeric_limits<float>::infinity());
        }
        ggml_backend_tensor_set(q,query.data(),0,query.size()*4);ggml_backend_tensor_set(mask,mask_data.data(),0,mask_data.size()*2);
        auto rotated_q=llama_mul_mat_hadamard(ctx,q,k_rot);std::vector<ggml_tensor *> outputs;
        for (const auto & part:parts) for (uint32_t il=0;il<part->layers;++il) {
            auto a=part->cache->get_k(ctx,il,n_kv,sinfo),b=part->cache->get_v(ctx,il,n_kv,sinfo);
            auto output=graph.build_attn_mha(rotated_q,a,b,nullptr,mask,nullptr,nullptr,0,.125f,il);output=llama_mul_mat_hadamard(ctx,output,v_rot);
            ggml_build_forward_expand(own.result.get_gf(),output);ggml_backend_sched_set_tensor_backend(sched,output,gpu);ggml_set_output(output);outputs.push_back(output);
        }
        require(ggml_backend_sched_alloc_graph(sched,own.result.get_gf()),"Read-only native rotated graph allocation failed");std::vector<std::vector<float>> actual(outputs.size());
        {
            request owner(*this,false);++submitted;require(ggml_backend_sched_graph_compute_async(sched,own.result.get_gf())==GGML_STATUS_SUCCESS,"Read-only native rotation failed");
            splits+=ggml_backend_sched_get_n_splits(sched);read_outputs(outputs,actual);
        }
        check_outputs(actual,4,"read-only",n_kv);++rotation_graphs;
        for (const auto & part:parts) for (uint32_t il=0;il<part->layers;++il) for (int which=0;which<2;++which) {
            auto tensor=which?part->cache->get_v(ctx,il,r.cells,sinfo):part->cache->get_k_storage(il);
            for (const auto & row:rows) {
                std::vector<uint8_t> expected,got(r.row_bytes());quantized_row(r,which,row.second,&expected);
                ggml_backend_tensor_get(tensor,got.data(),size_t(row.first)*r.row_bytes(),got.size());
                if (got!=expected) {
                    std::string tag="failed-layer-"+std::to_string(il)+"-which-"+std::to_string(which)+"-cell-"+std::to_string(row.first);
                    capture(tag+"-actual",got.data(),got.size());capture(tag+"-CPU-reference",expected.data(),expected.size());
                    std::fprintf(stderr,"ROTATION_PACKED_FAILED layer=%u which=%d cell=%u\n",il,which,row.first);throw std::runtime_error("Rotated Q8 packed bytes differ from independent transform/CPU quantizer");
                }
                packed+=got.size();
            }
        }
    }
    void operation(const std::string & command) {
        if (command=="write") {require(rows.empty(),"Duplicate rotated write");require(write_rotated(0,16,0)==GGML_STATUS_SUCCESS,"Initial native rotated graph failed");}
        else if (command=="verify") verify_rotated();
        else if (command=="grow") require(write_rotated(65000,1,16)==GGML_STATUS_SUCCESS,"Native rotated distant write failed");
        else if (command=="refuse" && sparse) {
            const auto before=state();const auto backing=total(true),address=addresses();
            for (bool cancel:{true,false}) {
                for (auto b:buffers) require(policy(b,nullptr,nullptr,cancel?0:128ULL*1024*1024*1024),"Rotated policy installation failed");
                const auto status=write_rotated(65000,1,16,cancel);
                for (auto b:buffers) require(policy(b,nullptr,nullptr,0),"Rotated policy retirement failed");
                require(status==(cancel?GGML_STATUS_ABORTED:GGML_STATUS_ALLOC_FAILED),"Native rotated refusal status differs");
                require(state()==before && total(true)==backing && addresses()==address,"Native rotated refusal/cleanup changed canonical state or backing");++refusals;
            }
        } else base_fixture::operation(command);
    }
};
}
extern "C" LLAMA_API bool strata_rotation_cache_fixture_v1(ggml_backend_t backend,const char * command,bool sparse,const char * recipe,uint64_t * out,size_t count) {
    static std::unique_ptr<strata_rotation_cache_test::fixture> owner;
    const char * flag=std::getenv("STRATA_LLAMA_ROTATION_CACHE_FIXTURE");
    if (!flag || std::strcmp(flag,"1")!=0 || !command || !out || count<25) return false;
    try {
        std::fill(out,out+count,0);
        if (std::strcmp(command,"create")==0) {strata_rotation_cache_test::require(!owner,"Duplicate native rotation owner");owner=std::make_unique<strata_rotation_cache_test::fixture>(backend,sparse,recipe);}
        else if (std::strcmp(command,"release")==0) {owner.reset();return true;}
        else if (owner) owner->operation(command);
        else strata_rotation_cache_test::require(std::strcmp(command,"idle")==0,"Create rotated cache first");
        if (owner) owner->snapshot(out);return true;
    } catch (const std::exception & error) {std::fprintf(stderr,"ROTATION_CACHE_FIXTURE_FAILED %s\n",error.what());return false;}
}
