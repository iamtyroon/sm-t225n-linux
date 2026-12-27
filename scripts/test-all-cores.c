// Checks all-cores.c: draws the same random things with and without it, from two threads at once, and compares.
// gcc -O2 -shared -fPIC -nostdlib -U_FORTIFY_SOURCE -fno-stack-protector -o all-cores.so ../pmos/postmarketos-ui-tablet/all-cores.c
// gcc -O2 -o test-all-cores test-all-cores.c $(pkg-config --cflags --libs pixman-1) && LD_PRELOAD=$PWD/all-cores.so ./test-all-cores
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <pixman.h>
typedef void comp(pixman_op_t,pixman_image_t*,pixman_image_t*,pixman_image_t*,int32_t,int32_t,int32_t,int32_t,int32_t,int32_t,int32_t,int32_t);
static comp*real; static int bad,rounds;
static void*run(void*seedp){unsigned s=(long)seedp;
#define R(n) (rand_r(&s)%(n))
for(int k=0;k<rounds;k++){int w=200+R(1200),h=60+R(1300),sw=100+R(1300),sh=100+R(1300);
uint32_t*src=malloc(sw*sh*4),*a=malloc(w*h*4),*b=malloc(w*h*4);uint8_t*m=malloc((w+3&~3)*h);
for(int i=0;i<sw*sh;i++)src[i]=(uint32_t)rand_r(&s)*2654435761u;for(int i=0;i<w*h;i++)a[i]=b[i]=i*2654435761u;for(int i=0;i<(w+3&~3)*h;i++)m[i]=i*7;
pixman_format_code_t f[]={PIXMAN_a8r8g8b8,PIXMAN_x8r8g8b8,PIXMAN_a8b8g8r8};
pixman_format_code_t df=f[R(3)];pixman_image_t*A=pixman_image_create_bits(df,w,h,a,w*4),*B=pixman_image_create_bits(df,w,h,b,w*4),*S,*M=0;
int kind=R(6);if(kind==0){pixman_color_t c={R(65536),R(65536),R(65536),R(65536)};S=pixman_image_create_solid_fill(&c);}
else if(kind==1){pixman_point_fixed_t p={0,0},q={0,65536*h};pixman_gradient_stop_t g[]={{0,{65535,0,0,40000}},{65536,{0,65535,0,65535}}};S=pixman_image_create_linear_gradient(&p,&q,g,2);}
else{S=pixman_image_create_bits(f[R(3)],sw,sh,src,sw*4);if(kind>2){pixman_transform_t t;pixman_transform_init_scale(&t,pixman_double_to_fixed(.2+R(100)/50.),pixman_double_to_fixed(.2+R(100)/50.));if(kind==4){pixman_transform_rotate(&t,0,0,65536);pixman_transform_translate(&t,0,pixman_int_to_fixed(sw),0);}pixman_image_set_transform(S,&t);pixman_image_set_filter(S,R(2)?PIXMAN_FILTER_BILINEAR:PIXMAN_FILTER_NEAREST,0,0);pixman_image_set_repeat(S,R(4));}}
if(R(3)==0)M=pixman_image_create_bits(PIXMAN_a8,w,h,(uint32_t*)m,w+3&~3);
if(R(3)==0){pixman_region32_t r;pixman_region32_init_rect(&r,R(100),R(100),w/2,h/2);pixman_region32_union_rect(&r,&r,w/2,h/3,w/3,h/3);pixman_image_set_clip_region32(A,&r);pixman_image_set_clip_region32(B,&r);pixman_region32_fini(&r);}
int op=R(2)?PIXMAN_OP_OVER:R(2)?PIXMAN_OP_SRC:PIXMAN_OP_ADD,sx=R(40)-20,sy=R(40)-20,mx=R(9),my=R(9),dx=R(60)-30,dy=R(60)-30,cw=w+R(60)-30,ch=h+R(60)-30;
pixman_image_composite32(op,S,M,A,sx,sy,mx,my,dx,dy,cw,ch);real(op,S,M,B,sx,sy,mx,my,dx,dy,cw,ch);
if(memcmp(a,b,w*h*4)){int i=0;while(a[i]==b[i])i++;__sync_fetch_and_add(&bad,1);printf("differs: kind %d op %d mask %d at row %d of %d\n",kind,op,!!M,i/w,h);}
{int W=600+R(900),H=600+R(900);pixman_image_t*T1=pixman_image_create_bits(PIXMAN_a8r8g8b8,W,H,NULL,0);uint32_t*q=pixman_image_get_data(T1);int st=pixman_image_get_stride(T1)/4;for(int y=0;y<H;y+=7)for(int x=0;x<W;x++)if(q[y*st+x]){__sync_fetch_and_add(&bad,1);puts("reused memory is not empty");y=H;break;}for(int y=0;y<H;y++)memset(q+y*st,0xab,W*4);pixman_image_unref(T1);}
pixman_image_unref(S);pixman_image_unref(A);pixman_image_unref(B);if(M)pixman_image_unref(M);free(src);free(a);free(b);free(m);}return 0;}
int main(int c,char**v){rounds=c>1?atoi(v[1]):150;void*l=dlopen("libpixman-1.so.0",RTLD_NOW);real=(comp*)dlsym(l,"pixman_image_composite32");printf("taken over: %d\n",(void*)real!=(void*)pixman_image_composite32);
pthread_t t;pthread_create(&t,0,run,(void*)7);run((void*)3);pthread_join(t,0);printf("%d different\n",bad);return bad>0;}
