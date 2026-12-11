    auto screen=[&](auto width_tag,bool all){
        using Width=decltype(width_tag);
        constexpr int width=Width::value;
        const int key=all ? -width : width;
        const int count=all ? total/2*width : 163840*width+252416;
        std::vector<float> ref;
        auto measure=[&](bool candidate,int round,int slot){
            CUDA_CHECK(cudaMemsetAsync(out,255,count*4,st));
            CUDA_CHECK(cudaMemsetAsync(scratch,0,64*12288*sizeof(int),st));
            CUDA_CHECK(cudaStreamSynchronize(st));
            // Fallback cost includes synchronized restoration, but not logging.
            const auto begin=std::chrono::steady_clock::now();
            if(all && candidate){
                auto ptr=reinterpret_cast<unsigned short *>(bank+cut*210);
                transpose_tiles<true><<<tail/64,256,0,st>>>(ptr);
                CUDA_CHECK(cudaGetLastError());
                CUDA_CHECK(cudaStreamSynchronize(st));
            }
            const auto ready=std::chrono::steady_clock::now();
            int offset=0,pos=0;
            for(auto op:ops) if(op.type==14){
                auto run=[&](auto k){
                    constexpr int cols=decltype(k)::value;
                    for(int low=0;low<op.rows;low+=32768){
                        const int rows=std::min(32768,op.rows-low);
                        const char * w=bank+offset*210;
                        const bool cropped=!all && offset>=cut;
                        GGML_ASSERT(offset%64==0 && rows%64==0);
                        if(Width::value>1 && !cropped){
                            if constexpr(Width::value>1){
                                run_graph<GGML_TYPE_Q6_K,Width::value,cols,false>(
                                    ctx,w,y,scratch,out+pos,rows,st);
                            }
                            pos+=rows*Width::value;
                        } else {
                            const float * a=y+(Width::value-1)*cols;
                            if(candidate && cropped){
                                quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q6_K,
                                    cols,cols,cols,cols,cols,1,1,1,st);
                                q6_probe::project<cols><<<rows/2,dim3(32,4),0,st>>>(
                                    w,(const block_q8_1*)scratch,out+pos,rows);
                                CUDA_CHECK(cudaGetLastError());
                            } else {
                                run_single<GGML_TYPE_Q6_K,1,cols>(ctx,w,a,scratch,out+pos,rows,st);
                            }
                            pos+=rows;
                        }
                        offset+=rows*(cols/256);
                    }
                };
                if(op.cols==D)run(std::integral_constant<int,D>{});
                else run(std::integral_constant<int,3*D>{});
            }
            CUDA_CHECK(cudaStreamSynchronize(st));
            const auto end=std::chrono::steady_clock::now();
            GGML_ASSERT(offset==blocks && pos==count);
            auto result=readback(out,count);
            if(ref.empty()){
                GGML_ASSERT(!candidate);
                ref=result;
                write("original-"+std::to_string(key)+".f32",ref);
            }
            GGML_ASSERT(!memcmp(ref.data(),result.data(),count*4));
            if(round==8 && slot==2)write("candidate-"+std::to_string(key)+".f32",result);
            std::printf("case %d %d %d %d %.6f %.6f %zu\n",key,round,slot,int(candidate),
                std::chrono::duration<double,std::milli>(end-begin).count(),
                std::chrono::duration<double,std::milli>(end-ready).count(),memory());
            std::fflush(stdout);
        };
        for(int r=0;r<=8;r++){
            measure(false,r,0);
            convert(false);
            measure(true,r,1);
            if(all)convert(false);
            measure(true,r,2);
            if(!all)convert(true);
            measure(false,r,3);
        }
    };
    screen(std::integral_constant<int,1>{},false);
    for(bool all:{false,true}){
        screen(std::integral_constant<int,20>{},all);
        screen(std::integral_constant<int,64>{},all);
    }
    verify(2);
    CUDA_CHECK(cudaFree(bank));
    std::printf("released %zu\n",memory());
}
