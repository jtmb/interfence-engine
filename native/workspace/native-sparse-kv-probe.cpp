// Native GGML indexed cache writes, gather and matmul on sparse persistent backing.
#include "ggml.h"
#include "ggml-backend.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

using create_fn=ggml_backend_buffer_t (*)(ggml_backend_t,uint64_t);
using cover_fn=bool (*)(ggml_backend_t,ggml_backend_buffer_t,uint64_t,uint64_t);
using stats_fn=bool (*)(ggml_backend_buffer_t,uint64_t *,size_t);
using graph_fn=bool (*)(ggml_backend_t,ggml_cgraph *);
static void require(bool v,const char * s) {if (!v) throw std::runtime_error(s);}
#include "sparse_backing_fixture.hpp"
int main(int argc,char ** argv) {
    if (argc!=4) return 2;
    ggml_backend_t backend=nullptr;ggml_backend_buffer_t cache_buffer=nullptr,work=nullptr;
    ggml_context * metadata=nullptr;int exit=1;
    try {
        const std::string mode=argv[3];require(mode=="dense" || mode=="sparse","Explicit adapter required");
        ggml_backend_load_all_from_path(argv[1]);auto device=ggml_backend_dev_by_name("Vulkan0");
        require(device && std::strcmp(ggml_backend_dev_description(device),argv[2])==0,"Physical device identity changed");
        backend=ggml_backend_dev_init(device,nullptr);require(backend,"Native backend unavailable");
        auto registry=ggml_backend_dev_backend_reg(device);
        auto create=reinterpret_cast<create_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_create_v1"));
        auto cover=reinterpret_cast<cover_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_cover_v1"));
        auto stats=reinterpret_cast<stats_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_stats_v1"));
        auto compute=reinterpret_cast<graph_fn>(ggml_backend_reg_get_proc_address(registry,"strata_sparse_kv_graph_v1"));
        require(create && cover && stats && compute,"Native sparse cache API unavailable");
        const char * batch=std::getenv("STRATA_VK_SPARSE_BATCH_TEST");
        if (batch && !std::strcmp(batch,"1")) {require(mode=="sparse","Sparse batch test requires sparse adapter");strata_sparse_batch_checks(backend,registry,create,cover,stats);}
        constexpr uint64_t capacity=256ULL*1024*1024,width=64,row_bytes=width*sizeof(float),rows=capacity/row_bytes;
        uint64_t values[6]{},verified=0,full_hash=0,compute_checks=0,zero_checks=0,preserve_checks=0,negative_checks=0;
        std::vector<int64_t> selected{0,9,400000,int64_t(rows-1)};bool expanded=false,written=false;
        auto refresh=[&]() {if (cache_buffer) require(stats(cache_buffer,values,6),"Native cache metadata unavailable");};
        auto frame=[&](const std::string & phase) {refresh();std::printf("{\"phase\":\"%s\",\"mode\":\"%s\",\"capacity_bytes\":%llu,\"backed_bytes\":%llu,\"initialized_bytes\":%llu,\"verified_bytes\":%llu,\"full_data_hash\":%llu,\"memory_flags\":%llu,\"device_address\":%llu,\"GGML_compute_checks\":%llu,\"zero_checks\":%llu,\"preserve_checks\":%llu,\"negative_checks\":%llu,\"model_loaded\":false}\n",phase.c_str(),mode.c_str(),(unsigned long long)capacity,(unsigned long long)values[1],(unsigned long long)values[1],(unsigned long long)verified,(unsigned long long)full_hash,(unsigned long long)values[4],(unsigned long long)values[3],(unsigned long long)compute_checks,(unsigned long long)zero_checks,(unsigned long long)preserve_checks,(unsigned long long)negative_checks);std::fflush(stdout);};
        auto expected_value=[](size_t index,size_t column) {return float(int((index*7+column)%17)-8)/32.0f;};
        frame("baseline");std::string operation;
        while (std::getline(std::cin,operation)) {
            if (operation=="quit") break;
            if (operation=="create") {
                cache_buffer=mode=="sparse"?create(backend,capacity):ggml_backend_alloc_buffer(backend,capacity);
                require(cache_buffer,"Native cache allocation refused");ggml_backend_buffer_clear(cache_buffer,0);refresh();
                require(mode!="sparse" || values[1]==0,"Lazy full clear allocated unused capacity");
            } else if (operation=="allocate" || operation=="grow") {
                require(cache_buffer,"Cache not created");
                if (operation=="grow") {require(written && !expanded,"Growth requires prior verified state");selected.push_back(650000);expanded=true;}
                for (auto row:selected) require(cover(backend,cache_buffer,row*row_bytes,row_bytes),"Guarded range preparation failed");
                refresh();const auto before=values[1];require(!cover(backend,cache_buffer,capacity,1),"Out-of-capacity range accepted");refresh();require(values[1]==before,"Rejected range mutated backing");++negative_checks;
            } else if (operation=="verify") {
                refresh();require(values[2]==65536,"Fixture page interpretation requires explicit64KiB native page");
                std::set<uint64_t> pages;for (auto row:selected) pages.insert(uint64_t(row)*row_bytes/values[2]);
                std::vector<float> page(values[2]/4);verified=0;
                // Before rewriting old rows, prove expansion preserved them and
                // all other bytes in these newly backed pages remain zero.
                for (auto p:pages) {
                    auto * ctx=ggml_init({1024*1024,nullptr,true});require(ctx,"Read metadata failed");
                    auto tensor=ggml_new_tensor_1d(ctx,GGML_TYPE_F32,capacity/4);
                    require(ggml_backend_tensor_alloc(cache_buffer,tensor,ggml_backend_buffer_get_base(cache_buffer))==GGML_STATUS_SUCCESS,"Bind cache read view");
                    ggml_backend_tensor_get(tensor,page.data(),p*values[2],values[2]);ggml_free(ctx);
                    for (size_t i=0;i<page.size();++i) {
                        const uint64_t word=p*values[2]/4+i;float expected=0;
                        for (size_t r=0;r<selected.size();++r) if (uint64_t(selected[r])==word/width && written && (!expanded || r+1<selected.size())) expected=expected_value(r,word%width);
                        require(page[i]==expected,"Zero initialization or persistent cache prefix changed");
                        if (expected==0) ++zero_checks;else ++preserve_checks;
                    }
                    verified+=values[2];
                }
                metadata=ggml_init({8*1024*1024,nullptr,true});require(metadata,"Graph metadata failed");
                auto cache=ggml_new_tensor_2d(metadata,GGML_TYPE_F32,width,rows);
                require(ggml_backend_tensor_alloc(cache_buffer,cache,ggml_backend_buffer_get_base(cache_buffer))==GGML_STATUS_SUCCESS,"Bind persistent cache tensor");
                auto input=ggml_new_tensor_2d(metadata,GGML_TYPE_F32,width,selected.size());
                auto ids=ggml_new_tensor_1d(metadata,GGML_TYPE_I64,selected.size());
                auto gather_ids=ggml_new_tensor_1d(metadata,GGML_TYPE_I32,selected.size());
                auto query=ggml_new_tensor_2d(metadata,GGML_TYPE_F32,width,3);
                auto updated=ggml_set_rows(metadata,cache,input,ids);
                auto gathered=ggml_get_rows(metadata,updated,gather_ids);
                auto prefix=ggml_view_2d(metadata,updated,width,16,row_bytes,0);
                auto output=ggml_mul_mat(metadata,prefix,query);
                auto graph=ggml_new_graph_custom(metadata,32,false);ggml_build_forward_expand(graph,gathered);ggml_build_forward_expand(graph,output);
                work=ggml_backend_alloc_ctx_tensors(metadata,backend);require(work,"Dense fixture graph buffers unavailable");
                std::vector<float> inputs(width*selected.size()),q(width*3),g(inputs.size()),out(16*3);
                for (size_t r=0;r<selected.size();++r) for (size_t c=0;c<width;++c) inputs[r*width+c]=expected_value(r,c);
                for (size_t i=0;i<q.size();++i) q[i]=float(int(i%11)-5)/16.0f;
                ggml_backend_tensor_set(input,inputs.data(),0,inputs.size()*4);ggml_backend_tensor_set(query,q.data(),0,q.size()*4);
                std::vector<int32_t> narrow(selected.begin(),selected.end());ggml_backend_tensor_set(gather_ids,narrow.data(),0,narrow.size()*4);
                auto invalid=selected;invalid.back()=-1;ggml_backend_tensor_set(ids,invalid.data(),0,invalid.size()*8);
                require(!compute(backend,graph),"Invalid indexed write was not refused before compute");++negative_checks;
                ggml_backend_tensor_set(ids,selected.data(),0,selected.size()*8);require(compute(backend,graph),"Guarded native GGML computation failed");
                ggml_backend_synchronize(backend);ggml_backend_tensor_get(gathered,g.data(),0,g.size()*4);ggml_backend_tensor_get(output,out.data(),0,out.size()*4);
                require(std::memcmp(inputs.data(),g.data(),inputs.size()*4)==0,"Indexed cache write/gather mismatch");
                for (size_t col=0;col<3;++col) for (size_t row=0;row<16;++row) {
                    double expected=0;for (size_t r=0;r<selected.size();++r) if (uint64_t(selected[r])==row)
                        for (size_t c=0;c<width;++c) expected+=double(expected_value(r,c))*q[col*width+c];
                    require(std::fabs(out[col*16+row]-expected)<0.0001,"Independent sparse cache matmul reference failed");++compute_checks;
                }
                full_hash=1469598103934665603ULL;for (const auto * v:{&g,&out}) for (size_t i=0;i<v->size()*4;++i) full_hash=(full_hash^reinterpret_cast<const unsigned char *>(v->data())[i])*1099511628211ULL;
                written=true;ggml_backend_buffer_free(work);work=nullptr;ggml_free(metadata);metadata=nullptr;
            } else if (operation=="release") {ggml_backend_synchronize(backend);ggml_backend_buffer_free(cache_buffer);cache_buffer=nullptr;values[1]=0;}
            else require(operation=="idle","Unsupported native fixture command");
            frame(operation);
        }
        exit=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"Native sparse KV fixture failed: %s\n",error.what());}
    if (backend) ggml_backend_synchronize(backend);if (work) ggml_backend_buffer_free(work);if (metadata) ggml_free(metadata);
    if (cache_buffer) ggml_backend_buffer_free(cache_buffer);if (backend) ggml_backend_free(backend);return exit;
}
