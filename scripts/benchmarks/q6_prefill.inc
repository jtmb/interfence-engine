    auto screen=[&](auto width_tag){
        using Width=decltype(width_tag);
        constexpr int width=Width::value;
        const int count=total/2*width;
        std::vector<float> ref;
        auto measure=[&](auto layout,int round,int slot){
            using Layout=decltype(layout);
            constexpr bool planar=Layout::value;
            CUDA_CHECK(cudaMemsetAsync(out,255,count*4,st));
            CUDA_CHECK(cudaMemsetAsync(scratch,0,64*12288*sizeof(int),st));
            CUDA_CHECK(cudaStreamSynchronize(st));
            auto begin=std::chrono::steady_clock::now();
            int offset=0,pos=0;
            for(auto op:ops) if(op.type==14){
                auto run=[&](auto k){
                    constexpr int cols=decltype(k)::value;
                    for(int low=0;low<op.rows;low+=32768){
                        int rows=std::min(32768,op.rows-low);
                        GGML_ASSERT(offset%64==0 && rows%64==0);
                        run_graph<GGML_TYPE_Q6_K,Width::value,cols,Layout::value>(
                            ctx,bank+offset*210,y,scratch,out+pos,rows,st);
                        offset+=rows*(cols/256);
                        pos+=rows*width;
                    }
                };
                if(op.cols==D)run(std::integral_constant<int,D>{});
                else run(std::integral_constant<int,3*D>{});
            }
            CUDA_CHECK(cudaStreamSynchronize(st));
            double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
            GGML_ASSERT(offset==blocks && pos==count);
            auto result=readback(out,count);
            if(ref.empty()){
                GGML_ASSERT(!planar);
                ref=result;
                write("original-"+std::to_string(width)+".f32",ref);
            }
            GGML_ASSERT(!memcmp(ref.data(),result.data(),count*4));
            if(round==8 && slot==2)write("tiled-"+std::to_string(width)+".f32",result);
            std::printf("prefill %d %d %d %d %.6f %zu\n",width,round,slot,int(planar),ms,memory());
            std::fflush(stdout);
        };
        for(int r=0;r<=8;r++){
            measure(std::false_type{},r,0);
            convert(false);
            measure(std::true_type{},r,1);
            measure(std::true_type{},r,2);
            convert(true);
            measure(std::false_type{},r,3);
        }
    };
    screen(std::integral_constant<int,20>{});
    screen(std::integral_constant<int,64>{});
    verify(2);
    CUDA_CHECK(cudaFree(bank));
    std::printf("released %zu\n",memory());
}
