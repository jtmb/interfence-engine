// Bounded Q8 cache semantics, not a model, server or llama state-file test.
#include "ggml.h"
#include "ggml-backend.h"
#include "native_attention_capture.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

using create_fn=ggml_backend_buffer_t (*)(ggml_backend_t,uint64_t);
using cover_fn=bool (*)(ggml_backend_t,ggml_backend_buffer_t,uint64_t,uint64_t);
using stats_fn=bool (*)(ggml_backend_buffer_t,uint64_t *,size_t);
using graph_fn=bool (*)(ggml_backend_t,ggml_cgraph *);
static void require(bool value,const char * message) {if (!value) throw std::runtime_error(message);}
static uint64_t hash_bytes(uint64_t h,const void * data,size_t bytes) {
    for (size_t i=0;i<bytes;++i) h=(h^static_cast<const uint8_t *>(data)[i])*1099511628211ULL;
    return h;
}
static constexpr uint64_t capacity=256ULL*1024*1024,half=capacity/2,width=64;
static constexpr int tokens=32,batch=4,heads=2,populated=16;
static constexpr double attention_tolerance=0.002;
struct counters {
    uint64_t zeros=0,preserved=0,refs=0,quantized=0,negative=0,clears=0,restores=0,saved=0;
};
struct graph_owner {
    ggml_context * ctx=ggml_init({8*1024*1024,nullptr,true});
    ggml_backend_buffer_t work=nullptr;
    graph_owner() {require(ctx,"Graph metadata unavailable");}
    ~graph_owner() {if (work) ggml_backend_buffer_free(work);ggml_free(ctx);}
};

