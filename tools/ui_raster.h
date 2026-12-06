// C++17; ROS v146 UI fixture; Dear ImGui 1.85 software preview.
static void SavePpm(const char* path) {
    const int width=static_cast<int>(ImGui::GetIO().DisplaySize.x), height=static_cast<int>(ImGui::GetIO().DisplaySize.y);
    std::vector<unsigned char> pixels(width*height*3);
    for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
        const size_t i=(y*width+x)*3;
        const int grid=(x%64==0 || y%64==0) ? 5:0;
        pixels[i]=16+grid; pixels[i+1]=24+grid; pixels[i+2]=34+grid;
    }
    unsigned char* atlas=nullptr; int atlasW=0,atlasH=0;
    ImGui::GetIO().Fonts->GetTexDataAsRGBA32(&atlas,&atlasW,&atlasH);
    const auto* data=ImGui::GetDrawData();
    for (int n=0;n<data->CmdListsCount;++n) {
        const auto* list=data->CmdLists[n];
        for (const auto& cmd:list->CmdBuffer) {
            if (cmd.UserCallback) continue;
            for (unsigned int i=0;i+2<cmd.ElemCount;i+=3) {
                const ImDrawVert& a=list->VtxBuffer[list->IdxBuffer[cmd.IdxOffset+i]+cmd.VtxOffset];
                const ImDrawVert& b=list->VtxBuffer[list->IdxBuffer[cmd.IdxOffset+i+1]+cmd.VtxOffset];
                const ImDrawVert& c=list->VtxBuffer[list->IdxBuffer[cmd.IdxOffset+i+2]+cmd.VtxOffset];
                const float den=(b.pos.y-c.pos.y)*(a.pos.x-c.pos.x)+(c.pos.x-b.pos.x)*(a.pos.y-c.pos.y);
                if (std::fabs(den)<1e-6f) continue;
                const int x0=std::max(0,static_cast<int>(std::floor(std::max(cmd.ClipRect.x,std::min({a.pos.x,b.pos.x,c.pos.x})))));
                const int x1=std::min(width-1,static_cast<int>(std::ceil(std::min(cmd.ClipRect.z,std::max({a.pos.x,b.pos.x,c.pos.x})))));
                const int y0=std::max(0,static_cast<int>(std::floor(std::max(cmd.ClipRect.y,std::min({a.pos.y,b.pos.y,c.pos.y})))));
                const int y1=std::min(height-1,static_cast<int>(std::ceil(std::min(cmd.ClipRect.w,std::max({a.pos.y,b.pos.y,c.pos.y})))));
                for (int y=y0;y<=y1;++y) for (int x=x0;x<=x1;++x) {
                    const float px=x+0.5f,py=y+0.5f;
                    const float wa=((b.pos.y-c.pos.y)*(px-c.pos.x)+(c.pos.x-b.pos.x)*(py-c.pos.y))/den;
                    const float wb=((c.pos.y-a.pos.y)*(px-c.pos.x)+(a.pos.x-c.pos.x)*(py-c.pos.y))/den;
                    const float wc=1.0f-wa-wb;
                    if (wa<0||wb<0||wc<0) continue;
                    const float u=wa*a.uv.x+wb*b.uv.x+wc*c.uv.x;
                    const float v=wa*a.uv.y+wb*b.uv.y+wc*c.uv.y;
                    const int tx=std::clamp(static_cast<int>(u*atlasW),0,atlasW-1),ty=std::clamp(static_cast<int>(v*atlasH),0,atlasH-1);
                    const auto channel=[&](int shift){return wa*((a.col>>shift)&255)+wb*((b.col>>shift)&255)+wc*((c.col>>shift)&255);};
                    const float alpha=channel(IM_COL32_A_SHIFT)/255.0f*atlas[(ty*atlasW+tx)*4+3]/255.0f;
                    const size_t p=(y*width+x)*3;
                    const int shifts[]={IM_COL32_R_SHIFT,IM_COL32_G_SHIFT,IM_COL32_B_SHIFT};
                    for (int k=0;k<3;++k) pixels[p+k]=static_cast<unsigned char>(pixels[p+k]*(1-alpha)+channel(shifts[k])*alpha);
                }
            }
        }
    }
    std::ofstream image(path,std::ios::binary); image<<"P6\n"<<width<<" "<<height<<"\n255\n";
    image.write(reinterpret_cast<const char*>(pixels.data()),pixels.size());
}
