typedef unsigned long size_t; typedef unsigned int u;
int printf(const char*,...); void*dlopen(const char*,int); void*dlsym(void*,const char*); char*dlerror(void); int clock_gettime(int,void*); void*malloc(size_t); int setvbuf(void*,char*,int,size_t); int fflush(void*); void _exit(int);
static double now(void){long t[2];clock_gettime(1,t);return t[0]*1e3+t[1]/1e6;}
#define F(r,n,...) r(*n)(__VA_ARGS__)=dlsym(G,#n); if(!n)n=(void*)eglGetProcAddress(#n); if(!n)printf("no %s\n",#n);
#ifdef ANDROID_
#define EGLLIB "libEGL.so"
#define GLLIB "libGLESv2.so"
#else
#define EGLLIB "libEGL.so.1"
#define GLLIB "libGLESv2.so.2"
#endif
static const char*V="attribute vec2 p;varying vec2 c;void main(){c=p;gl_Position=vec4(p,0.,1.);}";
static const char*P="precision highp float;varying vec2 c;uniform float t;void main(){vec2 z=c*1.4;float n=0.;for(int i=0;i<24;i++){z=vec2(z.x*z.x-z.y*z.y,2.*z.x*z.y)+vec2(.35+t*.001,.35);n+=exp(-dot(z,z));}gl_FragColor=vec4(.5+.5*sin(n),.5+.5*cos(n*.7),n*.05,1.);}";
int main(int c,char**v){void*E=dlopen(EGLLIB,2),*G=dlopen(GLLIB,2);if(!E||!G){printf("%s\n",dlerror());return 1;}
 void*(*eglGetProcAddress)(const char*)=dlsym(E,"eglGetProcAddress");
#define EF(r,n,...) r(*n)(__VA_ARGS__)=dlsym(E,#n);
 EF(void*,eglGetDisplay,void*)EF(u,eglInitialize,void*,int*,int*)EF(u,eglBindAPI,u)EF(u,eglChooseConfig,void*,const int*,void**,int,int*)EF(void*,eglCreateContext,void*,void*,void*,const int*)EF(void*,eglCreatePbufferSurface,void*,void*,const int*)EF(u,eglMakeCurrent,void*,void*,void*,void*)EF(int,eglGetError,void)
 void*d=eglGetDisplay(0);int a,b;if(!eglInitialize(d,&a,&b)){printf("init %x\n",eglGetError());return 1;}eglBindAPI(0x30A0);
 int ca[]={0x3033,1,0x3040,4,0x3024,8,0x3023,8,0x3022,8,0x3038},n=0;void*cf;eglChooseConfig(d,ca,&cf,1,&n);int xa[]={0x3098,2,0x3038};void*x=eglCreateContext(d,cf,0,xa);int pa[]={0x3057,800,0x3056,1340,0x3038};void*s=eglCreatePbufferSurface(d,cf,pa);if(!eglMakeCurrent(d,s,s,x)){printf("current %x\n",eglGetError());return 1;}
 F(const unsigned char*,glGetString,u)F(u,glCreateShader,u)F(void,glShaderSource,u,int,const char**,const int*)F(void,glCompileShader,u)F(void,glGetShaderiv,u,u,int*)F(void,glGetShaderInfoLog,u,int,int*,char*)F(u,glCreateProgram,void)F(void,glAttachShader,u,u)F(void,glLinkProgram,u)F(void,glUseProgram,u)F(void,glVertexAttribPointer,u,int,u,int,int,const void*)F(void,glEnableVertexAttribArray,u)F(void,glDrawArrays,u,int,int)F(void,glReadPixels,int,int,int,int,u,u,void*)F(void,glFinish,void)F(u,glGetError,void)F(int,glGetUniformLocation,u,const char*)F(void,glUniform1f,int,float)F(void,glBindAttribLocation,u,u,const char*)F(void,glViewport,int,int,int,int)
 printf("%s | %s\n",glGetString(0x1F01),glGetString(0x1F02));u g=glCreateProgram();for(int i=0;i<2;i++){u h=glCreateShader(i?0x8B30:0x8B31);glShaderSource(h,1,i?&P:&V,0);glCompileShader(h);int ok;glGetShaderiv(h,0x8B81,&ok);if(!ok){char l[500];glGetShaderInfoLog(h,500,0,l);printf("%s\n",l);}glAttachShader(g,h);}
 glBindAttribLocation(g,0,"p");glLinkProgram(g);glUseProgram(g);static const float q[]={-1,-1,3,-1,-1,3};glVertexAttribPointer(0,2,0x1406,0,0,q);glEnableVertexAttribArray(0);int t=glGetUniformLocation(g,"t");glViewport(0,0,800,1340);
 u px[3]={0};int f=0;double b0;for(int i=0;i<3;i++){glUniform1f(t,0);glDrawArrays(4,0,3);glReadPixels(100+200*i,600,1,1,0x1908,0x1401,px+i);}
 b0=now();while(now()-b0<2500){glUniform1f(t,f++%50);glDrawArrays(4,0,3);glReadPixels(5,5,1,1,0x1908,0x1401,&n);}
 printf("pixels %08x %08x %08x error %x\n%d full screens a second, %d.%d ms each\n",px[0],px[1],px[2],glGetError(),(int)(f*1000/(now()-b0)),(int)((now()-b0)/f),(int)((now()-b0)*10/f)%10);fflush(0);_exit(0);}
#ifdef ANDROID_
extern void __libc_init(void*,void(*)(void),int(*)(int,char**,char**),void*);
__asm__(".globl _start\n_start: mov x0,sp\n b start_c\n");static void*none[4];void start_c(void*raw){static struct{void*a,*b,*c;}st={none,none,none};__libc_init(raw,0,main,&st);}
#endif
