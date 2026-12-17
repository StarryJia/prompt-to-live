// Calibrated pinhole view of a textured height field, with perspective-correct
// triangles and depth testing. Optional wind advects several 3D mist layers.
// All positions are in units of one sensor width. Positive Z goes away from camera.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <vector>
using namespace std;
using byte_t = unsigned char;
constexpr float F=1.72f, H=16.f/9.f;
int w,h,tw,th,n,seed;
float ratio, arc, push, px, py, mist, wind, density;
vector<byte_t> tex,depth;
float unit(float x){return clamp(x,0.f,1.f);}
float mixf(float a,float b,float f){return a+(b-a)*f;}
float smooth(float v){float x=unit(v);return x*x*(3-2*x);}
float sq(float a){return a*a;}
float hash3(int x,int y,int z){
    uint32_t v=uint32_t(x)*73856093u ^ uint32_t(y)*19349663u ^ uint32_t(z)*83492791u ^ uint32_t(seed);
    v^=v>>16;v*=0x7feb352d;v^=v>>15;v*=0x846ca68b;v^=v>>16;
    return float(v&0xffff)/65535.f;
}
float noise(float x,float y,float z){
    int a=floorf(x),b=floorf(y),c=floorf(z);
    x=smooth(x-a);y=smooth(y-b);z=smooth(z-c);
    auto row=[&](int j,int k){return mixf(hash3(a,j,k),hash3(a+1,j,k),x);};
    auto layer=[&](int k){return mixf(row(b,k),row(b+1,k),y);};
    return mixf(layer(c),layer(c+1),z);
}
float field(float x,float y,float z){
    float d=0,m=.55f;
    for(int i=0;i<5;i++){
        d+=m*noise(x,y,z);m*=.49f;
        float a=1.65f*x+1.22f*y+17.2f;
        y=-1.22f*x+1.65f*y-6.3f;x=a;z=z*1.86f+.9f;
    }
    return d;
}
struct V{float x,y,z,u,v;};
struct Hit{float iz=0,u=0,v=0;};
float relief(float u,float v){
    if(!depth.empty()){
        int ix=clamp(int(((u-.5f)/ratio+.5f)*tw),0,tw-1),iy=clamp(int(((v-.5f)/ratio+.5f)*th),0,th-1);
        return .30f*(.5f-depth[iy*tw+ix]/255.f);
    }
    if(px<0) return .05f-.12f*smooth((v-.4f)/.6f);
    float t=max(0.f,v-py);
    float dx=(u-px+.10f*t)/(.033f+.87f*t);
    float ridge=smooth(t/.16f)*(1.f-smooth(abs(dx)*.87f));
    return .078f-.223f*ridge-.13f*smooth((v-.64f)/.35f);
}
struct View{
    float cs,sn,r,t;
    View(int k){
        float a=float(k)/n;
        // Continuous at the midpoint. Ease the stop harder than the takeoff.
        t=.65f*smooth(a)+.35f*(1.f-sq(1.f-a));
        float alpha=arc*(t-1.f)*.0174532925f;
        cs=cosf(alpha);sn=sinf(alpha);
        r=F*(1+push*(1-t));
    }
    // Off-axis pinhole: swing round the subject and shift the lens to keep
    // its focal plane stable. The approved still is the exact calibrated end pose.
    V project(V v)const{
        float d=r*cs+v.z;
        float s=F/d;
        return {w*(.5f+s*(v.x*cs+v.z*sn)),w*(H*.5f+s*v.y*cs),1.f/d,v.u/d,v.v/d};
    }
};
void raster(vector<Hit>& buf,V a,V b,V c){
    int l=max(0,int(ceilf(min({a.x,b.x,c.x})-.5f)));
    int r=min(w-1,int(floorf(max({a.x,b.x,c.x})-.5f)));
    int t=max(0,int(ceilf(min({a.y,b.y,c.y})-.5f)));
    int d=min(h-1,int(floorf(max({a.y,b.y,c.y})-.5f)));
    if(r<l||d<t)return;
    float ax=b.x-a.x,ay=b.y-a.y,bx=c.x-a.x,by=c.y-a.y;
    float det=ax*by-bx*ay;
    if(abs(det)<1e-8f)return;
    for(int j=t;j<=d;j++)for(int i=l;i<=r;i++){
        float x=i+.5f-a.x,y=j+.5f-a.y;
        float m=(x*by-y*bx)/det,f=(y*ax-x*ay)/det,g=1-m-f;
        if(min({m,f,g})<-.0003f)continue;
        float iz=a.z*g+b.z*m+c.z*f;
        auto &p=buf[j*w+i];
        if(iz>p.iz)p={iz,(a.u*g+b.u*m+c.u*f)/iz,(a.v*g+b.v*m+c.v*f)/iz};
    }
}
struct Fog {float a=0,b=0;};
Fog cloud(float x,float y,float limit,const View& cam){
    Fog blend;
    if(mist<=0 || abs(y*F/H+.5f-mist)>.21f)return blend;
    float kx=(x-cam.sn)/cam.cs;
    for(int j=0;j<7;j++){
        float z=-.24f+.055f*j;
        float dist=z+cam.r*cam.cs;
        float visible=smooth((limit-dist)/.035f);
        if(visible==0)break;
        float wx=cam.r*cam.sn+dist*kx, wy=dist*y/cam.cs;
        float center=px<0?.0f:px-.5f;
        float lift=expf(-sq((wx-center+.09f)/.25f));
        float dz=(j-3)*.3333f;
        float yc=(mist-.5f)*H+.027f*sinf(8*wx+dz)-.058f*lift;
        float q=(wy-yc)/(.078f+.027f*lift);
        if(abs(q)>2.2f)continue;
        // Moisture field moves in world space. The ridge controls condensation.
        float adv=wind*cam.t*(1+.12f*dz+.19f*q);
        float sx=(wx-adv)*5.6f,sy=(wy-yc+.04f*dz)*13.f;
        float a=field(sx+.46f*sinf(sy+dz),sy+.25f*cosf(sx*.9f),dz+cam.t*.59f);
        float opacity=.24f*density*(1-smooth((cam.t-.5f)/.5f))*smooth((a-.37f+.047f*lift-.117f*q*q-.12f*dz*dz)*3.2f);
        float inc=(1-blend.a)*visible*unit(opacity);
        blend.a+=inc;blend.b+=inc*clamp(.91f-.09f*q-.08f*dz,.69f,1.f);
    }
    return blend;
}
float cubic(float a,float b,float c,float d,float x){
    return b+.5f*x*(c-a+x*(2*a-5*b+4*c-d+x*(3*(b-c)+d-a)));
}
float channel(float x,float y,int k){
    int i=int(x),j=int(y);
    auto row=[&](int dy){
        auto off=&tex[(clamp(j+dy,0,th-1)*tw)*3+k];
        auto val=[&](int dx){return float(off[clamp(i+dx,0,tw-1)*3]);};
        return cubic(val(-1),val(0),val(1),val(2),x-i);
    };
    return cubic(row(-1),row(0),row(1),row(2),y-j);
}
int main(int argc,char**argv){
    if(argc!=13)return 2;
    w=atoi(argv[1]);h=w*16/9;n=atoi(argv[2]);arc=atof(argv[3]);push=atof(argv[4]);
    px=atof(argv[5]);py=atof(argv[6]);mist=atof(argv[7]);wind=atof(argv[8]);
    density=atof(argv[9]);seed=atoi(argv[10]);
    ratio=atof(argv[12]);tw=atoi(argv[11]);th=tw*16/9;tex.resize(tw*th*3);
    if(!ifstream("source.rgb",ios::binary).read((char*)tex.data(),tex.size()))return 3;
    ifstream in("depth.gray",ios::binary);
    if(in){depth.resize(tw*th); if(!in.read((char*)depth.data(),depth.size()))return 4;}
    int nx=tw/4+1,ny=th/4+1;
    vector<V> mesh(nx*ny),proj(nx*ny);
    for(int j=0;j<ny;j++)for(int i=0;i<nx;i++){
        float a=float(i)/(nx-1),b=float(j)/(ny-1);
        float u=.5f+(a-.5f)*ratio,v=.5f+(b-.5f)*ratio;
        float z=relief(u,v)*smooth(min({a,b,1-a,1-b})/.115f);
        mesh[j*nx+i]={(u-.5f)*(1+z/F),(v-.5f)*H*(1+z/F),z,a*tw-.5f,b*th-.5f};
    }
    vector<Hit> buf(w*h);
    vector<byte_t> out(w*h*3);
    for(int k=0;k<=n;k++){
        View cam(k);
        fill(buf.begin(),buf.end(),Hit{});
        for(size_t a=0;a<mesh.size();a++)proj[a]=cam.project(mesh[a]);
        for(int j=1;j<ny;j++)for(int i=1;i<nx;i++){
            int q=j*nx+i;
            raster(buf,proj[q-nx-1],proj[q-nx],proj[q]);
            raster(buf,proj[q-nx-1],proj[q],proj[q-1]);
        }
        int gaps=0;
        #pragma omp parallel for schedule(static) num_threads(5) reduction(+:gaps)
        for(int j=0;j<h;j++)for(int i=0;i<w;i++){
            auto p=buf[j*w+i];
            if(p.iz<=0){++gaps;continue;}
            float x=((i+.5f)/w-.5f)/F,y=((j+.5f)/h-.5f)*H/F;
            auto fog=cloud(x,y,1/p.iz,cam);
            for(int c=0;c<3;c++){
                float color=channel(max(0.f,p.u),max(0.f,p.v),c);
                out[3*(j*w+i)+c]=clamp(.5f+(1-fog.a)*color+fog.b*(236+9*c),0.f,255.f);
            }
        }
        if(gaps){fprintf(stderr,"Geometry left %d unfilled pixels. Reduce push or increase source margin.\n",gaps);return 6;}
        if(fwrite(out.data(),1,out.size(),stdout)!=out.size())return 7;
    }
}
