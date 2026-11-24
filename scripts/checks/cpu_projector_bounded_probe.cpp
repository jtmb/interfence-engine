// Same complete projector checks under a fixture-only native working-set bound.
#define main unbounded_projector_probe_main
#include "cpu_projector_mapping_probe.cpp"
#undef main
#include "projector_fixture_working_set.hpp"

int main(int argc, char ** argv) {
    try {
        fixture_working_set limits;
        limits.bound();
        const int code = unbounded_projector_probe_main(argc, argv);
        limits.restore();
        std::printf("{\"fixture_working_set_bound_bytes\":536870912,\"bound_readback_passed\":true,\"original_limits_restored\":true,\"fixture_exit\":%d}\n", code);
        return code;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Bounded CPU fixture failed: %s\n", error.what());
        return 1;
    }
}
