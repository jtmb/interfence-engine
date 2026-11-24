#pragma once
#include "ggml-backend.h"
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <cstdint>
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

// Strata-style file-tier hint, only for this process's read-only mapped upload sources.
// All GPU reads finish before pages become reclaimable; mappings and bytes remain intact.
static void cybertiel_stream_expert_upload(ggml_backend_t backend,ggml_tensor * dst,
                                          const void * data,size_t offset,size_t bytes) {
#ifdef _WIN32
    static const bool enabled=[] {const char * s=std::getenv("CYBERTIEL_STREAM_EXPERT_RELEASE");return s && std::strcmp(s,"1")==0;}();
    MEMORY_BASIC_INFORMATION memory{};
    const uintptr_t first=reinterpret_cast<uintptr_t>(data);
    if (enabled && bytes && first+bytes>=first &&
            VirtualQuery(data,&memory,sizeof(memory)) && memory.Type==MEM_MAPPED &&
            memory.State==MEM_COMMIT && memory.Protect==PAGE_READONLY &&
            reinterpret_cast<uintptr_t>(memory.BaseAddress)+memory.RegionSize>=first+bytes) {
        static bool reported=false;
        if(!reported){reported=true;std::fprintf(stderr,"cybertiel expert streaming:16MiB chunks, synchronize then release read-only mapped source pages\n");}
        SYSTEM_INFO info;GetSystemInfo(&info);const size_t page=info.dwPageSize;
        const size_t chunk=16*1024*1024;
        for(size_t at=0;at<bytes;at+=chunk) {
            const size_t count=bytes-at<chunk?bytes-at:chunk;
            const auto source=static_cast<const uint8_t *>(data)+at;
            ggml_backend_tensor_set_async(backend,dst,source,offset+at,count);
            ggml_backend_synchronize(backend);
            const uintptr_t begin=(reinterpret_cast<uintptr_t>(source)+page-1)/page*page;
            const uintptr_t end=(reinterpret_cast<uintptr_t>(source)+count)/page*page;
            if(end>begin && !VirtualUnlock(reinterpret_cast<void *>(begin),end-begin)) {
                const DWORD error=GetLastError();
                if(error!=ERROR_NOT_LOCKED)std::fprintf(stderr,"cybertiel expert streaming page hint unavailable:%lu\n",error);
            }
        }
        return;
    }
#endif
    ggml_backend_tensor_set_async(backend,dst,data,offset,bytes);
}
