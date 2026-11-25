#pragma once

// Pure order policy; adapters own synchronization, imports and exact resources.
// Neither ordering is presumed invalid or commitment-efficient without evidence.
namespace native_retirement {
struct policy {
    bool explicit_unmap;
    bool memory_first;
};
template<class Operations>
void retire(const policy & selected, bool mapped, Operations & operations) {
    if (mapped && selected.explicit_unmap) operations.unmap();
    if (selected.memory_first) {
        operations.free_memory();
        operations.destroy_buffer();
    } else {
        operations.destroy_buffer();
        operations.free_memory();
    }
}
} // namespace native_retirement
