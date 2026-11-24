#include "ggml.h"
#include "ggml-backend.h"
#include "llama.h"
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>

extern "C" bool strata_rotation_cache_fixture_v1(ggml_backend_t,const char *,bool,const char *,uint64_t *,size_t);
static void require(bool ok,const char * message) {if (!ok) throw std::runtime_error(message);}
int main(int argc,char ** argv) {
    if (argc!=5) return 2;ggml_backend_t backend=nullptr;uint64_t v[25]{};int result=1;bool sparse=std::strcmp(argv[3],"sparse")==0;
    try {
        require(sparse || std::strcmp(argv[3],"dense")==0,"Explicit cache adapter required");ggml_backend_load_all_from_path(argv[1]);
        auto dev=ggml_backend_dev_by_name("Vulkan0");require(dev && std::strcmp(ggml_backend_dev_description(dev),argv[2])==0,"Exact physical GPU differs");
        backend=ggml_backend_dev_init(dev,nullptr);require(backend,"Owned backend unavailable");
        const char * names[]={"capacity_bytes","backed_bytes","device_address","reference_checks","verified_bytes","refusal_checks","state_bytes","full_data_hash","state_hash","used_cells","requests_submitted","requests_synchronized","requests_retired","abort_callback_checks","host_input_checks","scheduler_splits","cache_buffers","cache_layers","head_width","query_heads","kv_heads","cells","rotation_k","rotation_v","restored"};
        auto frame=[&](const char * phase) {
            std::printf("{\"phase\":\"%s\",\"mode\":\"%s\",\"fixture\":\"rotation-cache-v1\",\"model_loaded\":false,\"absolute_tolerance\":0.002",phase,sparse?"sparse":"dense");
            for (size_t i=0;i<25;++i) std::printf(",\"%s\":%llu",names[i],(unsigned long long)v[i]);std::printf("}\n");std::fflush(stdout);
        };
        frame("baseline");std::string command;
        while (std::getline(std::cin,command) && command!="quit") {require(strata_rotation_cache_fixture_v1(backend,command.c_str(),sparse,argv[4],v,25),"Scheduled cache fixture failed");frame(command.c_str());}
        result=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"SCHEDULER_CACHE_PROBE_FAILED %s\n",error.what());}
    if (backend) {strata_rotation_cache_fixture_v1(backend,"release",sparse,argv[4],v,25);ggml_backend_free(backend);}return result;
}
