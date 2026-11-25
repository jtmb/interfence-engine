#include <cstdlib>
#include <cstring>
extern "C" bool strata_test_gpu_checkpoint();
int main() {const char * flag=std::getenv("STRATA_GPU_CHECKPOINT_FIXTURE");if (!flag || std::strcmp(flag,"1")) return 2;return strata_test_gpu_checkpoint()?0:1;}
