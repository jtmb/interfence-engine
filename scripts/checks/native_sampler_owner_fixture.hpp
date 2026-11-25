#pragma once
// Included in sampling.cpp only in the CPU/static owner fixture.
#include <array>
#include <cstdint>

namespace strata_sampler_owner_test {
static void require(bool value,const char * message) {if (!value) throw std::runtime_error(message);}
static common_sampler_ptr make() {
    common_params_sampling p;p.no_perf=true;
    common_sampler_ptr out(new common_sampler{p,nullptr,nullptr,nullptr,ring_buffer<llama_token>(32),{},{},std::mt19937(1337)});
    out->rbudget=common_reasoning_budget_init(nullptr,{{1}},{{6}},{7,8,9},4);
    out->chain=llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(out->chain,llama_sampler_init_penalties(16,32,1.1f,0.1f,0.1f));
    llama_sampler_chain_add(out->chain,llama_sampler_init_dist(42));
    out->cur.resize(16);for (size_t i=0;i<16;++i) out->cur[i]={int32_t(i),float((i*7)%19)/16,float(i+1)/136};
    out->cur_p={out->cur.data(),out->cur.size(),3,false};out->rng.discard(7);
    common_sampler_accept(out.get(),1,true);common_sampler_accept(out.get(),2,true);return out;
}
static bool same_candidates(const std::vector<llama_token_data> & a,const std::vector<llama_token_data> & b) {
    if (a.size()!=b.size()) return false;
    for (size_t i=0;i<a.size();++i) if (a[i].id!=b[i].id || a[i].logit!=b[i].logit || a[i].p!=b[i].p) return false;
    return true;
}
}
extern "C" bool strata_test_sampler_owner(uint64_t * out,size_t count) {
    using namespace strata_sampler_owner_test;
    if (!out || count<12) return false;std::fill(out,out+count,0);out[0]=1;
    try {
        auto source=make();common_sampler_ptr clone(common_sampler_clone(source.get()));auto oracle=make();common_sampler_copy(source.get(),oracle.get());
        require(bool(clone),"Native sampler clone missing");
        out[1]=clone->cur.data()!=source->cur.data();out[2]=clone->cur_p.data==source->cur_p.data;
        out[3]=clone->cur_p.data==clone->cur.data();
        // Refuse the observed alias before ever freeing or reallocating its source.
        if (!out[1] || out[2] || !out[3]) return false;
        require(same_candidates(source->cur,clone->cur) && clone->cur_p.size==source->cur_p.size && clone->cur_p.selected==3 && !clone->cur_p.sorted,"Clone lost candidate metadata");
        const auto original=source->cur;
        auto * candidates=common_sampler_get_candidates(clone.get(),true);
        require(candidates->data==clone->cur.data() && candidates->sorted && same_candidates(source->cur,original),"Sorting clone mutated source candidates");
        source->cur.assign(4096,{0,-100,0});source.reset();
        require(clone->cur_p.data==clone->cur.data() && clone->cur_p.size==16,"Clone candidate ownership lost after source retirement");
        common_sampler_ptr clone2(common_sampler_clone(clone.get()));require(clone2->cur_p.data==clone2->cur.data() && clone2->cur_p.data!=clone->cur_p.data,"Clone-of-clone alias");
        for (int step=0;step<128;++step) {
            require(clone->rng()==oracle->rng(),"Rejection RNG state differs from native copy");
            std::array<llama_token_data,16> a{},b{};
            for (int i=0;i<16;++i) a[i]=b[i]={i,float((i*13+step*7)%31)/17,0};
            llama_token_data_array aa{a.data(),a.size(),-1,false},bb{b.data(),b.size(),-1,false};
            llama_sampler_apply(clone->rbudget,&aa);llama_sampler_apply(oracle->rbudget,&bb);
            llama_sampler_apply(clone->chain,&aa);llama_sampler_apply(oracle->chain,&bb);
            require(aa.selected>=0 && bb.selected>=0 && size_t(aa.selected)<aa.size && size_t(bb.selected)<bb.size,"Invalid native sampler output");
            const auto token=aa.data[aa.selected].id;require(token==bb.data[bb.selected].id,"Native cloned chain RNG/history diverged");
            common_sampler_accept(clone.get(),token,true);common_sampler_accept(oracle.get(),token,true);
            require(clone->prev.to_vector()==oracle->prev.to_vector() && common_reasoning_budget_get_state(clone->rbudget)==common_reasoning_budget_get_state(oracle->rbudget),"Native clone history/reasoning state diverged");
            for (size_t i=0;i<aa.size;++i) require(a[i].id==b[i].id && a[i].logit==b[i].logit && a[i].p==b[i].p,"Native clone distribution differs");
            ++out[4];
        }
        auto empty=make();empty->cur.clear();empty->cur_p={};common_sampler_ptr empty_clone(common_sampler_clone(empty.get()));require(empty_clone->cur_p.data==nullptr && empty_clone->cur_p.size==0,"Empty clone candidate pointer fabricated");
        out[5]=1;out[6]=1;out[7]=1;
        auto sliced=make();for (auto & token:sliced->cur) token.logit=0;
        sliced->cur_p={sliced->cur.data(),sliced->cur.size(),-1,false};
        std::unique_ptr<llama_sampler,decltype(&llama_sampler_free)> xtc(llama_sampler_init_xtc(1.0f,0.05f,1,42),llama_sampler_free);
        llama_sampler_apply(xtc.get(),&sliced->cur_p);
        const size_t offset=sliced->cur_p.data-sliced->cur.data();out[8]=offset;
        require(offset>0 && sliced->cur_p.size>0,"Actual native XTC did not create a candidate slice");sliced->cur_p.selected=0;
        const auto first=sliced->cur_p.data[0];const auto extent=sliced->cur_p.size;
        common_sampler_ptr sliced_clone(common_sampler_clone(sliced.get()));auto sliced_copy=make();common_sampler_copy(sliced.get(),sliced_copy.get());
        out[9]=sliced_clone->cur_p.data==sliced_clone->cur.data()+offset && sliced_copy->cur_p.data==sliced_copy->cur.data()+offset;
        if (!out[9]) return false;
        require(sliced_clone->cur_p.size==extent && sliced_copy->cur_p.size==extent && sliced_clone->cur_p.selected==0 && sliced_copy->cur_p.selected==0 && sliced_clone->cur_p.sorted && sliced_copy->cur_p.sorted,"Native sliced candidate metadata changed");
        sliced.reset();require(sliced_clone->cur_p.data[0].id==first.id && sliced_copy->cur_p.data[0].id==first.id && sliced_clone->cur_p.data[0].p==first.p && sliced_copy->cur_p.data[0].p==first.p,"Sliced clone/copy lost active data after source retirement");out[10]=1;
        for (int invalid=0;invalid<4;++invalid) {
            auto bad=make(),destination=make();const auto destination_candidates=destination->cur;const auto destination_history=destination->prev.to_vector();
            if (invalid==0) bad->cur_p={nullptr,1,-1,false};
            if (invalid==1) bad->cur_p.size=bad->cur.size()+1;
            if (invalid==2) bad->cur_p.data=reinterpret_cast<llama_token_data *>(reinterpret_cast<uintptr_t>(bad->cur.data())+1);
            if (invalid==3) bad->cur_p.data=destination->cur.data();
            bool clone_refused=false,copy_refused=false;
            try {common_sampler_ptr unexpected(common_sampler_clone(bad.get()));} catch (const std::invalid_argument &) {clone_refused=true;}
            try {common_sampler_copy(bad.get(),destination.get());} catch (const std::invalid_argument &) {copy_refused=true;}
            require(clone_refused && copy_refused && same_candidates(destination->cur,destination_candidates) && destination->prev.to_vector()==destination_history,"Invalid candidate view was accepted or copy mutated its destination");++out[11];
        }
        return true;
    } catch (const std::exception & e) {std::fprintf(stderr,"SAMPLER_OWNER_REFUSED %s\n",e.what());return false;}
}
