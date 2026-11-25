#pragma once
#include "native_context_transport.hpp"
#include <cstring>
#include <stdexcept>

// Dense default Vulkan buffer only. Sparse, other devices and unknown mutations refuse.
class strata_vulkan_checkpoint_transport : public strata_context_transport {
    ggml_backend_dev_t device;
    bool poisoned=false;
public:
    static constexpr size_t max_tensor_bytes=16ULL*1024*1024;
    explicit strata_vulkan_checkpoint_transport(ggml_backend_dev_t device):device(device) {
        if (!device || ggml_backend_dev_type(device)!=GGML_BACKEND_DEVICE_TYPE_GPU ||
            std::strcmp(ggml_backend_reg_name(ggml_backend_dev_backend_reg(device)),"Vulkan")) throw std::runtime_error("explicit Vulkan transport capability required");
    }
    bool healthy() const noexcept override {return !poisoned;}
    void poison() noexcept override {poisoned=true;}
    bool backend_supported(ggml_backend_t backend) const override {
        auto dev=ggml_backend_get_device(backend);
        return healthy() && dev && (dev==device || ggml_backend_dev_type(dev)==GGML_BACKEND_DEVICE_TYPE_CPU);
    }
    bool tensor_supported(const ggml_tensor * tensor) const override {
        return healthy() && tensor && tensor->buffer && tensor->data && ggml_nbytes(tensor)>0 && ggml_nbytes(tensor)<=max_tensor_bytes &&
            ggml_backend_buffer_get_type(tensor->buffer)==ggml_backend_dev_buffer_type(device);
    }
    void read(ggml_tensor * tensor,void * data,size_t bytes) override {
        if (!tensor_supported(tensor) || bytes!=ggml_nbytes(tensor)) throw std::runtime_error("Vulkan checkpoint read capability/extent refused");
        ggml_backend_tensor_get(tensor,data,0,bytes);
    }
    void write(ggml_tensor * tensor,const void * data,size_t bytes) override {
        if (!tensor_supported(tensor) || bytes!=ggml_nbytes(tensor)) throw std::runtime_error("Vulkan checkpoint write capability/extent refused");
        ggml_backend_tensor_set(tensor,data,0,bytes);
    }
};
