import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;

public class Bench14AsyncPipeline {
    static long sm64(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static final class Chan<T> {
        private final ArrayDeque<T> q = new ArrayDeque<>();
        private boolean closed;
        synchronized void send(T v) {
            q.addLast(v);
            notify();
        }
        synchronized T recv() throws InterruptedException {
            while (q.isEmpty() && !closed) wait();
            return q.isEmpty() ? null : q.removeFirst();
        }
        synchronized void close() {
            closed = true;
            notifyAll();
        }
    }

    static long pipelinePhase(int numProds, int numCons, int totalMsgs, int window, boolean slowCons) throws Exception {
        Chan<Long> ch = new Chan<>();
        Chan<Byte> credits = new Chan<>();
        for (int i = 0; i < window; i++) credits.send((byte) 1);
        AtomicLong doneProds = new AtomicLong();
        AtomicLong recvCnt = new AtomicLong();
        Object sumMu = new Object();
        long[] sums = new long[2];

        List<Thread> prods = new ArrayList<>(numProds);
        for (int p = 0; p < numProds; p++) {
            final int pid = p;
            Thread t = Thread.ofVirtual().start(() -> {
                try {
                    for (int idx = pid; idx < totalMsgs; idx += numProds) {
                        if (credits.recv() == null) break;
                        ch.send(sm64(idx * 17L + 1L));
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                } finally {
                    if (doneProds.incrementAndGet() == numProds) ch.close();
                }
            });
            prods.add(t);
        }

        List<Thread> cons = new ArrayList<>(numCons);
        for (int c = 0; c < numCons; c++) {
            final int cid = c;
            Thread t = Thread.ofVirtual().start(() -> {
                long lc = 0, ls = 0, lsq = 0;
                try {
                    Long v;
                    while ((v = ch.recv()) != null) {
                        long val = v;
                        long w = val;
                        if (slowCons && cid == 0) {
                            for (int s = 0; s < 16; s++) w = sm64(w);
                        }
                        lc++;
                        ls += val;
                        lsq += val * val;
                        if ((w & 1024L) == -1L) throw new AssertionError();
                        credits.send((byte) 1);
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
                recvCnt.addAndGet(lc);
                synchronized (sumMu) { sums[0] += ls; sums[1] += lsq; }
            });
            cons.add(t);
        }

        for (Thread t : prods) t.join();
        for (Thread t : cons) t.join();
        credits.close();
        long got = recvCnt.get();
        if (got != totalMsgs) throw new IllegalStateException("count mismatch: " + got);
        return sm64(got) + sums[0] + sums[1] * 3L;
    }

    static long cancelStormPhase(int waves, int tpw) throws Exception {
        AtomicLong defers = new AtomicLong();
        for (int w = 0; w < waves; w++) {
            Chan<Byte> gate = new Chan<>();
            List<Thread> ts = new ArrayList<>(tpw);
            for (int t = 0; t < tpw; t++) {
                ts.add(Thread.ofVirtual().start(() -> {
                    try {
                        gate.recv();
                    } catch (InterruptedException ignored) {
                    } finally {
                        defers.incrementAndGet();
                    }
                }));
            }
            gate.close();
            for (Thread t : ts) t.join();
        }
        long got = defers.get();
        if (got != (long) waves * tpw) throw new IllegalStateException("defer mismatch");
        return sm64(got * 997L + waves);
    }

    public static void main(String[] args) throws Exception {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 0;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int total = args.length > 2 ? Integer.parseInt(args[2]) : 4096;
        int window = args.length > 3 ? Integer.parseInt(args[3]) : 64;
        int waves = args.length > 4 ? Integer.parseInt(args[4]) : 50;

        long last = 0;
        for (int w = 0; w < warmup; w++) {
            long h1 = pipelinePhase(8, 8, total, window, false);
            long h2 = pipelinePhase(8, 8, total / 2, window, true);
            long h3 = cancelStormPhase(waves, 8);
            last = sm64(h1) + sm64(h2) * 3L + h3;
        }
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            long h1 = pipelinePhase(8, 8, total, window, false);
            long t1 = System.nanoTime();
            long h2 = pipelinePhase(8, 8, total / 2, window, true);
            long t2 = System.nanoTime();
            long h3 = cancelStormPhase(waves, 8);
            long t3 = System.nanoTime();
            last = sm64(h1) + sm64(h2) * 3L + h3;
            System.out.printf("PHASE_MS=balanced=%.6f%n", (t1 - t0) / 1e6);
            System.out.printf("PHASE_MS=slow_cons=%.6f%n", (t2 - t1) / 1e6);
            System.out.printf("PHASE_MS=cancel_storm=%.6f%n", (t3 - t2) / 1e6);
            System.out.printf("RUN_MS=%.6f%n", (t3 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
