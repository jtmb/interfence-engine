#pragma once

#include <cstddef>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

class readonly_cpu_weights {
public:
    readonly_cpu_weights(const std::string & path) {
#ifdef _WIN32
        if (path.empty() || path.size() > 32760) {
            throw std::runtime_error("CPU mapped weight path exceeds its bound");
        }
        const int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path.c_str(), -1, nullptr, 0);
        if (count <= 0) {
            throw std::runtime_error("CPU mapped weight path is not UTF-8");
        }
        std::wstring wide(count, L'\0');
        if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path.c_str(), -1, &wide[0], count)) {
            throw std::runtime_error("CPU mapped weight path conversion failed");
        }
        try {
            file = CreateFileW(wide.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
            LARGE_INTEGER length;
            if (file == INVALID_HANDLE_VALUE || GetFileType(file) != FILE_TYPE_DISK ||
                    !GetFileSizeEx(file, &length) || length.QuadPart <= 0 || uint64_t(length.QuadPart) > 8ULL*1024*1024*1024 ||
                    uint64_t(length.QuadPart) > std::numeric_limits<size_t>::max()) {
                throw std::runtime_error("CPU mapped weights require an existing disk file of at most 8 GiB");
            }
            bytes = size_t(length.QuadPart);
            mapping = CreateFileMappingW(file, nullptr, PAGE_READONLY, 0, 0, nullptr);
            if (!mapping) {
                throw std::runtime_error("CPU readonly weight mapping creation failed");
            }
            base = MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, bytes);
            if (!base) {
                throw std::runtime_error("CPU readonly weight mapping view failed");
            }
        } catch (...) {
            close();
            throw;
        }
#else
        (void) path;
        throw std::runtime_error("CPU mapped projector weights are not supported on this platform");
#endif
    }

    readonly_cpu_weights(const readonly_cpu_weights &) = delete;
    readonly_cpu_weights & operator=(const readonly_cpu_weights &) = delete;

    ~readonly_cpu_weights() {
        close();
    }

    size_t size() const { return bytes; }
    void * data() const { return base; }

    void * range(size_t offset, size_t length) const {
        if (!base || length == 0 || offset > bytes || length > bytes - offset) {
            throw std::runtime_error("CPU mapped tensor extent is outside its file");
        }
        return static_cast<uint8_t *>(base) + offset;
    }

private:
    void close() noexcept {
#ifdef _WIN32
        if (base) { UnmapViewOfFile(base); base = nullptr; }
        if (mapping) { CloseHandle(mapping); mapping = nullptr; }
        if (file != INVALID_HANDLE_VALUE) { CloseHandle(file); file = INVALID_HANDLE_VALUE; }
#endif
        bytes = 0;
    }

    void * base = nullptr;
    size_t bytes = 0;
#ifdef _WIN32
    HANDLE file = INVALID_HANDLE_VALUE;
    HANDLE mapping = nullptr;
#endif
};
