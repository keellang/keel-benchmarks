import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.invoke.MethodHandles;
import java.lang.invoke.VarHandle;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.locks.Condition;
import java.util.concurrent.locks.ReentrantLock;

public class Bench11AsyncHeavy {
    static final class LongChannel { final long[] a; int h,t,n; final ReentrantLock l=new ReentrantLock(); final Condition ne=l.newCondition(),nf=l.newCondition(); LongChannel(int c){a=new long[c];} void put(long v)throws InterruptedException{l.lock();try{while(n==a.length)nf.await();a[t]=v;t=(t+1)%a.length;n++;ne.signal();}finally{l.unlock();}} long take()throws InterruptedException{l.lock();try{while(n==0)ne.await();long v=a[h];h=(h+1)%a.length;n--;nf.signal();return v;}finally{l.unlock();}} }
    private static final VarHandle LONG_LE =
        MethodHandles.byteArrayViewVarHandle(long[].class, ByteOrder.LITTLE_ENDIAN);

    static long splitmix64(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static void readExact(InputStream in, byte[] buf) throws IOException {
        int off = 0;
        while (off < buf.length) {
            int n = in.read(buf, off, buf.length - off);
            if (n <= 0) throw new IOException("unexpected eof");
            off += n;
        }
    }

    static final class LongChan {
        private final long[] buf;
        private int head = 0;
        private int tail = 0;
        private int count = 0;
        private final ReentrantLock lock = new ReentrantLock();
        private final Condition notEmpty = lock.newCondition();

        LongChan(int cap) {
            this.buf = new long[Math.max(16, cap)];
        }

        void put(long v) {
            lock.lock();
            try {
                buf[tail] = v;
                if (++tail == buf.length) tail = 0;
                count++;
                notEmpty.signal();
            } finally {
                lock.unlock();
            }
        }

        long take() throws InterruptedException {
            lock.lock();
            try {
                while (count == 0) notEmpty.await();
                long v = buf[head];
                if (++head == buf.length) head = 0;
                count--;
                return v;
            } finally {
                lock.unlock();
            }
        }
    }

    static long runOnce(int numTasks) throws Exception {
        int sockTasks = Math.max(1, numTasks / 4);
        int timerTasks = numTasks - sockTasks;

        try (ServerSocket listener = new ServerSocket(0, Math.max(128, sockTasks), InetAddress.getLoopbackAddress());
             ExecutorService exec = Executors.newVirtualThreadPerTaskExecutor()) {
            int port = listener.getLocalPort();

            Future<?> srv = exec.submit(() -> {
                List<Future<?>> handlers = new ArrayList<>(sockTasks);
                try {
                    for (int i = 0; i < sockTasks; i++) {
                        Socket s = listener.accept();
                        handlers.add(exec.submit(() -> {
                            try (Socket conn = s) {
                                conn.setTcpNoDelay(true);
                                InputStream in = conn.getInputStream();
                                OutputStream out = conn.getOutputStream();
                                byte[] buf = new byte[32];
                                for (int r = 0; r < 4; r++) {
                                    readExact(in, buf);
                                    for (int w = 0; w < 4; w++) {
                                        long cur = (long) LONG_LE.get(buf, w * 8);
                                        LONG_LE.set(buf, w * 8, cur ^ 0xa5a5a5a5a5a5a5a5L);
                                    }
                                    out.write(buf);
                                }
                            } catch (Exception e) {
                                throw new RuntimeException(e);
                            }
                        }));
                    }
                    for (Future<?> h : handlers) h.get();
                } catch (Exception e) {
                    throw new RuntimeException(e);
                }
            });

            List<Future<Long>> clients = new ArrayList<>(sockTasks);
            for (int cid = 0; cid < sockTasks; cid++) {
                final int id = cid;
                clients.add(exec.submit(() -> {
                    try (Socket s = new Socket(InetAddress.getLoopbackAddress(), port)) {
                        s.setTcpNoDelay(true);
                        InputStream in = s.getInputStream();
                        OutputStream out = s.getOutputStream();
                        byte[] buf = new byte[32];
                        long acc = 0L;
                        for (int r = 0; r < 4; r++) {
                            for (int w = 0; w < 4; w++) {
                                long v = splitmix64(((long) id << 12) ^ ((long) r << 4) ^ w ^ 0x77L);
                                LONG_LE.set(buf, w * 8, v);
                            }
                            out.write(buf);
                            readExact(in, buf);
                            for (int w = 0; w < 4; w++) acc ^= (long) LONG_LE.get(buf, w * 8);
                        }
                        return acc;
                    }
                }));
            }

            LongChan ch = new LongChan(timerTasks + 8);
            for (int tid = 0; tid < timerTasks; tid++) {
                final int id = tid;
                exec.submit(() -> {
                    try {
                        if (id % 16 == 0) Thread.sleep(1);
                        else Thread.sleep(0);
                        ch.put(splitmix64((long) id * 131L + 0x55L));
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    }
                });
            }

            long timerXor = 0L;
            for (int i = 0; i < timerTasks; i++) timerXor ^= ch.take();

            long sockXor = 0L;
            for (Future<Long> f : clients) sockXor ^= f.get();
            srv.get();

            return sockXor ^ timerXor ^ splitmix64((long) numTasks * 7919L + 17L);
        }
    }

    public static void main(String[] args) throws Exception {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int numTasks = args.length > 2 ? Integer.parseInt(args[2]) : 64;

        long last = 0L;
        for (int w = 0; w < warmup; w++) last = runOnce(numTasks);
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            last = runOnce(numTasks);
            System.out.printf(Locale.US, "RUN_MS=%.6f%n", (System.nanoTime() - t0) / 1e6);
        }
        System.out.printf(Locale.US, "CHECKSUM=%016x%n", last);
    }
}
