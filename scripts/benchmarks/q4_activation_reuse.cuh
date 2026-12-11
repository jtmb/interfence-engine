// Fixed width-eight synthetic verifier. Each entry describes the eight
// activation bytes paired with one lane's four-bit weights.
namespace q4_probe {
struct alignas(16) Slice {
    int lo, hi, sum;
    float scale;
};

__global__ void prepare(const block_q8_1 * src, Slice * dst) {
    int i = blockIdx.x*blockDim.x + threadIdx.x;
    const auto & b = src[i/4];
    const int * q = reinterpret_cast<const int *>(b.qs) + i%4;
    int sum = ggml_cuda_dp4a(0x01010101, q[4], ggml_cuda_dp4a(0x01010101, q[0], 0));
    int slot = (i/32)*32 + (i/4%2)*16 + (i/8%4)*4 + i%4;
    dst[slot] = {q[0], q[4], sum, __low2float(b.ds)};
}

template<int K>
__global__ void project(const block_q4_K * __restrict__ weights, const Slice * __restrict__ activations,
                        float * output, int rows) {
    constexpr int blocks = K/256;
    const int lane = threadIdx.x, warp = threadIdx.y, row = blockIdx.x*4;
    const int group = (lane/4)%4;
    float acc[4][8] = {};
    // Four warps, two weight blocks per warp, as in single-token MMVQ.
#pragma unroll 1
    for (int b = warp*2+lane/16; b < blocks; b += 8) {
        int low[4][2], high[4][2], sc[4][2], mn[4][2];
        float2 dm[4];
#pragma unroll
        for (int i=0; i<4; ++i) {
            const auto & w = weights[(row+i)*blocks+b];
            dm[i] = __half22float2(w.dm);
            const int * v = reinterpret_cast<const int *>(w.qs) + group*8 + lane%4;
#pragma unroll
            for (int t=0; t<2; ++t) {
                low[i][t] = (v[0] >> (4*t)) & 0x0f0f0f0f;
                high[i][t] = (v[4] >> (4*t)) & 0x0f0f0f0f;
                int k = (group%2)*2+t;
                int a = w.scales[k], m = w.scales[k+4], h = w.scales[k+8];
                sc[i][t] = group<2 ? a&63 : (h&15) | ((a>>6)<<4);
                mn[i][t] = group<2 ? m&63 : (h>>4) | ((m>>6)<<4);
            }
        }
#pragma unroll
        for (int j=0; j<8; ++j) {
            const Slice * x = activations + j*(K/8)+b*32+lane%16;
#pragma unroll
            for (int i=0; i<4; ++i) {
                float d=0, m=0;
#pragma unroll
                for (int t=0; t<2; ++t) {
                    Slice s = x[t*16];
                    int dot = ggml_cuda_dp4a(high[i][t],s.hi,ggml_cuda_dp4a(low[i][t],s.lo,0));
                    d += s.scale*(dot*sc[i][t]);
                    m += s.scale*(s.sum*mn[i][t]);
                }
                acc[i][j] += dm[i].x*d - dm[i].y*m;
            }
        }
    }
    __shared__ float4 partial[4][8][32];
#pragma unroll
    for (int j=0; j<8; ++j) partial[warp][j][lane] = make_float4(acc[0][j],acc[1][j],acc[2][j],acc[3][j]);
    __syncthreads();
    // Distribute columns without reordering the four partial sums.
#pragma unroll
    for (int j=warp*2; j<warp*2+2; ++j) {
        float4 sum = partial[0][j][lane];
#pragma unroll
        for (int w=1; w<4; ++w) {
            sum.x += partial[w][j][lane].x;
            sum.y += partial[w][j][lane].y;
            sum.z += partial[w][j][lane].z;
            sum.w += partial[w][j][lane].w;
        }
        sum.x = warp_reduce_sum<32>(sum.x);
        sum.y = warp_reduce_sum<32>(sum.y);
        sum.z = warp_reduce_sum<32>(sum.z);
        sum.w = warp_reduce_sum<32>(sum.w);
        if (!lane) {
            output[j*rows+row] = sum.x;
            output[j*rows+row+1] = sum.y;
            output[j*rows+row+2] = sum.z;
            output[j*rows+row+3] = sum.w;
        }
    }
}
} // namespace q4_probe
