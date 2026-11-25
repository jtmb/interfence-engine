#include "attention_subgroup_policy.hpp"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>

int main() {
    using attention_subgroup::choose;
    assert(choose(32,64,false,32,64)==64);
    assert(choose(32,64,true,32,64)==32);
    assert(choose(32,64,true,64,64)==64);
    assert(choose(32,32,false,0,0)==32);
    assert(choose(32,16,true,8,16)==16);
    assert(choose(32,64,false,0,0)==64);
    unsigned refused=0;
    try {choose(32,0,false,0,0);} catch (const std::invalid_argument &) {++refused;}
    try {choose(31,64,true,32,64);} catch (const std::invalid_argument &) {++refused;}
    try {choose(32,64,true,64,32);} catch (const std::invalid_argument &) {++refused;}
    assert(refused==3);
}
