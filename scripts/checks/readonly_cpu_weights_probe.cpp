// Complete owned-file byte checks and native mapping lifetime. No model or GPU.
#include "readonly-cpu-weights.hpp"
#include <psapi.h>
#include <cstdio>
#include <limits>
#include <initializer_list>
#include <utility>

static void require(bool value, const char * message) {
    if (!value) { throw std::runtime_error(message); }
}

static size_t private_bytes() {
    PROCESS_MEMORY_COUNTERS_EX counters{};
    counters.cb = sizeof(counters);
    require(GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&counters), sizeof(counters)), "Private counter unavailable");
    return counters.PrivateUsage;
}

int main(int argc, char ** argv) {
    if (argc != 2) { return 2; }
    try {
        DWORD handles_before = 0, handles_after = 0;
        require(GetProcessHandleCount(GetCurrentProcess(), &handles_before), "Handle count unavailable");
        const size_t before = private_bytes();
        size_t after = 0;
        int refusals = 0;
        {
            readonly_cpu_weights owner(argv[1]);
            require(owner.size() == 16*1024*1024, "Explicit owned fixture extent differs");
            MEMORY_BASIC_INFORMATION info{};
            require(VirtualQuery(owner.data(), &info, sizeof(info)) == sizeof(info), "Mapping metadata unavailable");
            require(info.Type == MEM_MAPPED && info.Protect == PAGE_READONLY, "Expected readonly file-backed mapping");
            const auto * bytes = static_cast<const uint8_t *>(owner.range(0, owner.size()));
            for (size_t i = 0; i < owner.size(); ++i) {
                require(bytes[i] == uint8_t(i % 251), "Complete mapped bytes differ");
            }
            for (const auto pair : {std::pair<size_t, size_t>{0, 0}, {owner.size(), 1},
                    {std::numeric_limits<size_t>::max(), 1}, {1, std::numeric_limits<size_t>::max()}}) {
                try { owner.range(pair.first, pair.second); } catch (const std::runtime_error &) { ++refusals; }
            }
            require(refusals == 4, "Range overflow/extent refusal missing");
            const HANDLE writer = CreateFileA(argv[1], GENERIC_WRITE, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (writer != INVALID_HANDLE_VALUE) { CloseHandle(writer); throw std::runtime_error("Active weight mapping allowed a writer"); }
            require(GetLastError() == ERROR_SHARING_VIOLATION, "Writer refusal was not the owned read-share contract");
            after = private_bytes();
            require(after <= before + 1024*1024, "Readonly mapping unexpectedly charged a private payload copy");
        }
        require(GetProcessHandleCount(GetCurrentProcess(), &handles_after) && handles_after == handles_before, "Native mapping handles leaked");
        std::printf("{\"passed\":true,\"full_bytes_checked\":16777216,\"range_refusals\":4,\"writer_share_refused\":true,\"handles_restored\":true,\"private_before\":%llu,\"private_after\":%llu,\"model_loaded\":false}\n",
                (unsigned long long) before, (unsigned long long) after);
        return 0;
    } catch (const std::exception & error) {
        std::fprintf(stderr, "Readonly CPU weights fixture failed: %s\n", error.what());
        return 1;
    }
}
