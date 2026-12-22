#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
typedef HANDLE th;
#else
#include <pthread.h>
typedef pthread_t th;
#endif
static uint64_t sm(uint64_t x){uint64_t z=x+0x9e3779b97f4a7c15ULL;z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;z=(z^(z>>27))*0x94d049bb133111ebULL;return z^(z>>31);}
typedef struct{int a,b;uint64_t x;} job;
static uint64_t ck(int c){uint64_t a=sm(c*2+1),b=sm(c*2+2),u,v;double x=.5+(c%17)*.125,y=1+(c%13)*.25;for(int r=0;r<256;r++){a+=0x9e3779b97f4a7c15ULL;b+=0x517cc1b727220a95ULL;a^=r;b^=r*3+1;x=x*1.0001220703125+.0078125;y=y*.9998779296875-.00390625;}memcpy(&u,&x,8);memcpy(&v,&y,8);return sm(a^b^u^v^c);}
#ifdef _WIN32
static DWORD WINAPI work(void*p){job*j=p;j->x=0;for(int c=j->a;c<j->b;c++)j->x^=ck(c);return 0;}
#else
static void*work(void*p){job*j=p;j->x=0;for(int c=j->a;c<j->b;c++)j->x^=ck(c);return 0;}
#endif
static double tm(void) {
#ifdef _WIN32
LARGE_INTEGER f,t; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t); return t.QuadPart*1000.0/f.QuadPart;
#else
struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return t.tv_sec*1000.0+t.tv_nsec/1e6;
#endif
}
static uint64_t run(int n){job j[4];th t[4];for(int k=0;k<4;k++){j[k]=(job){n*k/4,n*(k+1)/4,0};
#ifdef _WIN32
 t[k]=CreateThread(0,0,work,&j[k],0,0);
#else
 pthread_create(&t[k],0,work,&j[k]);
#endif
}uint64_t x=0;for(int k=0;k<4;k++){
#ifdef _WIN32
 WaitForSingleObject(t[k],INFINITE); CloseHandle(t[k]);
#else
 pthread_join(t[k],0);
#endif
 x^=j[k].x;}return x;}
int main(int ac,char**av){int w=ac>1?atoi(av[1]):1,r=ac>2?atoi(av[2]):3,n=ac>3?atoi(av[3]):128;uint64_t z=0;for(int i=0;i<w;i++)z=run(n);for(int i=0;i<r;i++){double t=tm();z=run(n);printf("RUN_MS=%.6f\n",tm()-t);}printf("CHECKSUM=%016llx\n",(unsigned long long)z);}