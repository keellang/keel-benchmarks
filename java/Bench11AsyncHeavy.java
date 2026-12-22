import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.LinkedBlockingQueue;

public class Bench11AsyncHeavy {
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

    static void putLe64(byte[] buf, int off, long v) {
        for (int i = 0; i < 8; i++) buf[off + i] = (byte) (v >>> (8 * i));
    }

    static long getLe64(byte[] buf, int off) {
        long v = 0L;
        for (int i = 0; i < 8; i++) v |= ((long) (buf[off + i] & 0xff)) << (8 * i);
        return v;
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
                                        putLe64(buf, w * 8, getLe64(buf, w * 8) ^ 0xa5a5a5a5a5a5a5a5L);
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
                                putLe64(buf, w * 8, v);
                            }
                            out.write(buf);
                            readExact(in, buf);
                            for (int w = 0; w < 4; w++) acc ^= getLe64(buf, w * 8);
                        }
                        return acc;
                    }
                }));
            }

            BlockingQueue<Long> ch = new LinkedBlockingQueue<>();
            for (int tid = 0; tid < timerTasks; tid++) {
                final int id = tid;
                exec.submit(() -> {
                    try {
                        if (id % 16 == 0) Thread.sleep(1);
                        else Thread.yield();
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
