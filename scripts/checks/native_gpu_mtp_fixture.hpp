#pragma once
#include "native_mtp_processing_model.hpp"
#include "native_speculative_group_checkpoint.hpp"
#include <nlohmann/json.hpp>
#include <cmath>
#include <iostream>
#include <set>
#include <tuple>

void strata_gpu_mtp_place(llama_model &, ggml_backend_dev_t);
using gpu_mtp_json = nlohmann::json;
struct strata_gpu_mtp_inspector {
    static std::vector<uint8_t> output(llama_context & ctx) {
        ctx.synchronize(); auto * buffer = ctx.buf_output.get();
        if (!buffer || !ggml_backend_buffer_is_host(buffer) || ggml_backend_buffer_get_size(buffer) > 1024*1024) throw std::runtime_error("Fixture output owner unsupported");
        auto * base = static_cast<const uint8_t *>(ggml_backend_buffer_get_base(buffer));
        return {base, base + ggml_backend_buffer_get_size(buffer)};
    }
};

namespace strata_gpu_mtp_test {
using strata_context_partial_test::require;
using strata_context_partial_test::state;
static constexpr double tolerance = 0.002;
inline ggml_tensor * root_tensor(ggml_tensor * tensor) { while (tensor && tensor->view_src) tensor = tensor->view_src; return tensor; }
inline bool device_tensor(ggml_tensor * tensor, ggml_backend_dev_t device) {
    auto * root = root_tensor(tensor);
    return root && root->buffer && ggml_backend_buft_get_device(ggml_backend_buffer_get_type(root->buffer)) == device;
}
struct model : strata_mtp_processing_test::model {
    ggml_context_ptr gpu_constants;
    ggml_backend_buffer_ptr gpu_storage;
    explicit model(ggml_backend_dev_t device) {
        strata_gpu_mtp_place(*this, device);
        gpu_constants.reset(ggml_init({ggml_tensor_overhead()*4, nullptr, true})); require(bool(gpu_constants), "GPU constants metadata failed");
        auto * tokens = ggml_new_tensor_2d(gpu_constants.get(), GGML_TYPE_F32, 128, 16);
        auto * output = ggml_new_tensor_2d(gpu_constants.get(), GGML_TYPE_F32, 128, 16);
        gpu_storage.reset(ggml_backend_alloc_ctx_tensors_from_buft(gpu_constants.get(), ggml_backend_dev_buffer_type(device)));
        require(bool(gpu_storage), "GPU constants allocation failed");
        ggml_backend_tensor_copy(tok_embd, tokens); ggml_backend_tensor_copy(projection, output);
        tok_embd = tokens; projection = output;
        require(device_tensor(tok_embd, device) && device_tensor(projection, device), "Synthetic GPU tables have wrong device owner");
    }
};
struct observer {
    llama_context * context = nullptr;
    ggml_backend_dev_t device = nullptr;
    uint64_t gpu_nodes = 0, cpu_nodes = 0, packed_bytes = 0, flash = 0, matmul = 0, copies = 0;
    gpu_mtp_json rows = gpu_mtp_json::array();
    std::string error;
    static bool callback(ggml_tensor * tensor, bool ask, void * opaque) {
        auto & self = *static_cast<observer *>(opaque);
        const bool selected = tensor->op == GGML_OP_SET_ROWS || tensor->op == GGML_OP_FLASH_ATTN_EXT || tensor->op == GGML_OP_MUL_MAT || tensor->op == GGML_OP_CPY;
        if (ask) return selected;
        try {
            require(self.context, "Missing observed context");
            auto backend = ggml_backend_sched_get_tensor_backend(self.context->get_sched(), tensor);
            const bool gpu = backend && ggml_backend_get_device(backend) == self.device && device_tensor(tensor, self.device);
            if (gpu) ++self.gpu_nodes; else ++self.cpu_nodes;
            if (gpu && tensor->op == GGML_OP_FLASH_ATTN_EXT) ++self.flash;
            if (gpu && tensor->op == GGML_OP_MUL_MAT) ++self.matmul;
            if (gpu && tensor->op == GGML_OP_CPY) ++self.copies;
            if (tensor->op != GGML_OP_SET_ROWS || tensor->type != GGML_TYPE_Q8_0) return true;
            require(gpu, "Q8 write did not execute on selected GPU");
            auto * input = tensor->src[0]; auto * ids = tensor->src[1];
            require(input && input->type == GGML_TYPE_F32 && input->ne[0] == 64 && input->ne[1] <= 4 && input->ne[2] == 1 && input->ne[3] == 1 &&
                ids && ids->type == GGML_TYPE_I64 && ggml_nelements(ids) == input->ne[1], "Unsupported observed Q8 write geometry");
            std::vector<int64_t> indices(input->ne[1]); ggml_backend_tensor_get(ids, indices.data(), 0, indices.size()*sizeof(int64_t));
            for (size_t r = 0; r < indices.size(); ++r) {
                require(indices[r] >= 0 && indices[r] < tensor->ne[1], "Observed Q8 index out of bounds");
                std::vector<float> values(64); std::vector<uint8_t> actual(68), expected(68);
                ggml_backend_tensor_get(input, values.data(), r*input->nb[1], values.size()*sizeof(float));
                require(ggml_quantize_chunk(GGML_TYPE_Q8_0, values.data(), expected.data(), 0, 1, 64, nullptr) == 68, "CPU Q8 reference extent differs");
                ggml_backend_tensor_get(tensor, actual.data(), size_t(indices[r])*tensor->nb[1], actual.size());
                self.rows.push_back({{"input", values}, {"packed", actual}, {"index", indices[r]}, {"tensor", ggml_get_name(tensor)}});
                std::cerr << "GPU_MTP_Q8_RECORD " << self.rows.back().dump() << std::endl;
                require(actual == expected, "Actual GPU MTP Q8 packed bytes differ from native CPU reference"); self.packed_bytes += actual.size();
            }
        } catch (const std::exception & e) { if (self.error.empty()) self.error = e.what(); }
        return true; // Observation failure is not a fabricated native abort status.
    }
    void check() const { if (!error.empty()) throw std::runtime_error(error); }
};
struct fixture {
    observer target_observer, draft_observer;
    std::unique_ptr<llama_context> target, draft;
    std::array<llama_tokens, 2> prompts, results;
    std::array<std::vector<std::vector<llama_token_data>>, 2> distributions;
    common_speculative spec;
    common_speculative_impl_draft_mtp * driver = nullptr;
    fixture(strata_mtp_processing_test::model & model, ggml_backend_dev_t device = nullptr) {
        auto cp = llama_context_default_params(); cp.n_ctx = 256; cp.n_batch = 32; cp.n_ubatch = 4; cp.n_seq_max = 2; cp.n_rs_seq = 2;
        cp.embeddings = true; cp.pooling_type = LLAMA_POOLING_TYPE_NONE; cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
        cp.type_k = cp.type_v = GGML_TYPE_Q8_0; cp.offload_kqv = device != nullptr; cp.kv_unified = true; cp.n_threads = cp.n_threads_batch = 1;
        if (device) { target_observer.device = draft_observer.device = device; cp.cb_eval = observer::callback; cp.cb_eval_user_data = &target_observer; }
        target = std::make_unique<llama_context>(model, cp); target_observer.context = target.get();
        cp.ctx_type = LLAMA_CONTEXT_TYPE_MTP; if (device) cp.cb_eval_user_data = &draft_observer;
        draft = std::make_unique<llama_context>(model, cp); draft_observer.context = draft.get();
        common_params_speculative params; params.draft.ctx_tgt = target.get(); params.draft.ctx_dft = draft.get(); params.draft.backend_sampling = false;
        params.draft.probabilistic = true; params.draft.n_max = 3; params.draft.p_min = 0;
        spec.impls.push_back(std::make_unique<common_speculative_impl_draft_mtp>(params, 2)); driver = static_cast<common_speculative_impl_draft_mtp *>(spec.impls[0].get());
        spec.impl_last.resize(2, nullptr); spec.dparams.resize(2);
        for (int seq = 0; seq < 2; ++seq) spec.dparams[seq] = {false, 3, 0, 0, &prompts[seq], &results[seq], &distributions[seq], 0.8f, uint32_t(42+seq)};
    }
    void process(int first, int count) {
        common_batch batch(target.get()); for (int seq = 0; seq < 2; ++seq) for (int p = first; p < first+count; ++p) batch.add((seq*5+p)%16, p, seq, true);
        require(llama_process(target.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get()) == 0 && common_speculative_process(&spec, batch), "Actual target/draft MTP processing failed");
        target->synchronize(); draft->synchronize(); target_observer.check(); draft_observer.check();
        for (int seq = 0; seq < 2; ++seq) for (int p = first; p < first+count; ++p) prompts[seq].push_back((seq*5+p)%16);
    }
};
inline uint64_t compare(llama_context & actual, llama_context & control, int rows, double & maximum) {
    actual.synchronize(); control.synchronize(); uint64_t checks = 0;
    for (auto item : {std::make_tuple(actual.get_embeddings(), control.get_embeddings(), rows*128),
        std::make_tuple(actual.get_embeddings_nextn(), control.get_embeddings_nextn(), rows*128), std::make_tuple(actual.get_logits(), control.get_logits(), rows*16)}) {
        require(std::get<0>(item) && std::get<1>(item), "Missing actual MTP outputs");
        for (int j = 0; j < std::get<2>(item); ++j) {
            double error = std::fabs(double(std::get<0>(item)[j])-std::get<1>(item)[j]);
            if (!std::isfinite(error) || error > tolerance) std::cerr << "GPU_MTP_NUMERIC_REFUSED " << gpu_mtp_json({{"component", j}, {"actual", std::get<0>(item)[j]}, {"expected", std::get<1>(item)[j]}, {"error", error}, {"tolerance", tolerance}}).dump() << std::endl;
            require(std::isfinite(error) && error <= tolerance, "GPU/CPU MTP numeric comparison failed"); maximum = std::max(maximum, error); ++checks;
        }
    }
    return checks;
}
inline std::vector<ggml_tensor *> storage(fixture & f) {
    ggml_context_ptr views(ggml_init({64*ggml_tensor_overhead(), nullptr, true})); require(bool(views), "Storage view metadata failed");
    std::set<ggml_tensor *> tensors;
    for (auto * context : {f.target.get(), f.draft.get()}) {
        auto * hybrid = dynamic_cast<llama_memory_hybrid *>(context->get_memory());
        auto * kv = hybrid ? hybrid->get_mem_attn() : dynamic_cast<llama_kv_cache *>(context->get_memory()); require(kv, "Missing fixture KV owner");
        auto full = kv->init_full(); auto * memory = static_cast<llama_kv_cache_context *>(full.get());
        for (auto il : kv->get_layer_ids()) { tensors.insert(root_tensor(kv->get_k_storage(il))); tensors.insert(root_tensor(memory->get_v(views.get(), il))); }
        if (hybrid) for (auto * vector : {&hybrid->get_mem_recr()->r_l, &hybrid->get_mem_recr()->s_l, &hybrid->get_mem_recr()->p_l}) for (auto * tensor : *vector) if (tensor) tensors.insert(root_tensor(tensor));
    }
    return {tensors.begin(), tensors.end()};
}
inline std::vector<uint8_t> owned_bytes(fixture & f, const std::vector<ggml_tensor *> & tensors) {
    f.target->synchronize(); f.draft->synchronize(); std::vector<uint8_t> bytes;
    auto append = [&](const std::vector<uint8_t> & part) { require(bytes.size()+part.size() <= 4*1024*1024, "Fixture observation budget exceeded"); bytes.insert(bytes.end(), part.begin(), part.end()); };
    append(state(*f.target)); append(state(*f.draft)); append(strata_gpu_mtp_inspector::output(*f.target)); append(strata_gpu_mtp_inspector::output(*f.draft));
    for (auto * tensor : tensors) { std::vector<uint8_t> part(ggml_nbytes(tensor)); ggml_backend_tensor_get(tensor, part.data(), 0, part.size()); append(part); }
    return bytes;
}
}

