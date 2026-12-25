import java.util.concurrent.atomic.AtomicInteger;

public class Bench16ParallelSkew {
    static final long FNV_OFFSET = 0xcbf29ce484222325L;
    static final long FNV_PRIME = 1099511628211L;

    static long fnvMix(long h, long v) { return (h ^ v) * FNV_PRIME; }

    static long burn(long seed, long iters) {
        long z = seed + 0x9e3779b97f4a7c15L;
        for (long i = 0; i < iters; i++) {
            z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
            z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
            z = z ^ (z >>> 31);
        }
        return z;
    }

    static long[] buildCosts(int n, long baseIters, int mode) {
        long total = n * baseIters;
        int heavyN = mode == 1 ? (n + 9) / 10 : (mode == 2 ? Math.min(n, 4) : n);
        int lightN = n - heavyN;
        long heavyTotal = mode == 1 ? (total * 55L) / 100L : (mode == 2 ? (total * 75L) / 100L : total);
        long lightTotal = total - heavyTotal;
        long hEach = heavyN > 0 ? heavyTotal / heavyN : 1L;
        long lEach = lightN > 0 ? lightTotal / lightN : 1L;
        long rem = total - (hEach * heavyN + lEach * lightN);
        long[] out = new long[n];
        for (int i = 0; i < n; i++) {
            long raw = i < heavyN ? hEach : lEach;
            long c = i == 0 ? raw + rem : raw;
            out[i] = Math.max(1L, c);
        }
        return out;
    }

    static long runFlat(int workers, long[] costs) throws InterruptedException {
        int n = costs.length;
        long[] out = new long[n];
        AtomicInteger next = new AtomicInteger();
        Thread[] ts = new Thread[workers];
        for (int w = 0; w < workers; w++) {
            ts[w] = new Thread(() -> {
                while (true) {
                    int i = next.getAndIncrement();
                    if (i >= n) break;
                    out[i] = burn(i, costs[i]);
                }
            });
            ts[w].start();
        }
        for (Thread t : ts) t.join();
        long h = FNV_OFFSET;
        for (long v : out) h = fnvMix(h, v);
        return h;
    }

    static long runNested(int workers, int groups, int innerN, long baseIters) throws InterruptedException {
        long[] out = new long[groups];
        AtomicInteger next = new AtomicInteger();
        Thread[] ts = new Thread[workers];
        for (int w = 0; w < workers; w++) {
            ts[w] = new Thread(() -> {
                while (true) {
                    int g = next.getAndIncrement();
                    if (g >= groups) break;
                    long sum = 0;
                    for (int x = 0; x < innerN; x++) sum += burn(g * 1000L + x, baseIters);
                    out[g] = sum;
                }
            });
            ts[w].start();
        }
        for (Thread t : ts) t.join();
        long h = FNV_OFFSET;
        for (long v : out) h = fnvMix(h, v);
        return h;
    }

    public static void main(String[] args) throws InterruptedException {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int n = args.length > 2 ? Integer.parseInt(args[2]) : 256;
        long baseIters = args.length > 3 ? Long.parseLong(args[3]) : 64;
        int workers = Math.min(64, Math.max(1, Runtime.getRuntime().availableProcessors()));
        long[] cUnif = buildCosts(n, baseIters, 0);
        long[] cMod = buildCosts(n, baseIters, 1);
        long[] cHeavy = buildCosts(n, baseIters, 2);
        int groups = 16, innerN = Math.max(16, n / 16);

        long last = 0;
        for (int w = 0; w < warmup; w++) {
            long h1 = runFlat(workers, cUnif);
            long h2 = runFlat(workers, cMod);
            long h3 = runFlat(workers, cHeavy);
            long h4 = runNested(workers, groups, innerN, baseIters);
            last = fnvMix(fnvMix(fnvMix(fnvMix(FNV_OFFSET, h1), h2), h3), h4);
        }
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime(); long h1 = runFlat(workers, cUnif);
            long t1 = System.nanoTime(); long h2 = runFlat(workers, cMod);
            long t2 = System.nanoTime(); long h3 = runFlat(workers, cHeavy);
            long t3 = System.nanoTime(); long h4 = runNested(workers, groups, innerN, baseIters);
            long t4 = System.nanoTime();
            last = fnvMix(fnvMix(fnvMix(fnvMix(FNV_OFFSET, h1), h2), h3), h4);
            System.out.printf("PHASE_MS=uniform=%.6f%n", (t1 - t0) / 1e6);
            System.out.printf("PHASE_MS=mod_skew=%.6f%n", (t2 - t1) / 1e6);
            System.out.printf("PHASE_MS=heavy_skew=%.6f%n", (t3 - t2) / 1e6);
            System.out.printf("PHASE_MS=nested=%.6f%n", (t4 - t3) / 1e6);
            System.out.printf("RUN_MS=%.6f%n", (t4 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
