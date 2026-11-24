#pragma once
#include <functional>
// Included in sampling.cpp. The limit covers visible payload, not opaque sampler allocations.
common_sampler_ptr common_sampler_checkpoint_clone(common_sampler * source,size_t limit,std::string & error,size_t * used) {
    if (used) *used=0;
    auto refuse=[&](const char * why) {error=why;return common_sampler_ptr{};};
    if (!source) return refuse("missing sampler owner");
    if (source->params.backend_sampling) return refuse("backend sampler checkpoint unsupported");
    if (source->grmr) return refuse("grammar sampler checkpoint not qualified");
    size_t remaining=limit;
    auto charge=[&](size_t count,size_t width) {if (width && count>remaining/width) return false;remaining-=count*width;return true;};
    if (!charge(1,sizeof(common_sampler)) || !charge(source->cur.size(),sizeof(llama_token_data)) || !charge(source->prev.data.size(),sizeof(llama_token))) return refuse("sampler visible payload budget refused");
    size_t nodes=0;
    std::function<bool(llama_sampler *,unsigned)> supports=[&](llama_sampler * sampler,unsigned depth) {
        if (!sampler) return true;
        if (depth>16 || ++nodes>128 || !sampler->iface) return false;
        if (llama_sampler_chain_get(sampler,-1)) {
            const int n=llama_sampler_chain_n(sampler);if (n<0 || n>128) return false;
            for (int i=0;i<n;++i) if (!supports(llama_sampler_chain_get(sampler,i),depth+1)) return false;
        }
        return sampler->iface->clone || sampler->ctx==nullptr;
    };
    if (!supports(source->rbudget,0) || !supports(source->chain,0)) return refuse("sampler clone capability unsupported");
    try {
        common_sampler_ptr result(common_sampler_clone(source));
        if (!result) return refuse("sampler clone returned no owner");
        common_sampler_copy(source,result.get());
        if (used) *used=limit-remaining;
        error.clear();return result;
    } catch (const std::exception & e) {error=e.what();return {};}
}
