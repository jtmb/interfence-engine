#include "ggml.h"
#include "ggml-backend.h"
#include "llama.h"
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>

extern "C" bool strata_llama_cache_fixture_v1(ggml_backend_t,const char *,bool,uint64_t *,size_t);
static void require(bool value,const char * text) {if (!value) throw std::runtime_error(text);}
int main(int argc,char ** argv) {
    if (argc!=4) return 2;ggml_backend_t backend=nullptr;uint64_t values[14]{};int result=1;bool sparse=std::strcmp(argv[3],"sparse")==0;
    try {
        require(sparse || std::strcmp(argv[3],"dense")==0,"Explicit adapter required");ggml_backend_load_all_from_path(argv[1]);
        auto dev=ggml_backend_dev_by_name("Vulkan0");require(dev && std::strcmp(ggml_backend_dev_description(dev),argv[2])==0,"Exact physical GPU differs");
        backend=ggml_backend_dev_init(dev,nullptr);require(backend,"Owned backend unavailable");
        auto frame=[&](const char * phase) {
            std::printf("{\"phase\":\"%s\",\"mode\":\"%s\",\"fixture\":\"llama-cache-v1\",\"capacity_bytes\":%llu,\"backed_bytes\":%llu,\"device_address\":%llu,\"reference_checks\":%llu,\"packed_bytes_verified\":%llu,\"refusal_checks\":%llu,\"state_bytes\":%llu,\"output_hash\":%llu,\"state_hash\":%llu,\"used_cells\":%llu,\"state_write_tensor_calls\":%llu,\"state_read_tensor_calls\":%llu,\"restored\":%s,\"memory_flags\":%llu,\"verified_bytes\":%llu,\"full_data_hash\":%llu,\"absolute_tolerance\":0.002,\"model_loaded\":false}\n",phase,sparse?"sparse":"dense",(unsigned long long)values[0],(unsigned long long)values[1],(unsigned long long)values[2],(unsigned long long)values[3],(unsigned long long)values[4],(unsigned long long)values[5],(unsigned long long)values[6],(unsigned long long)values[7],(unsigned long long)values[8],(unsigned long long)values[9],(unsigned long long)values[10],(unsigned long long)values[11],values[12]?"true":"false",(unsigned long long)values[13],(unsigned long long)values[4],(unsigned long long)values[7]);std::fflush(stdout);
        };
        frame("baseline");std::string command;
        while (std::getline(std::cin,command) && command!="quit") {require(strata_llama_cache_fixture_v1(backend,command.c_str(),sparse,values,14),"Real cache fixture operation failed");frame(command.c_str());}
        result=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"LLAMA_CACHE_PROBE_FAILED %s\n",error.what());}
    if (backend) {strata_llama_cache_fixture_v1(backend,"release",sparse,values,14);ggml_backend_free(backend);}return result;
}
