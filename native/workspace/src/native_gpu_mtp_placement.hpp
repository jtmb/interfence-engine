#pragma once
// Included only beside llama_model::impl in the explicit synthetic fixture build.
void strata_gpu_mtp_place(llama_model & model, ggml_backend_dev_t device) {
    const char * flag = std::getenv("STRATA_GPU_MTP_FIXTURE");
    if (!flag || std::strcmp(flag, "1") || !device || ggml_backend_dev_type(device) != GGML_BACKEND_DEVICE_TYPE_GPU ||
        !model.devices.empty() || !model.pimpl->dev_layer.empty() || !model.pimpl->ctxs_bufs.empty() ||
        model.hparams.n_layer_all == 0 || model.hparams.n_layer_all > 8) throw std::runtime_error("GPU fixture placement owner refused");
    auto cpu = ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_CPU);
    if (!cpu) throw std::runtime_error("GPU fixture CPU backend unavailable");
    model.devices.push_back({false, device});
    model.params.n_gpu_layers = model.hparams.n_layer_all + 1;
    model.params.split_mode = LLAMA_SPLIT_MODE_LAYER;
    model.pimpl->cpu_buft_list = make_cpu_buft_list({}, false, true);
    model.pimpl->gpu_buft_list.emplace(device, make_gpu_buft_list(device, LLAMA_SPLIT_MODE_LAYER, nullptr));
    model.pimpl->dev_input = {cpu, &model.pimpl->cpu_buft_list};
    model.pimpl->dev_output = {device, &model.pimpl->gpu_buft_list.at(device)};
    model.pimpl->dev_layer.resize(model.hparams.n_layer_all, {device, &model.pimpl->gpu_buft_list.at(device)});
}
