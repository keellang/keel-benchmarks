package main
import("fmt";"os";"strconv";"sync";"sync/atomic";"time")
func sm(x uint64)uint64{z:=x+0x9e3779b97f4a7c15;z=(z^(z>>30))*0xbf58476d1ce4e5b9;z=(z^(z>>27))*0x94d049bb133111eb;return z^(z>>31)}
func run(m uint64)uint64{ch:=make(chan uint64,256);var p,c sync.WaitGroup;var ops,wave atomic.Uint64;var mu sync.Mutex;var ax,ac uint64
for id:=0;id<4;id++{p.Add(1);go func(id int){defer p.Done();for i:=uint64(0);i<m;i++{ch<-sm(uint64(id)*1000000+i)}}(id)}
for i:=0;i<4;i++{c.Add(1);go func(){defer c.Done();var bx,bc uint64;for v:=range ch{ops.Add(1);bx^=v;bc++;if bc==4{mu.Lock();ax^=bx;ac+=bc;mu.Unlock();bx=0;bc=0}};if bc>0{mu.Lock();ax^=bx;ac+=bc;mu.Unlock()}}()}
p.Wait();close(ch);c.Wait();waves:=m/250;if waves<8{waves=8};var wx uint64
for w:=uint64(0);w<waves;w++{var wg sync.WaitGroup;vals:=make(chan uint64,4);for t:=uint64(0);t<4;t++{wg.Add(1);go func(t uint64){defer wg.Done();for j:=0;j<16;j++{wave.Add(1)};vals<-sm(w*17+t)}(t)};wg.Wait();close(vals);for v:=range vals{wx^=v}}
return ax^wx^sm(ops.Load())^sm(ac*31+wave.Load())}
func main(){arg:=func(i int,d uint64)uint64{if len(os.Args)>i{v,e:=strconv.ParseUint(os.Args[i],10,64);if e==nil{return v}};return d};w,r,m:=arg(1,1),arg(2,3),arg(3,1000);for i:=uint64(0);i<w;i++{run(m)};var z uint64;for i:=uint64(0);i<r;i++{t:=time.Now();z=run(m);fmt.Printf("RUN_MS=%.6f\n",float64(time.Since(t).Nanoseconds())/1e6)};fmt.Printf("CHECKSUM=%016x\n",z)}