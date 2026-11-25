#pragma once
// Included only in the explicit CPU fixture's vocab translation unit.
void strata_mtp_fixture_vocab_init(llama_vocab & vocab) {
    const char * flag=std::getenv("STRATA_MTP_PROCESS_FIXTURE");
    if (!flag || std::strcmp(flag,"1") || !vocab.pimpl->id_to_token.empty()) throw std::runtime_error("MTP fixture vocab owner refused");
    auto & state=*vocab.pimpl;
    state.id_to_token.resize(16);state.cache_token_to_piece.resize(16);
    for (int id=0;id<16;++id) {
        const auto text="fixture_"+std::to_string(id);
        state.id_to_token[id]={text,0.0f,LLAMA_TOKEN_ATTR_NORMAL};state.token_to_id[text]=id;state.cache_token_to_piece[id]=text;
    }
    state.special_eog_ids.insert(state.special_eos_id);
#if defined(STRATA_SERVER_COMPUTE_OWNER_FIXTURE)
    state.init_tokenizer(state.type);
#endif
}
