#pragma once

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <stdexcept>

struct fixture_working_set {
    SIZE_T minimum = 0;
    SIZE_T maximum = 0;
    DWORD flags = 0;
    bool active = false;

    static void require(bool value, const char * message) {
        if (!value) { throw std::runtime_error(message); }
    }

    fixture_working_set() {
        require(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &minimum, &maximum, &flags), "Original fixture limits unavailable");
    }

    void bound() {
        require(SetProcessWorkingSetSizeEx(GetCurrentProcess(), minimum, 512*1024*1024, 0x4 | 0x2), "Fixture residency bound failed");
        active = true;
        SIZE_T low = 0, high = 0;
        DWORD actual = 0;
        require(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &low, &high, &actual) && low == minimum && high == 512*1024*1024 && (actual & 0x4), "Fixture residency bound readback differs");
    }

    void restore() {
        require(SetProcessWorkingSetSizeEx(GetCurrentProcess(), minimum, maximum, flags), "Original fixture limits restore failed");
        SIZE_T low = 0, high = 0;
        DWORD actual = 0;
        require(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &low, &high, &actual) && low == minimum && high == maximum && actual == flags, "Restored fixture limits readback differs");
        active = false;
    }

    ~fixture_working_set() {
        if (active) { SetProcessWorkingSetSizeEx(GetCurrentProcess(), minimum, maximum, flags); }
    }
};
