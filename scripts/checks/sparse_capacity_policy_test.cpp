#include "sparse_capacity_policy.hpp"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <initializer_list>

int main() {
    assert(sparse_capacity::grow(1024,0,1,64)==64);
    assert(sparse_capacity::grow(1024,64,64,64)==64);
    assert(sparse_capacity::grow(1024,128,1,64)==128);
    assert(sparse_capacity::grow(1024,128,129,64)==192);
    assert(sparse_capacity::grow(1024,128,1024,64)==1024);
    unsigned refused=0;
    for (auto value : {0ULL,63ULL,1025ULL}) {
        try {sparse_capacity::grow(1024,0,value,0);}
        catch (const std::invalid_argument &) {++refused;}
    }
    assert(refused==3);
    try {sparse_capacity::grow(1024,128,1025,64);assert(false);}
    catch (const std::invalid_argument &) {}
    try {sparse_capacity::grow(1024,65,128,64);assert(false);}
    catch (const std::invalid_argument &) {}
}
