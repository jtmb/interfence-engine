// Include in the fixed Q8 fixture namespace. Launch (2, splits, H)
// blocks of (32, 4) threads. Each block covers 128 output components.
__global__ void compact_values(const float * logits, const char * values, float * parts, float2 * meta) {
    const int lane = threadIdx.x, warp = threadIdx.y, head = blockIdx.z;
    const int col = blockIdx.x*128 + lane*4;
    __shared__ float weights[4][W][32];
    __shared__ float4 partial[4][32];
    __shared__ float2 stats[4];
    float peak[W], den[W] = {};
    float4 acc[W] = {};
#pragma unroll
    for (int j = 0; j < W; ++j) peak[j] = -FLT_MAX/2;
    for (int first = blockIdx.y*128+warp*32; first < N; first += gridDim.y*128) {
        float4 first_value;
        dequantize_V_q8_0<float, 4>(values+((head/(H/G))*N+first)*row, &first_value, col);
#pragma unroll
        for (int j = 0; j < W; ++j) {
            const float s = logits[(head*W+j)*N+first+lane];
            float next = fmaxf(peak[j], warp_reduce_max(s+FATTN_KQ_MAX_OFFSET));
            float rescale = expf(peak[j]-next);
            peak[j] = next;
            float w = expf(s-next);
            den[j] = den[j]*rescale+w;
            weights[warp][j][lane] = w;
            // Match the serial first-term rounding before rescaling.
            float w0 = __shfl_sync(0xffffffff, w, 0);
            acc[j].x = __fmaf_rn(acc[j].x, rescale, __fmul_rn(first_value.x, w0));
            acc[j].z = __fmaf_rn(acc[j].z, rescale, __fmul_rn(first_value.z, w0));
            acc[j].y = __fmaf_rn(acc[j].y, rescale, __fmul_rn(first_value.y, w0));
            acc[j].w = __fmaf_rn(acc[j].w, rescale, __fmul_rn(first_value.w, w0));
        }
        __syncwarp();
#pragma unroll
        for (int i = 1; i < 32; ++i) {
            float4 value;
            dequantize_V_q8_0<float, 4>(values+((head/(H/G))*N+first+i)*row, &value, col);
#pragma unroll
            for (int j = 0; j < W; ++j) {
                float w = weights[warp][j][i];
                acc[j].x += value.x*w;
                acc[j].z += value.z*w;
                acc[j].y += value.y*w;
                acc[j].w += value.w*w;
            }
        }
        __syncwarp();
    }
#pragma unroll
    for (int j = 0; j < W; ++j) {
        if (lane == 0) stats[warp].x = peak[j];
        __syncthreads();
        float m = warp_reduce_max(lane < 4 ? stats[lane].x : -FLT_MAX/2);
        float factor = expf(peak[j]-m);
        partial[warp][lane] = make_float4(acc[j].x*factor, acc[j].y*factor, acc[j].z*factor, acc[j].w*factor);
        float normalizer = warp_reduce_sum(den[j]*factor);
        if (lane == 0) stats[warp].y = normalizer;
        __syncthreads();
        if (warp == 0) {
            int idx = (j*H+head)*gridDim.y+blockIdx.y;
            float4 sum = {};
#pragma unroll
            for (int i = 0; i < 4; ++i) {
                sum.x += partial[i][lane].x;
                sum.z += partial[i][lane].z;
                sum.y += partial[i][lane].y;
                sum.w += partial[i][lane].w;
            }
            parts[idx*D+col] = sum.x;
            parts[idx*D+col+2] = sum.z;
            parts[idx*D+col+1] = sum.y;
            parts[idx*D+col+3] = sum.w;
            float z = warp_reduce_sum(lane < 4 ? stats[lane].y : 0.f);
            if (blockIdx.x == 0 && lane == 0) meta[idx] = make_float2(m,z);
        }
        __syncthreads();
    }
}
