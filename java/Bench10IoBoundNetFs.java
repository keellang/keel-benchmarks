import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public class Bench10IoBoundNetFs {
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

    static long runOnce(int conns, int reqs, int numFiles) throws Exception {
        long netXor = 0L;
        try (ServerSocket listener = new ServerSocket(0, Math.max(64, conns), InetAddress.getLoopbackAddress());
             ExecutorService exec = Executors.newVirtualThreadPerTaskExecutor()) {
            int port = listener.getLocalPort();

            Future<?> srv = exec.submit(() -> {
                List<Future<?>> handlers = new ArrayList<>(conns);
                try {
                    for (int i = 0; i < conns; i++) {
                        Socket s = listener.accept();
                        handlers.add(exec.submit(() -> {
                            try (Socket conn = s) {
                                conn.setTcpNoDelay(true);
                                InputStream in = conn.getInputStream();
                                OutputStream out = conn.getOutputStream();
                                byte[] buf = new byte[128];
                                for (int r = 0; r < reqs; r++) {
                                    readExact(in, buf);
                                    for (int w = 0; w < 16; w++) {
                                        putLe64(buf, w * 8, getLe64(buf, w * 8) ^ 0x5a5a5a5a5a5a5a5aL);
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

            List<Future<Long>> clients = new ArrayList<>(conns);
            for (int cid = 0; cid < conns; cid++) {
                final int id = cid;
                clients.add(exec.submit(() -> {
                    try (Socket s = new Socket(InetAddress.getLoopbackAddress(), port)) {
                        s.setTcpNoDelay(true);
                        InputStream in = s.getInputStream();
                        OutputStream out = s.getOutputStream();
                        byte[] buf = new byte[128];
                        long acc = 0L;
                        for (int r = 0; r < reqs; r++) {
                            for (int w = 0; w < 16; w++) {
                                putLe64(buf, w * 8, splitmix64(((long) id << 20) ^ ((long) r << 4) ^ w));
                            }
                            out.write(buf);
                            readExact(in, buf);
                            for (int w = 0; w < 16; w++) acc ^= getLe64(buf, w * 8);
                        }
                        return acc;
                    }
                }));
            }

            for (Future<Long> f : clients) netXor ^= f.get();
            srv.get();
        }

        Path dir = Paths.get(System.getProperty("java.io.tmpdir"), "keel_bench10_" + ProcessHandle.current().pid());
        Files.createDirectories(dir);
        byte[] page = new byte[4096];
        for (int f = 0; f < numFiles; f++) {
            for (int w = 0; w < 512; w++) {
                putLe64(page, w * 8, splitmix64(((long) f << 16) ^ w ^ 0x1234L));
            }
            Files.write(dir.resolve("f_" + f + ".bin"), page);
        }
        long fsXor = 0L;
        for (int f = 0; f < numFiles; f++) {
            Path p = dir.resolve("f_" + f + ".bin");
            byte[] raw = Files.readAllBytes(p);
            for (int w = 0; w < 512; w++) fsXor ^= splitmix64(getLe64(raw, w * 8));
            Files.delete(p);
        }
        try (var entries = Files.list(dir)) { entries.forEach(path -> { try { Files.deleteIfExists(path); } catch (IOException e) { throw new RuntimeException(e); } }); }
        Files.deleteIfExists(dir);

        return netXor ^ fsXor ^ splitmix64((long) conns * 1000003L + (long) reqs * 1009L + numFiles);
    }

    public static void main(String[] args) throws Exception {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int conns = args.length > 2 ? Integer.parseInt(args[2]) : 4;
        int reqs = args.length > 3 ? Integer.parseInt(args[3]) : 16;
        int files = args.length > 4 ? Integer.parseInt(args[4]) : 16;

        long last = 0L;
        for (int w = 0; w < warmup; w++) last = runOnce(conns, reqs, files);
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            last = runOnce(conns, reqs, files);
            System.out.printf(Locale.US, "RUN_MS=%.6f%n", (System.nanoTime() - t0) / 1e6);
        }
        System.out.printf(Locale.US, "CHECKSUM=%016x%n", last);
    }
}
