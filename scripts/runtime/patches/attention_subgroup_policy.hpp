#pragma once
#include <cstdint>
#include <stdexcept>

namespace attention_subgroup {
// A shader specialization must match the execution subgroup. A preferred size
// is legal only when the backend can actually require it for compute pipelines.
inline uint32_t choose(uint32_t preferred,uint32_t native,bool can_require,uint32_t minimum,uint32_t maximum) {
    auto power_of_two=[](uint32_t value) {return value && !(value&(value-1));};
    if (!power_of_two(native) || !power_of_two(preferred)) throw std::invalid_argument("Unknown attention subgroup layout");
    if (!can_require) return native;
    if (!power_of_two(minimum) || !power_of_two(maximum) || minimum>maximum)
        throw std::invalid_argument("Invalid required-subgroup capability range");
    return preferred>=minimum && preferred<=maximum?preferred:native;
}
}
