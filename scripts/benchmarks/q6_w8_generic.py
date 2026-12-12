"""Width-eight tiled reads under the serial-exact four-warp configuration."""
from q6_w8 import generate as base


def generate(source):
    text = base(source)
    # TU116 reports 7.5 to the host, selecting the Turing table (two warps
    # at width eight). The sm_61 PTX kernel itself uses the generic table
    # (four warps). Match them and check against eight width-one calls.
    old = "get_device_table_id(device.cc)"
    if text.count(old) != 1:
        raise ValueError("Unexpected table selection")
    text = text.replace(old, "MMVQ_PARAMETERS_GENERIC")
    anchor = "    auto measure = [&](int tiled, int round, int slot) {"
    if text.count(anchor) != 1:
        raise ValueError("Unexpected measurement loop")
    return text.replace(anchor, r"""    {
        std::vector<float> serial(rows * width), batch(rows * width);
        float * serial_dev = nullptr;
        CUDA_CHECK(cudaMalloc(&serial_dev, serial.size() * sizeof(float)));
        for (int c = 0; c < width; ++c) {
            run_graph<GGML_TYPE_Q6_K, 1>(ctx, bank, y + c*k, scratch, serial_dev + c*rows, rows, st);
        }
        CUDA_CHECK(cudaStreamSynchronize(st));
        CUDA_CHECK(cudaMemcpy(serial.data(), serial_dev, serial.size() * sizeof(float), cudaMemcpyDeviceToHost));
        CUDA_CHECK(cudaFree(serial_dev));
        run_graph<GGML_TYPE_Q6_K, width>(ctx, bank, y, scratch, z, rows, st);
        CUDA_CHECK(cudaStreamSynchronize(st));
        CUDA_CHECK(cudaMemcpy(batch.data(), z, batch.size() * sizeof(float), cudaMemcpyDeviceToHost));
        int mismatches = 0;
        for (size_t i = 0; i < batch.size(); ++i) {
            mismatches += memcmp(&serial[i], &batch[i], sizeof(float)) != 0;
        }
        std::printf("serial-exact %d %d\n", mismatches, width);
        std::fflush(stdout);
    }
""" + anchor, 1)
