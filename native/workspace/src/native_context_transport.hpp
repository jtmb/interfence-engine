#pragma once
#include "ggml-backend.h"
#include <memory>

// Explicit transport capability. The module and context owners must outlive it.
struct strata_context_transport {
    virtual ~strata_context_transport() = default;
    virtual bool healthy() const noexcept = 0;
    virtual bool backend_supported(ggml_backend_t) const = 0;
    virtual bool tensor_supported(const ggml_tensor *) const = 0;
    virtual void read(ggml_tensor *, void *, size_t) = 0;
    virtual void write(ggml_tensor *, const void *, size_t) = 0;
    virtual void poison() noexcept = 0;
};
