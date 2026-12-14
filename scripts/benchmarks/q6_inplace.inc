// One CTA owns one complete tile. No cross-CTA reads or global scratch.
template<bool restore>
__global__ void transpose_tiles(unsigned short * data) {
    constexpr int words=64*105;
    __shared__ unsigned short tile[words];
    data+=blockIdx.x*words;
    for(int i=threadIdx.x;i<words;i+=blockDim.x) tile[i]=data[i];
    __syncthreads();
    for(int i=threadIdx.x;i<words;i+=blockDim.x) {
        const int b=i/105, j=i%105;
        const int dst=j<64 ? b*64+j :
                      j<96 ? 4096+b*32+j-64 :
                      j<104 ? 6144+b*8+j-96 : 6656+b;
        if(restore) data[i]=tile[dst];
        else data[dst]=tile[i];
    }
}

// Regenerate a bounded window. Keep half factors finite, positive and small.
static void pattern(unsigned char * buf,int first,int count) {
    unsigned x=0x92b64137u ^ unsigned(first);
    for(int b=0;b<count;b++) {
        for(int j=0;j<210;j++) {
            x^=x<<13; x^=x>>17; x^=x<<5;
            buf[j]=static_cast<unsigned char>(x);
        }
        buf[209]=0x18+(buf[209]&7);
        buf+=210;
    }
}

int main(int argc,char ** argv) {
    GGML_ASSERT(argc==2 && ggml_cuda_highest_compiled_arch(ggml_cuda_info().devices[0].cc)==610);
    ggml_backend_cuda_context ctx(0);
    auto st=ctx.stream();
    auto memory=[](){
        size_t free_bytes,capacity;
        CUDA_CHECK(cudaMemGetInfo(&free_bytes,&capacity));
        GGML_ASSERT(free_bytes>=(1ull<<30));
        return free_bytes;
    };
    int blocks=0,total=0,num=0;
    for(auto op:ops) if(op.type==14){
        GGML_ASSERT((op.cols==D || op.cols==3*D) && op.rows>0 && op.rows%4==0);
        blocks+=op.rows*(op.cols/256);
        total+=2*op.rows;
        ++num;
    }
    const size_t bytes=size_t(blocks)*210;
    GGML_ASSERT(num==33 && bytes==1839022080 && total==832512);
    auto y=device<float>(2*12288),out=device<float>(total);
    auto scratch=device<int>(2*12288);
    std::vector<float> host(2*12288);
    fill(host,2017);
    CUDA_CHECK(cudaMemcpy(y,host.data(),host.size()*4,cudaMemcpyHostToDevice));
    auto before=memory();
    GGML_ASSERT(before>=bytes+(1ull<<30));
    auto bank=device<char>(bytes);
    std::printf("bank %zu %zu %zu\n",bytes,before,memory());
    auto verify=[&](int mode){
        constexpr int window=4096;
        size_t compared=0;
        std::vector<unsigned char> src(window*210),got(window*210);
        for(int first=0;first<blocks;first+=window){
            int count=std::min(window,blocks-first);
            GGML_ASSERT(count%64==0);
            pattern(src.data(),first,count);
            if(!mode){
                // Pageable H2D may return after staging. Order the copy on
                // the nonblocking compute stream before reusing this window.
                CUDA_CHECK(cudaMemcpyAsync(bank+first*210,src.data(),count*210,cudaMemcpyHostToDevice,st));
                CUDA_CHECK(cudaStreamSynchronize(st));
                continue;
            }
            CUDA_CHECK(cudaMemcpy(got.data(),bank+first*210,count*210,cudaMemcpyDeviceToHost));
            if(mode==2) {
                GGML_ASSERT(!memcmp(src.data(),got.data(),count*210));
                compared+=count*210;
                continue;
            }
            for(int b=0;b<count;b+=64){
                const unsigned char * dst=got.data()+b*210;
                int offset=0;
                for(int len:{128,64,16,2}){
                    for(int k=0;k<64;k++,dst+=len) {
                        if(memcmp(src.data()+(b+k)*210+offset,dst,len))
                            std::fprintf(stderr,"mismatch block %d field %d\n",first+b+k,offset);
                        GGML_ASSERT(!memcmp(src.data()+(b+k)*210+offset,dst,len));
                        compared+=len;
                    }
                    offset+=len;
                }
            }
        }
        GGML_ASSERT(compared==(mode?bytes:0));
        std::printf("checked %d %zu %zu\n",mode,compared,memory());
        std::fflush(stdout);
    };
    verify(0);
    auto convert=[&](bool restore){
        auto begin=std::chrono::steady_clock::now();
        int offset=0;
        for(auto op:ops) if(op.type==14){
            int n=op.rows*(op.cols/256);
            GGML_ASSERT(n%64==0);
            auto ptr=reinterpret_cast<unsigned short *>(bank+offset*210);
            if(restore) transpose_tiles<true><<<n/64,256,0,st>>>(ptr);
            else transpose_tiles<false><<<n/64,256,0,st>>>(ptr);
            CUDA_CHECK(cudaGetLastError());
            offset+=n;
        }
        CUDA_CHECK(cudaStreamSynchronize(st));
        double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
        GGML_ASSERT(offset==blocks);
        std::printf("convert %d %.6f %zu\n",int(restore),ms,memory());
    };
    convert(false);
    verify(1);
    convert(true);
    verify(2);
    std::vector<float> ref;
    auto measure=[&](int arm){
        CUDA_CHECK(cudaMemsetAsync(out,255,total*4,st));
        CUDA_CHECK(cudaStreamSynchronize(st));
        auto begin=std::chrono::steady_clock::now();
        int offset=0,pos=0;
        for(auto op:ops) if(op.type==14){
            auto run=[&](auto k){
                constexpr int cols=decltype(k)::value;
                for(int low=0;low<op.rows;low+=32768){
                    int rows=std::min(32768,op.rows-low);
                    auto w=bank+offset*210;
                    if(arm==2){
                        quantize_row_q8_1_cuda(y,nullptr,scratch,GGML_TYPE_Q6_K,cols,cols,
                                              cols*2,cols*2,cols,2,1,1,st);
                        q6_probe::project<cols><<<rows/2,dim3(32,4),0,st>>>(
                            w,(const block_q8_1*)scratch,out+pos,rows);
                        CUDA_CHECK(cudaGetLastError());
                    } else if(arm==1)
                        run_graph<GGML_TYPE_Q6_K,2,cols>(ctx,w,y,scratch,out+pos,rows,st);
                    else for(int t=0;t<2;t++)
                        run_graph<GGML_TYPE_Q6_K,1,cols>(ctx,w,y+t*cols,scratch,out+pos+t*rows,rows,st);
                    offset+=rows*(cols/256);
                    pos+=2*rows;
                }
            };
            if(op.cols==D)run(std::integral_constant<int,D>{});
            else run(std::integral_constant<int,3*D>{});
        }
        CUDA_CHECK(cudaStreamSynchronize(st));
        double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
        GGML_ASSERT(offset==blocks && pos==total);
        auto result=readback(out,total);
        if(!arm){ref=result;write("serial.f32",result);}
        GGML_ASSERT(!memcmp(ref.data(),result.data(),total*4));
        std::printf("project %d %.6f %zu\n",arm,ms,memory());
        std::fflush(stdout);
    };
    measure(0);
    for(int round=0;round<9;round++){
        measure(1);
        convert(false);
        measure(2);
        measure(2);
        convert(true);
        measure(1);
    }
    verify(2);
    CUDA_CHECK(cudaFree(bank));
    std::printf("released %zu\n",memory());
}
