// Synthetic paired Q6_K: preserve the 210 bytes but align the word streams.
namespace q6_probe {
static_assert(sizeof(block_q6_K)==210 && QI6_K==32 && QR6_K==2);
struct Planes {
    int2 * low;
    int2 * high;
    int8_t * scales;
    half * factors;
};

__global__ void split(const block_q6_K * src, Planes p) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    const int b=i/16, lane=i%16;
    const auto & w=src[b];
    p.low[i]=make_int2(get_int_b2(w.ql,2*lane),get_int_b2(w.ql,2*lane+1));
    if(lane<8)
        p.high[8*b+lane]=make_int2(get_int_b2(w.qh,2*lane),get_int_b2(w.qh,2*lane+1));
    p.scales[i]=w.scales[lane];
    if(!lane) p.factors[b]=w.d;
}

template<int K, bool aligned>
__global__ void project(const block_q6_K * weights, Planes p,
                        const block_q8_1 * x, float * out, int rows) {
    constexpr int blocks=K/256;
    const int row=blockIdx.x*2, lane=threadIdx.x, warp=threadIdx.y;
    const int q=lane%16, h=(q/8)*4+q%4, shift=(q/4%2)*2;
    const int scale=(q/8)*8+(q%8)/2, offset=(q/8)*4+q/4%2;
    float acc[2][2]={};
#pragma unroll 1
    for(int b=warp*2+lane/16;b<blocks;b+=8) {
        int u[2][4];
        float d8[2][2];
#pragma unroll
        for(int j=0;j<2;j++) {
#pragma unroll
            for(int k=0;k<2;k++) {
                const auto & a=x[j*(K/32)+b*8+offset+2*k];
                u[j][2*k]=get_int_b4(a.qs,2*(q%4));
                u[j][2*k+1]=get_int_b4(a.qs,2*(q%4)+1);
                d8[j][k]=__low2float(a.ds);
            }
        }
#pragma unroll
        for(int i=0;i<2;i++) {
            const int idx=(row+i)*blocks+b;
            const auto & w=weights[idx];
            const int2 l=aligned?p.low[16*idx+q]:
                make_int2(get_int_b2(w.ql,2*q),get_int_b2(w.ql,2*q+1));
            const int2 v=aligned?p.high[8*idx+h]:
                make_int2(get_int_b2(w.qh,2*h),get_int_b2(w.qh,2*h+1));
            const int lo[2]={l.x,l.y}, hi[2]={v.x>>shift,v.y>>shift};
            const int8_t * sc=(aligned?p.scales+16*idx:w.scales)+scale;
            const float d=__half2float(aligned?p.factors[idx]:w.d);
#pragma unroll
            for(int j=0;j<2;j++)
                acc[j][i]+=vec_dot_q6_K_q8_1_impl_mmvq(lo,hi,u[j],sc,d,d8[j]);
        }
    }
    __shared__ float partial[3][2][2][32];
    if(warp) {
#pragma unroll
        for(int j=0;j<2;j++)
            for(int i=0;i<2;i++) partial[warp-1][j][i][lane]=acc[j][i];
    }
    __syncthreads();
    if(warp) return;
#pragma unroll
    for(int j=0;j<2;j++) {
#pragma unroll
        for(int i=0;i<2;i++) {
#pragma unroll
            for(int k=0;k<3;k++) acc[j][i]+=partial[k][j][i][lane];
            const float sum=warp_reduce_sum<32>(acc[j][i]);
            if(!lane) out[j*rows+row+i]=sum;
        }
    }
}
} // namespace q6_probe