extern "C" bool strata_test_gpu_mtp() {
    using namespace strata_gpu_mtp_test;
    try {
        const char * path = std::getenv("STRATA_GPU_MTP_DLL"); const char * description = std::getenv("STRATA_GPU_MTP_DEVICE");
        require(path && description, "Explicit pinned GPU module/device required"); auto registry = ggml_backend_load(path); require(registry, "Pinned Vulkan load failed");
        ggml_backend_dev_t device = nullptr;
        for (size_t i = 0; i < ggml_backend_reg_dev_count(registry); ++i) { auto candidate = ggml_backend_reg_dev_get(registry, i); if (ggml_backend_dev_type(candidate) == GGML_BACKEND_DEVICE_TYPE_GPU && std::strcmp(ggml_backend_dev_description(candidate), description) == 0) { require(!device, "Ambiguous GPU device"); device = candidate; } }
        require(device, "Physical GPU identity differs");
        std::cout << gpu_mtp_json({{"phase", "initialized"}, {"device", description}}).dump() << std::endl;
        std::string command; std::getline(std::cin, command); require(command == "compute", "Explicit MTP compute command required");
        {
            model gpu_model(device); strata_mtp_processing_test::model cpu_model; fixture gpu(gpu_model, device), cpu(cpu_model);
            double maximum = 0; uint64_t outputs = 0, refusals = 0, accepted = 0, candidates = 0;
            gpu.process(0, 4); cpu.process(0, 4);
            outputs += compare(*gpu.target, *cpu.target, 8, maximum) + compare(*gpu.draft, *cpu.draft, 8, maximum);
            for (auto * f : {&gpu, &cpu}) for (int seq = 0; seq < 2; ++seq) common_speculative_begin(&f->spec, seq, f->prompts[seq]);
            auto tensors = storage(gpu); require(tensors.size() == 6, "Expected all target/draft cache and recurrent owners");
            for (auto * tensor : tensors) require(device_tensor(tensor, device), "KV/recurrent state is not actually GPU-backed");
            auto before = owned_bytes(gpu, tensors); auto pending = gpu.driver->pending_h; auto verification = gpu.driver->verify_h;
            auto target_identity = gpu.target->strata_checkpoint_identity, draft_identity = gpu.draft->strata_checkpoint_identity;
            std::string error;
            for (auto * context : {gpu.target.get(), gpu.draft.get()}) {
                auto * checkpoint = strata_cpu_context_capture(context, 601, 4*1024*1024, error);
                require(!checkpoint && error == "device context checkpoint unsupported", "GPU checkpoint did not explicitly refuse device owner"); ++refusals;
            }
            require(!strata_speculative_group_checkpoint::capture(gpu.spec, 601, 4*1024*1024, error) && error == "device context checkpoint unsupported", "GPU group checkpoint did not refuse"); ++refusals;
            require(owned_bytes(gpu, tensors) == before && gpu.driver->pending_h == pending && gpu.driver->verify_h == verification && gpu.target->strata_checkpoint_identity == target_identity && gpu.draft->strata_checkpoint_identity == draft_identity && !gpu.spec.strata_checkpoint_identity, "GPU checkpoint refusal changed an owned state");
            gpu.process(4, 4); cpu.process(4, 4);
            outputs += compare(*gpu.target, *cpu.target, 8, maximum) + compare(*gpu.draft, *cpu.draft, 8, maximum);
            for (auto * f : {&gpu, &cpu}) {
                for (int seq = 0; seq < 2; ++seq) f->spec.dparams[seq] = {true, 3, 8, llama_token((seq*5+7)%16), &f->prompts[seq], &f->results[seq], &f->distributions[seq], 0.8f, uint32_t(42+seq)};
                common_speculative_draft(&f->spec); f->draft->synchronize(); f->draft_observer.check();
            }
            for (int seq = 0; seq < 2; ++seq) {
                require(gpu.results[seq].size() == 3 && gpu.results[seq] == cpu.results[seq] && gpu.distributions[seq].size() == 3, "GPU/CPU actual MTP proposals differ");
                for (size_t row = 0; row < 3; ++row) {
                    auto & a = gpu.distributions[seq][row]; auto & b = cpu.distributions[seq][row]; require(a.size() == b.size(), "Candidate extent differs");
                    for (size_t j = 0; j < a.size(); ++j) { require(a[j].id == b[j].id && std::fabs(a[j].logit-b[j].logit) <= tolerance && std::fabs(a[j].p-b[j].p) <= tolerance, "GPU/CPU actual MTP candidates differ"); candidates += 3; }
                }
            }
            for (auto * f : {&gpu, &cpu}) {
                for (int seq = 0; seq < 2; ++seq) require(llama_memory_seq_rm(f->draft->get_memory(), seq, 8, -1), "Native speculative-tail removal refused");
                common_batch batch(f->target.get());
                for (int seq = 0; seq < 2; ++seq) { batch.add(f->spec.dparams[seq].id_last, 8, seq, true); for (int j = 0; j < 3; ++j) batch.add(f->results[seq][j], 9+j, seq, true); }
                require(llama_process(f->target.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get()) == 0 && common_speculative_process(&f->spec, batch), "Actual MTP proposal verification/catch-up failed");
                f->target->synchronize(); f->draft->synchronize(); f->target_observer.check(); f->draft_observer.check();
                common_speculative_accept(&f->spec, 0, 1); common_speculative_accept(&f->spec, 1, 2);
                for (int seq = 0; seq < 2; ++seq) for (int j = 0; j < 128; ++j) { require(f->driver->pending_h[seq][j] == f->driver->verify_h[seq][(seq+1)*128+j], "Actual accept selected wrong row owner"); if (f == &gpu) ++accepted; }
            }
            outputs += compare(*gpu.target, *cpu.target, 8, maximum) + compare(*gpu.draft, *cpu.draft, 8, maximum);
            for (auto * observed : {&gpu.target_observer, &gpu.draft_observer}) require(observed->flash && observed->matmul && observed->packed_bytes, "Missing actual GPU scheduler execution evidence");
            require(gpu.target_observer.copies, "Missing GPU recurrent copy execution");
            std::cout << gpu_mtp_json({{"phase", "computed"}, {"state", "passed_actual_GPU_MTP_synthetic_processing_not_recovery"},
                {"absolute_tolerance", tolerance}, {"max_absolute_error", maximum}, {"numeric_components", outputs}, {"candidate_components", candidates}, {"draft_tokens", 6},
                {"accept_components", accepted}, {"device_checkpoint_refusals", refusals}, {"refusal_owned_bytes_preserved", before.size()}, {"GPU_state_tensor_owners", tensors.size()},
                {"target_GPU_nodes", gpu.target_observer.gpu_nodes}, {"draft_GPU_nodes", gpu.draft_observer.gpu_nodes}, {"target_CPU_nodes", gpu.target_observer.cpu_nodes}, {"draft_CPU_nodes", gpu.draft_observer.cpu_nodes},
                {"target_flash", gpu.target_observer.flash}, {"draft_flash", gpu.draft_observer.flash}, {"target_matmul", gpu.target_observer.matmul}, {"draft_matmul", gpu.draft_observer.matmul}, {"recurrent_GPU_copies", gpu.target_observer.copies},
                {"exact_packed_bytes", gpu.target_observer.packed_bytes+gpu.draft_observer.packed_bytes}, {"target_packed_records", gpu.target_observer.rows}, {"draft_packed_records", gpu.draft_observer.rows},
                {"actual_MTP_process_draft_accept", true}, {"synthetic_not_learned_model", true}, {"GPU_recovery_qualified", false}, {"dense_cancellation_qualified", false}, {"server_request_recovery_qualified", false}, {"runtime_retry_installed", false}}).dump() << std::endl;
            std::getline(std::cin, command); require(command == "release", "Explicit GPU MTP release required");
        }
        ggml_backend_unload(registry);
        std::cout << gpu_mtp_json({{"phase", "released"}, {"contexts_and_model_owners_retired", true}}).dump() << std::endl;
        std::getline(std::cin, command); require(command == "quit", "Explicit GPU MTP quit required"); return true;
    } catch (const std::exception & e) { std::cerr << "GPU_MTP_REFUSED " << e.what() << std::endl; return false; }
}
