#pragma once

#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>

namespace ggml_vk_host_commit {

enum class decision { proceed, wait, expired };

struct policy {
    bool enabled = false;
    uint64_t floor_bytes = 0;
    uint64_t margin_bytes = 0;
    uint64_t maximum_wait_ms = 0;

    decision check(uint64_t charge_bytes, uint64_t available_bytes, uint64_t elapsed_ms) const {
        if (!enabled) {
            return decision::proceed;
        }
        if (charge_bytes <= available_bytes && floor_bytes <= available_bytes - charge_bytes &&
                margin_bytes <= available_bytes - charge_bytes - floor_bytes) {
            return decision::proceed;
        }
        return elapsed_ms >= maximum_wait_ms ? decision::expired : decision::wait;
    }
};

inline uint64_t parse_number(const std::string & text) {
    if (text.empty()) {
        throw std::invalid_argument("Empty host commit admission field");
    }
    uint64_t value = 0;
    for (const char c : text) {
        if (c < '0' || c > '9' || value > (std::numeric_limits<uint64_t>::max() - (c - '0')) / 10) {
            throw std::invalid_argument("Invalid host commit admission field");
        }
        value = value * 10 + (c - '0');
    }
    return value;
}

inline policy parse(const char * text) {
    if (!text) {
        return {};
    }
    const std::string input(text);
    if (input.size() > 128 || input.compare(0, 2, "1;") != 0) {
        throw std::invalid_argument("Invalid host commit admission version");
    }
    const size_t second = input.find(';', 2);
    const size_t third = second == std::string::npos ? second : input.find(';', second + 1);
    if (second == std::string::npos || third == std::string::npos || input.find(';', third + 1) != std::string::npos) {
        throw std::invalid_argument("Invalid host commit admission fields");
    }
    policy result;
    result.enabled = true;
    result.floor_bytes = parse_number(input.substr(2, second - 2));
    result.margin_bytes = parse_number(input.substr(second + 1, third - second - 1));
    result.maximum_wait_ms = parse_number(input.substr(third + 1));
    if (result.floor_bytes > (uint64_t(1) << 40) || result.margin_bytes > (uint64_t(1) << 40) ||
            result.maximum_wait_ms > 300000) {
        throw std::invalid_argument("Host commit admission settings exceed bounds");
    }
    return result;
}

} // namespace ggml_vk_host_commit
