import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.locks.ReentrantLock;
import java.util.concurrent.locks.Condition;

public final class Bench04Async {
    private static final class LongChannel {
        private final long[] data; private int head, tail, size; private boolean closed;
        private final ReentrantLock lock = new ReentrantLock(); private final Condition notEmpty = lock.newCondition(), notFull = lock.newCondition();
        LongChannel(int capacity) { data = new long[capacity]; }
        void put(long v) throws InterruptedException { lock.lock(); try { while (size == data.length && !closed) notFull.await(); if (closed) throw new IllegalStateException(); data[tail]=v; tail=(tail+1)%data.length; size++; notEmpty.signal(); } finally { lock.unlock(); } }
        long take() throws InterruptedException { lock.lock(); try { while (size == 0 && !closed) notEmpty.await(); if (size == 0) throw new IllegalStateException(); long v=data[head]; head=(head+1)%data.length; size--; notFull.signal(); return v; } finally { lock.unlock(); } }
    }

    private static long mix64(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    private static long runOnce(long msgsPerProd, int cancelWaves) throws Exception {
        LongChannel ch = new LongChannel(64);
        ReentrantLock lock = new ReentrantLock();
        long[] totalCount = {0L};
        AtomicLong cancelled = new AtomicLong(0L);
        AtomicLong totalXor = new AtomicLong(0L);
        AtomicLong doneProds = new AtomicLong(0L);
        final long SENTINEL = 0x5A5A5A5A5A5A5A5AL;

        Thread[] prods = new Thread[4];
        for (int pid = 0; pid < 4; pid++) {
            final long id = pid;
            prods[pid] = Thread.ofVirtual().start(() -> {
                try {
                    for (long i = 0; i < msgsPerProd; i++) {
                        long v = mix64(id * 1_000_000L + i);
                        ch.put(v == SENTINEL ? v ^ 1L : v); // never collides for this range
                    }
                    if (doneProds.incrementAndGet() == 4) {
                        for (int c = 0; c < 4; c++) ch.put(SENTINEL);
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            });
        }

        Thread[] cons = new Thread[4];
        for (int c = 0; c < 4; c++) {
            cons[c] = Thread.ofVirtual().start(() -> {
                long lx = 0L;
                long lc = 0L;
                try {
                    while (true) {
                        long v = ch.take();
                        if (v == SENTINEL) break;
                        lx ^= v;
                        lc++;
                        if ((lc & 15L) == 0L) {
                            lock.lock();
                            try { totalCount[0] += 16L; } finally { lock.unlock(); }
                        }
                    }
                    long rem = lc & 15L;
                    if (rem > 0) {
                        lock.lock();
                        try { totalCount[0] += rem; } finally { lock.unlock(); }
                    }
                    long cur;
                    do { cur = totalXor.get(); } while (!totalXor.compareAndSet(cur, cur ^ lx));
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            });
        }
        for (Thread t : prods) t.join();
        for (Thread t : cons) t.join();

        for (int w = 0; w < cancelWaves; w++) {
            CountDownLatch gate = new CountDownLatch(1);
            Thread a = Thread.ofVirtual().start(() -> {
                try { gate.await(); } catch (InterruptedException ignored) {} finally { cancelled.incrementAndGet(); }
            });
            Thread b = Thread.ofVirtual().start(() -> {
                try { gate.await(); } catch (InterruptedException ignored) {} finally { cancelled.incrementAndGet(); }
            });
            a.interrupt();
            b.interrupt();
            a.join();
            b.join();
        }

        return totalXor.get() ^ mix64(totalCount[0]) ^ mix64(cancelled.get() * 997L);
    }

    public static void main(String[] args) throws Exception {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        long msgsPerProd = args.length > 2 ? Long.parseLong(args[2]) : 5000L;
        int cancelWaves = args.length > 3 ? Integer.parseInt(args[3]) : 100;
        long last = 0L;
        for (int w = 0; w < warmup; w++) last = runOnce(msgsPerProd, cancelWaves);
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            last = runOnce(msgsPerProd, cancelWaves);
            double ms = (System.nanoTime() - t0) / 1e6;
            System.out.printf("RUN_MS=%.6f%n", ms);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
