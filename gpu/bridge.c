typedef unsigned int u;
// Samsung's PowerVR library (January 2025) creates render targets with an old call that this kernel refuses since a security
// fix: it took bare addresses. The new call takes the handle of the memory instead. The library already gets such handles,
// so this remembers them and passes the call on in its new form. It sits between the library and the kernel's ioctl.
long syscall(long,...);
#pragma pack(push,1)
struct cmd{u bridge,call;unsigned char*in,*out;u in_size,out_size;};
struct alloc_in{unsigned long size,chunk;u physical,virtual_;const u*table;u page_bits,flags,name_size;const char*name;u pid,dump;};
struct map_in{unsigned long heap,range,memory;};
struct reserve_in{unsigned long heap,address,size,flags;}; struct handle_out{unsigned long handle;u error;};
#pragma pack(pop)
static struct{unsigned long handle,address,size,flags,heap;}ranges[4096]; static int range_count,range_lock;
static void lock(void){while(__atomic_exchange_n(&range_lock,1,__ATOMIC_ACQUIRE));} static void unlock(void){__atomic_store_n(&range_lock,0,__ATOMIC_RELEASE);}
static int bridge(int fd,int req,void*a){return syscall(29,fd,req,a);}
static u memory_call(int fd,int req,u call,void*in,u in_size,void*out,u out_size){struct cmd c={6,call,in,out,in_size,out_size};*(u*)((char*)out+out_size-4)=~0u;return bridge(fd,req,&c)?~0u:*(u*)((char*)out+out_size-4);}
// puts memory that only the chip's page manager may touch in the place of what is mapped at this range
static u protect(int fd,int req,unsigned long heap,unsigned long range,unsigned long size){
 u none=0,done,e;struct handle_out memory;struct alloc_in a={size,size,1,1,&none,12,0x4000903,6,"MList",0,0};struct map_in m={heap,range,0};
 if(e=memory_call(fd,req,9,&a,sizeof a,&memory,sizeof memory))return e|0x10000;
 e=memory_call(fd,req,45,&range,8,&done,4);if(!e){m.memory=memory.handle;e=memory_call(fd,req,44,&m,sizeof m,&done,4);if(e)e|=0x30000;}else e|=0x20000;
 memory_call(fd,req,7,&memory.handle,8,&done,4);return e;}
__attribute__((visibility("default"))) int ioctl(int fd,int req,void*a,...){
 struct cmd*c=a; int mine=((req>>8)&0xff)=='d'&&((req>>16)&0x3fff)==sizeof*c;
 if(mine&&c->bridge==130&&c->call==0&&c->in_size==166){
  unsigned char in[158]; unsigned long first=*(unsigned long*)(c->in+8),second=*(unsigned long*)(c->in+16),h=0,size=0,flags=0,start=0,heap=0;
  lock();for(int i=0;i<range_count;i++)if(ranges[i].handle&&ranges[i].address<=first&&first<ranges[i].address+ranges[i].size){h=ranges[i].handle;size=ranges[i].size;flags=ranges[i].flags;heap=ranges[i].heap;start=ranges[i].address;}unlock();
  if(h){u e=protect(fd,req,heap,h,size);
   for(int i=0;i<158;i++)in[i]=i<8?c->in[i]:c->in[i+8];*(unsigned long*)(in+8)=h;struct cmd n=*c;n.call=17;n.in=in;n.in_size=158;int r=bridge(fd,req,&n);
   return r;}
 }
 int r=bridge(fd,req,a);
 if(mine&&!r&&c->bridge==6){
  if(c->call==42&&!((struct handle_out*)c->out)->error){struct reserve_in*q=(void*)c->in;lock();int i=0;while(i<range_count&&ranges[i].handle)i++;if(i<4096){ranges[i].handle=((struct handle_out*)c->out)->handle;ranges[i].address=q->address;ranges[i].size=q->size;ranges[i].flags=q->flags;ranges[i].heap=q->heap;if(i==range_count)range_count++;}unlock();}
  if(c->call==43){lock();for(int i=0;i<range_count;i++)if(ranges[i].handle==*(unsigned long*)c->in)ranges[i].handle=0;unlock();}
 }
 return r;}
