// Bounded original-backend persistent-buffer attribution. No model/server.
#include "ggml.h"
#include "ggml-backend.h"
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

static void require(bool value,const char * text) {
    if (!value) throw std::runtime_error(text);
}

int main(int argc,char ** argv) {
    if (argc!=5) return 2;
    ggml_backend_t backend=nullptr;
    ggml_context * context=nullptr;
    std::vector<ggml_backend_buffer_t> buffers;
    std::vector<ggml_tensor *> tensors;
    std::vector<bool> initialized;
    int result=1;
    const size_t bytes=std::stoull(argv[4]);
    if (bytes<64ULL*1024*1024 || bytes>512ULL*1024*1024 || (bytes&(bytes-1))) return 2;
    try {
        ggml_backend_load_all_from_path(argv[1]);
        const auto device=ggml_backend_dev_by_name(argv[2]);
        require(device!=nullptr,"Requested original backend device unavailable");
        require(std::strcmp(ggml_backend_dev_description(device),argv[3])==0,"Physical GPU identity differs");
        backend=ggml_backend_dev_init(device,nullptr);
        require(backend!=nullptr,"Native backend init failed");
        context=ggml_init({1024*1024,nullptr,true});
        require(context!=nullptr,"Metadata context unavailable");
        std::printf("{\"phase\":\"baseline\",\"live_buffers\":0,\"model_loaded\":false}\n");std::fflush(stdout);
        std::string command;
        while (std::getline(std::cin,command)) {
            if (command=="quit") break;
            if (command=="alloc-weights" || command=="alloc-compute" || command=="reserve-weights" || command=="reserve-compute") {
                require(buffers.size()<2,"Synthetic1GiB allocation ceiling");
                auto buffer=ggml_backend_alloc_buffer(backend,bytes);
                require(buffer!=nullptr,"Persistent native buffer allocation failed");
                buffers.push_back(buffer);
                ggml_backend_buffer_set_usage(buffer,command=="alloc-weights" || command=="reserve-weights" ?
                    GGML_BACKEND_BUFFER_USAGE_WEIGHTS : GGML_BACKEND_BUFFER_USAGE_COMPUTE);
                auto tensor=ggml_new_tensor_1d(context,GGML_TYPE_I32,bytes/sizeof(int32_t));
                require(ggml_backend_tensor_alloc(buffer,tensor,ggml_backend_buffer_get_base(buffer))==GGML_STATUS_SUCCESS,
                        "Native tensor binding failed");
                tensors.push_back(tensor);
                initialized.push_back(false);
            }
            if (command=="alloc-weights" || command=="alloc-compute" || command=="initialize") {
                require(!buffers.empty() && !initialized.back(),"One uninitialized native buffer required");
                const auto buffer=buffers.back();
                const auto tensor=tensors.back();
                // Vulkan fillBuffer is a32-bit fill; do not assume a nonzero
                // backend byte-clear has identical semantics on every device.
                ggml_backend_buffer_clear(buffer,0);
                const uint32_t marker=0x35353535;
                ggml_backend_tensor_set(tensor,&marker,0,sizeof(marker));
                ggml_backend_tensor_set(tensor,&marker,bytes-sizeof(marker),sizeof(marker));
                ggml_backend_synchronize(backend);
                initialized.back()=true;
            } else if (command=="free-last") {
                require(!buffers.empty(),"No persistent buffer to release");
                ggml_backend_synchronize(backend);
                ggml_backend_buffer_free(buffers.back());buffers.pop_back();tensors.pop_back();initialized.pop_back();
            } else if (command=="verify") {
                for (size_t index=0;index<tensors.size();++index) {
                    require(initialized[index],"Cannot verify uninitialized native data");
                    const auto tensor=tensors[index];
                    uint32_t first=0,last=0;
                    ggml_backend_tensor_get(tensor,&first,0,sizeof(first));
                    ggml_backend_tensor_get(tensor,&last,bytes-sizeof(last),sizeof(last));
                    require(first==0x35353535 && last==0x35353535,"Persistent buffer data changed");
                }
            } else if (command!="reserve-weights" && command!="reserve-compute")
                throw std::runtime_error("Unsupported synthetic command");
            std::printf("{\"phase\":\"%s\",\"live_buffers\":%zu,\"requested_live_bytes\":%llu,\"model_loaded\":false}\n",
                command.c_str(),buffers.size(),(unsigned long long)(buffers.size()*bytes));std::fflush(stdout);
        }
        result=0;
    } catch (const std::exception & error) {
        std::fprintf(stderr,"Persistent allocation fixture failed: %s\n",error.what());
    }
    if (backend) ggml_backend_synchronize(backend);
    for (auto buffer:buffers) ggml_backend_buffer_free(buffer);
    if (context) ggml_free(context);
    if (backend) ggml_backend_free(backend);
    return result;
}