int main(int argc,char ** argv) {
    if (argc!=4) return 2;
    ggml_backend_t backend=nullptr;ggml_backend_buffer_t buffer=nullptr;ggml_context * metadata=nullptr;
    int result=1;
    try {
        const std::string mode=argv[3];require(mode=="dense" || mode=="sparse","Explicit backing adapter required");
        ggml_backend_load_all_from_path(argv[1]);auto device=ggml_backend_dev_by_name("Vulkan0");
        require(device && std::strcmp(ggml_backend_dev_description(device),argv[2])==0,"Physical device identity differs");
        backend=ggml_backend_dev_init(device,nullptr);require(backend,"Native backend unavailable");
        const auto registry=ggml_backend_dev_backend_reg(device);
        auto create=reinterpret_cast<create_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_create_v1"));
        auto cover=reinterpret_cast<cover_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_cover_v1"));
        auto stats=reinterpret_cast<stats_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_stats_v1"));
        auto compute=reinterpret_cast<graph_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_graph_v1"));
        require(create && cover && stats && compute,"Native sparse API unavailable");
        const uint64_t row_bytes=ggml_row_size(GGML_TYPE_Q8_0,width),rows=half/row_bytes;
        require(row_bytes==68 && rows>650000,"Pinned Q8 block layout differs");
        uint64_t values[6]{},verified=0,output_hash=0,packed_hash=0;
        counters checks;double maximum_error=0;
        ggml_tensor * raw=nullptr;
        std::vector<int64_t> selected;
        for (int i=0;i<populated;++i) selected.push_back(i*2);
        selected.push_back(400000);selected.push_back(int64_t(rows-1));
        std::set<uint64_t> pages;
        std::map<uint64_t,std::vector<uint8_t>> expected,saved;
        bool expanded=false,has_saved=false;
        uint64_t saved_output_hash=0;
        auto refresh=[&]() {if (buffer) require(stats(buffer,values,6),"Native cache stats unavailable");};
        auto frame=[&](const std::string & phase) {
            refresh();
            std::printf("{\"phase\":\"%s\",\"mode\":\"%s\",\"fixture\":\"q8-lifecycle-v1\",\"cache_type\":\"Q8_0\",\"capacity_bytes\":%llu,\"backed_bytes\":%llu,\"device_address\":%llu,\"memory_flags\":%llu,\"page_alignment_bytes\":%llu,\"initialized_bytes\":%llu,\"verified_bytes\":%llu,\"full_data_hash\":%llu,\"packed_state_hash\":%llu,\"GGML_compute_checks\":%llu,\"Q8_reference_checks\":%llu,\"zero_checks\":%llu,\"preserve_checks\":%llu,\"negative_checks\":%llu,\"clear_checks\":%llu,\"restore_checks\":%llu,\"saved_state_bytes\":%llu,\"attention_max_abs_error\":%.9g,\"attention_tolerance\":%.9g,\"padded_attention_stride_rows\":2,\"model_loaded\":false}\n",
                phase.c_str(),mode.c_str(),(unsigned long long)capacity,(unsigned long long)values[1],(unsigned long long)values[3],
                (unsigned long long)values[4],(unsigned long long)values[2],(unsigned long long)values[1],(unsigned long long)verified,
                (unsigned long long)output_hash,(unsigned long long)packed_hash,(unsigned long long)checks.refs,
                (unsigned long long)checks.quantized,(unsigned long long)checks.zeros,(unsigned long long)checks.preserved,
                (unsigned long long)checks.negative,(unsigned long long)checks.clears,(unsigned long long)checks.restores,
                (unsigned long long)checks.saved,maximum_error,attention_tolerance);
            std::fflush(stdout);
        };
        auto remember_range=[&](uint64_t offset,uint64_t bytes) {
            require(cover(backend,buffer,offset,bytes),"Guarded Q8 coverage refused");
            for (auto p=offset/values[2];p<=(offset+bytes-1)/values[2];++p) pages.insert(p);
        };
        auto page_check=[&](bool cleared) {
            refresh();const auto before=values[1];verified=0;
            std::vector<uint8_t> actual(values[2]),reference(values[2]);
            for (auto p:pages) {
                std::fill(reference.begin(),reference.end(),0);
                const auto start=p*values[2],end=start+values[2];
                for (const auto & item:expected) {
                    const auto lo=std::max(start,item.first),hi=std::min(end,item.first+item.second.size());
                    if (lo<hi) std::copy(item.second.begin()+(lo-item.first),item.second.begin()+(hi-item.first),reference.begin()+(lo-start));
                }
                ggml_backend_tensor_get(raw,actual.data(),start,actual.size());
                require(actual==reference,"Q8 page zeroing/preservation/clear mismatch");
                for (auto b:reference) {if (b) ++checks.preserved;else ++checks.zeros;}
                if (cleared) checks.clears+=actual.size();verified+=actual.size();
            }
            refresh();require(values[1]==before,"Reading verified pages unexpectedly grew backing");
            if (mode=="sparse") require(values[1]==pages.size()*values[2],"Sparse graph bound undeclared pages");
        };
        // Exact representable Q8 blocks: every block has max127/64, so scale1/64.
        // This tests GPU quantization byte-for-byte, not an adjustable error allowance.
        auto value=[](int which,size_t row,size_t col) {
            if (col%32==0) return 127.0f/64;
            return float(int((row*31+col*7+which*19)%253)-126)/64;
        };
        auto execute=[&](bool write) {
            const auto capture_step=checks.refs;
            graph_owner own;auto * ctx=own.ctx;
            auto k=ggml_new_tensor_2d(ctx,GGML_TYPE_Q8_0,width,rows);
            auto v=ggml_new_tensor_2d(ctx,GGML_TYPE_Q8_0,width,rows);
            auto * base=static_cast<uint8_t *>(ggml_backend_buffer_get_base(buffer));
            require(ggml_backend_tensor_alloc(buffer,k,base)==GGML_STATUS_SUCCESS,"Bind K cache");
            require(ggml_backend_tensor_alloc(buffer,v,base+half)==GGML_STATUS_SUCCESS,"Bind V cache");
            auto ids=ggml_new_tensor_1d(ctx,GGML_TYPE_I64,selected.size());
            auto gathers=ggml_new_tensor_1d(ctx,GGML_TYPE_I32,selected.size());
            auto ki=ggml_new_tensor_2d(ctx,GGML_TYPE_F32,width,selected.size());
            auto vi=ggml_new_tensor_2d(ctx,GGML_TYPE_F32,width,selected.size());
            auto ku=write?ggml_set_rows(ctx,k,ki,ids):k;
            auto vu=write?ggml_set_rows(ctx,v,vi,ids):v;
            auto kg=ggml_get_rows(ctx,ku,gathers),vg=ggml_get_rows(ctx,vu,gathers);
            // Padded rows: attention reads every other stored cache row.
            auto kv=ggml_view_3d(ctx,ku,width,tokens,1,row_bytes*2,row_bytes*2*tokens,0);
            auto vv=ggml_view_3d(ctx,vu,width,tokens,1,row_bytes*2,row_bytes*2*tokens,0);
            auto q=ggml_new_tensor_4d(ctx,GGML_TYPE_F32,width,batch,heads,1);
            auto mask=ggml_new_tensor_2d(ctx,GGML_TYPE_F16,tokens,batch);
            auto attention=ggml_flash_attn_ext(ctx,q,kv,vv,mask,0.125f,0,0);
            // Separate materialized controls retain the failing padded Q8 path.
            // They diagnose type/stride/dependency errors; neither can substitute
            // for that path's acceptance or weaken its independent oracle.
            auto ck=ggml_new_tensor_3d(ctx,GGML_TYPE_Q8_0,width,tokens,1);
            auto cv=ggml_new_tensor_3d(ctx,GGML_TYPE_Q8_0,width,tokens,1);
            auto fk=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,width,tokens,1);
            auto fv=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,width,tokens,1);
            auto control_q8=ggml_flash_attn_ext(ctx,q,ck,cv,mask,0.125f,0,0);
            auto control_f32=ggml_flash_attn_ext(ctx,q,fk,fv,mask,0.125f,0,0);
            auto graph=ggml_new_graph_custom(ctx,64,false);
            ggml_build_forward_expand(graph,kg);ggml_build_forward_expand(graph,vg);ggml_build_forward_expand(graph,attention);
            ggml_build_forward_expand(graph,control_q8);ggml_build_forward_expand(graph,control_f32);
            for (int i=0;i<ggml_graph_n_nodes(graph);++i) require(ggml_backend_supports_op(backend,ggml_graph_node(graph,i)),"Native Q8 graph operation unsupported");
            own.work=ggml_backend_alloc_ctx_tensors(ctx,backend);require(own.work,"Q8 work buffers unavailable");
            std::vector<float> kval(width*selected.size()),vval(kval.size()),query(width*batch*heads),gotk(kval.size()),gotv(kval.size()),out(width*batch*heads);
            std::vector<ggml_fp16_t> masks(tokens*batch);
            for (size_t r=0;r<selected.size();++r) for (size_t c=0;c<width;++c) {kval[r*width+c]=value(0,r,c);vval[r*width+c]=value(1,r,c);}
            std::vector<float> dense_k(width*tokens,0),dense_v(width*tokens,0),out_q8(out.size()),out_f32(out.size());
            std::copy(kval.begin(),kval.begin()+populated*width,dense_k.begin());
            std::copy(vval.begin(),vval.begin()+populated*width,dense_v.begin());
            std::vector<uint8_t> packed_k(tokens*row_bytes),packed_v(packed_k.size());
            require(ggml_quantize_chunk(GGML_TYPE_Q8_0,dense_k.data(),packed_k.data(),0,tokens,width,nullptr)==packed_k.size(),"Control K packing");
            require(ggml_quantize_chunk(GGML_TYPE_Q8_0,dense_v.data(),packed_v.data(),0,tokens,width,nullptr)==packed_v.size(),"Control V packing");
            ggml_backend_tensor_set(ck,packed_k.data(),0,packed_k.size());ggml_backend_tensor_set(cv,packed_v.data(),0,packed_v.size());
            ggml_backend_tensor_set(fk,dense_k.data(),0,dense_k.size()*4);ggml_backend_tensor_set(fv,dense_v.data(),0,dense_v.size()*4);
            for (size_t i=0;i<query.size();++i) query[i]=float(int((i*3)%29)-14)/128;
            for (int b=0;b<batch;++b) for (int r=0;r<tokens;++r) masks[b*tokens+r]=ggml_fp32_to_fp16(r<12+b?0:-std::numeric_limits<float>::infinity());
            ggml_backend_tensor_set(ki,kval.data(),0,kval.size()*4);ggml_backend_tensor_set(vi,vval.data(),0,vval.size()*4);
            ggml_backend_tensor_set(q,query.data(),0,query.size()*4);ggml_backend_tensor_set(mask,masks.data(),0,masks.size()*2);
            std::vector<int32_t> narrow(selected.begin(),selected.end());
            ggml_backend_tensor_set(gathers,narrow.data(),0,narrow.size()*4);
            ggml_backend_tensor_set(ids,selected.data(),0,selected.size()*8);
            if (write) {
                refresh();const auto before=values[1];
                for (auto invalid_value:{int64_t(-1),int64_t(rows)}) {
                    auto invalid=selected;invalid.back()=invalid_value;ggml_backend_tensor_set(ids,invalid.data(),0,invalid.size()*8);
                    require(!compute(backend,graph),"Invalid Q8 row write accepted");++checks.negative;
                }
                ggml_backend_tensor_set(ids,selected.data(),0,selected.size()*8);
                auto invalid=narrow;invalid.back()=int32_t(rows);ggml_backend_tensor_set(gathers,invalid.data(),0,invalid.size()*4);
                require(!compute(backend,graph),"Invalid Q8 gather accepted");++checks.negative;
                ggml_backend_tensor_set(gathers,narrow.data(),0,narrow.size()*4);
                refresh();require(values[1]==before,"Rejected graph grew backing");
            }
            auto capture_inputs=[&](const char * phase) {
                attention_capture::tensor(capture_step,phase,"query",q,query.data());
                attention_capture::tensor(capture_step,phase,"mask",mask,masks.data());
                attention_capture::tensor(capture_step,phase,"write-k",ki,kval.data());
                attention_capture::tensor(capture_step,phase,"write-v",vi,vval.data());
                attention_capture::tensor(capture_step,phase,"write-ids",ids,selected.data());
                attention_capture::tensor(capture_step,phase,"gather-ids",gathers,narrow.data());
                attention_capture::tensor(capture_step,phase,"materialized-k-q8",ck,packed_k.data());
                attention_capture::tensor(capture_step,phase,"materialized-v-q8",cv,packed_v.data());
                attention_capture::tensor(capture_step,phase,"materialized-k-f32",fk,dense_k.data());
                attention_capture::tensor(capture_step,phase,"materialized-v-f32",fv,dense_v.data());
            };
            ggml_backend_synchronize(backend);capture_inputs("before");
            require(compute(backend,graph),"Guarded Q8 graph failed");ggml_backend_synchronize(backend);
            capture_inputs("after");
            std::vector<uint8_t> strided_k(ggml_nbytes(kv),0),strided_v(strided_k.size(),0);
            for (size_t r=0;r<populated;++r) {
                std::copy(packed_k.begin()+r*row_bytes,packed_k.begin()+(r+1)*row_bytes,strided_k.begin()+r*2*row_bytes);
                std::copy(packed_v.begin()+r*row_bytes,packed_v.begin()+(r+1)*row_bytes,strided_v.begin()+r*2*row_bytes);
            }
            attention_capture::tensor(capture_step,"after","padded-k-q8",kv,strided_k.data());
            attention_capture::tensor(capture_step,"after","padded-v-q8",vv,strided_v.data());
            attention_capture::tensor(capture_step,"after","output-padded-q8",attention);
            attention_capture::tensor(capture_step,"after","output-materialized-q8",control_q8);
            attention_capture::tensor(capture_step,"after","output-materialized-f32",control_f32);
            ggml_backend_tensor_get(kg,gotk.data(),0,gotk.size()*4);ggml_backend_tensor_get(vg,gotv.data(),0,gotv.size()*4);
            ggml_backend_tensor_get(attention,out.data(),0,out.size()*4);
            ggml_backend_tensor_get(control_q8,out_q8.data(),0,out_q8.size()*4);
            ggml_backend_tensor_get(control_f32,out_f32.data(),0,out_f32.size()*4);
            require(gotk==kval && gotv==vval,"Q8 gathered values differ from independent exactly representable inputs");
            checks.quantized+=gotk.size()+gotv.size();packed_hash=1469598103934665603ULL;
            for (int which=0;which<2;++which) for (size_t r=0;r<selected.size();++r) {
                std::vector<uint8_t> packed(row_bytes),actual(row_bytes);
                const auto & input=which?vval:kval;
                require(ggml_quantize_chunk(GGML_TYPE_Q8_0,input.data()+r*width,packed.data(),0,1,width,nullptr)==row_bytes,"CPU Q8 reference layout");
                const uint64_t offset=uint64_t(which)*half+uint64_t(selected[r])*row_bytes;
                ggml_backend_tensor_get(raw,actual.data(),offset,actual.size());
                require(actual==packed,"Native GPU Q8 packed bytes differ from CPU reference");
                expected[offset]=packed;packed_hash=hash_bytes(packed_hash,actual.data(),actual.size());
            }
            bool attention_passed=true;
            for (int b=0;b<batch;++b) for (int h=0;h<heads;++h) {
                std::vector<double> weights(12+b);double max_score=-std::numeric_limits<double>::infinity(),sum=0;
                for (size_t r=0;r<weights.size();++r) {
                    double score=0;for (size_t c=0;c<width;++c) score+=double(kval[r*width+c])*query[(h*batch+b)*width+c];
                    weights[r]=score*0.125;max_score=std::max(max_score,weights[r]);
                }
                for (auto & w:weights) {w=std::exp(w-max_score);sum+=w;}
                for (size_t c=0;c<width;++c) {
                    double reference=0;for (size_t r=0;r<weights.size();++r) reference+=weights[r]*vval[r*width+c]/sum;
                    const auto actual=out[(b*heads+h)*width+c];const double error=std::fabs(actual-reference);
                    if (!std::isfinite(actual) || error>attention_tolerance) attention_passed=false;
                    const auto index=(b*heads+h)*width+c;
                    std::fprintf(stderr,"Q8_ATTN_REFERENCE b=%d h=%d c=%zu actual=%.9g expected=%.12g abs_error=%.9g materialized_q8=%.9g materialized_f32=%.9g\n",b,h,c,actual,reference,error,out_q8[index],out_f32[index]);
                    maximum_error=std::max(maximum_error,error);++checks.refs;
                }
            }
            require(attention_passed,"Independent quantized-attention reference failed");
            output_hash=1469598103934665603ULL;
            for (const auto * data:{&gotk,&gotv,&out}) output_hash=hash_bytes(output_hash,data->data(),data->size()*4);
        };
        frame("baseline");std::string operation;
        while (std::getline(std::cin,operation)) {
            if (operation=="quit") break;
            if (operation=="create") {
                require(!buffer,"Duplicate cache create");buffer=mode=="sparse"?create(backend,capacity):ggml_backend_alloc_buffer(backend,capacity);
                require(buffer,"Q8 cache allocation refused");ggml_backend_buffer_clear(buffer,0);refresh();
                require(mode!="sparse" || values[1]==0,"Empty clear allocated unused Q8 backing");
                metadata=ggml_init({1024*1024,nullptr,true});require(metadata,"Q8 metadata unavailable");raw=ggml_new_tensor_1d(metadata,GGML_TYPE_I8,capacity);
                require(ggml_backend_tensor_alloc(buffer,raw,ggml_backend_buffer_get_base(buffer))==GGML_STATUS_SUCCESS,"Bind raw cache I/O tensor");
                require(values[2]==65536,"Explicit64KiB page fixture contract differs");
            } else if (operation=="allocate" || operation=="grow") {
                if (operation=="grow") {require(!expanded && !expected.empty(),"Growth requires prior state");selected.push_back(650000);expanded=true;}
                for (int which=0;which<2;++which) {
                    for (auto r:selected) remember_range(uint64_t(which)*half+uint64_t(r)*row_bytes,row_bytes);
                    remember_range(uint64_t(which)*half,(tokens-1)*row_bytes*2+row_bytes);
                }
                refresh();const auto before=values[1];
                for (const auto offset:{capacity,UINT64_MAX}) {require(!cover(backend,buffer,offset,1),"Invalid byte range accepted");++checks.negative;}
                refresh();require(values[1]==before,"Invalid Q8 cover mutated backing");page_check(false);
            } else if (operation=="verify") {execute(true);page_check(false);}
            else if (operation=="save") {
                saved.clear();checks.saved=0;
                for (const auto & item:expected) {auto & bytes=saved[item.first];bytes.resize(item.second.size());ggml_backend_tensor_get(raw,bytes.data(),item.first,bytes.size());require(bytes==item.second,"Packed state save differs");checks.saved+=bytes.size();}
                has_saved=true;saved_output_hash=output_hash;
            } else if (operation=="clear") {
                require(has_saved,"Save before clearing");refresh();const auto before=values[1];ggml_backend_synchronize(backend);
                ggml_backend_buffer_clear(buffer,0);expected.clear();page_check(true);refresh();require(values[1]==before,"Lazy clear changed backing extent");
            } else if (operation=="restore") {
                require(has_saved && expected.empty(),"Restore requires cleared saved state");refresh();const auto before=values[1];
                for (const auto & item:saved) {ggml_backend_tensor_set(raw,item.second.data(),item.first,item.second.size());checks.restores+=item.second.size();}
                expected=saved;page_check(false);refresh();require(values[1]==before,"Restore of live pages grew cache");
            } else if (operation=="recheck") {
                require(has_saved && checks.restores>0,"Restore before read-only check");execute(false);
                require(output_hash==saved_output_hash,"Read-only restored Q8 outputs changed");page_check(false);
            } else if (operation=="release") {
                ggml_backend_synchronize(backend);ggml_free(metadata);metadata=nullptr;raw=nullptr;
                ggml_backend_buffer_free(buffer);buffer=nullptr;values[1]=0;
            } else require(operation=="idle","Unknown Q8 fixture operation");
            frame(operation);
        }
        result=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"Q8 sparse cache fixture failed: %s\n",error.what());}
    if (backend) ggml_backend_synchronize(backend);if (metadata) ggml_free(metadata);
    if (buffer) ggml_backend_buffer_free(buffer);if (backend) ggml_backend_free(backend);ggml_quantize_free();return result;
}
