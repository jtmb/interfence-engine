#include "native_retirement_policy.hpp"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <string>

struct fake_operations {
    std::string trace;
    void unmap() { trace += 'U'; }
    void free_memory() { trace += 'F'; }
    void destroy_buffer() { trace += 'D'; }
};
int main() {
    for (bool mapped : {false, true}) {
        for (bool explicit_unmap : {false, true}) {
            for (bool memory_first : {false, true}) {
                fake_operations operations;
                native_retirement::retire({explicit_unmap, memory_first}, mapped, operations);
                const std::string expected = std::string(mapped && explicit_unmap ? "U" : "")+
                    (memory_first ? "FD" : "DF");
                assert(operations.trace == expected);
            }
        }
    }
}
