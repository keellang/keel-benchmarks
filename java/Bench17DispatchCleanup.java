import java.util.concurrent.atomic.AtomicLong;
import java.util.function.LongBinaryOperator;
import java.util.function.LongUnaryOperator;

public class Bench17DispatchCleanup {
    static final long FNV_OFFSET = 0xcbf29ce484222325L;
    static final long FNV_PRIME = 1099511628211L;

    static long fnvMix(long h, long v) { return (h ^ v) * FNV_PRIME; }

    static long directStep(long x, long k) { return (x * (k + 3L) + (x >>> 2)) ^ (k * 17L); }
    static long phaseDirect(int n) {
        long acc = 17L;
        for (int i = 0; i < n; i++) acc = directStep(acc, i);
        return acc;
    }

    static LongUnaryOperator makeAdderClosure(long base) {
        long bias = base * 7L + 3L;
        return x -> (x * 3L + bias) ^ (x >>> 1);
    }
    static long phaseClosure(int n) {
        LongUnaryOperator f = makeAdderClosure(11L);
        long acc = 17L;
        for (int i = 0; i < n; i++) acc = f.applyAsLong(acc + (i & 255));
        return acc;
    }

    static long phaseMegamorphic(int n) {
        LongBinaryOperator[] tbl = new LongBinaryOperator[] {
            (a, b) -> a + b * 3L,
            (a, b) -> (a ^ b) * 5L + 1L,
            (a, b) -> a - b + (a >>> 3),
            (a, b) -> (a * 7L) ^ (b + 13L),
            (a, b) -> (a + 19L) ^ (b * 11L),
            (a, b) -> (a + (b >>> 1)) * 9L,
            (a, b) -> (a ^ (b << 2)) + 29L,
            (a, b) -> a * 13L - b * 2L,
        };
        long acc = 17L;
        for (int i = 0; i < n; i++) acc = tbl[i & 7].applyAsLong(acc, i);
        return acc;
    }

    static final class LowFreqErr extends RuntimeException {
        LowFreqErr() { super("low_freq_err", null, false, false); }
    }
    static final LowFreqErr ERR_INSTANCE = new LowFreqErr();

    static long cleanupWork(long x, boolean doPanic, AtomicLong counter) {
        try {
            if (doPanic) throw ERR_INSTANCE;
            return x * 5L + 1L;
        } finally {
            counter.incrementAndGet();
        }
    }
    static long phaseCleanup(int n, int errPeriod) {
        AtomicLong c = new AtomicLong();
        long acc = 17L, errs = 0L;
        for (int i = 0; i < n; i++) {
            if (errPeriod > 0 && (i % errPeriod) == 0) {
                try {
                    acc = cleanupWork(acc, true, c);
                } catch (LowFreqErr e) {
                    errs++;
                    acc += i;
                }
            } else {
                acc = cleanupWork(acc, false, c);
            }
        }
        return fnvMix(fnvMix(acc, c.get()), errs);
    }

    static long evenF(int n, long k1, long k2) { return n == 0 ? k1 : oddF(n - 1, k1, k2) + n; }
    static long oddF(int n, long k1, long k2) { return n == 0 ? k2 : evenF(n - 1, k1, k2) ^ n; }
    static long phaseMutual(int iters) {
        long acc = 0;
        for (int i = 0; i < iters; i++) {
            long s = i & 63;
            acc = fnvMix(acc, evenF(120, s + 3L, s * 5L) + oddF(119, s + 3L, s * 5L));
        }
        return acc;
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int n = args.length > 2 ? Integer.parseInt(args[2]) : 50000;
        int errN = n / 10, mutIters = n / 50;

        long last = 0;
        for (int w = 0; w < warmup; w++) {
            long h1 = phaseDirect(n), h2 = phaseClosure(n), h3 = phaseMegamorphic(n);
            long h4 = phaseCleanup(errN, 100), h5 = phaseMutual(mutIters);
            last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(FNV_OFFSET, h1), h2), h3), h4), h5);
        }
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime(); long h1 = phaseDirect(n);
            long t1 = System.nanoTime(); long h2 = phaseClosure(n);
            long t2 = System.nanoTime(); long h3 = phaseMegamorphic(n);
            long t3 = System.nanoTime(); long h4 = phaseCleanup(errN, 100);
            long t4 = System.nanoTime(); long h5 = phaseMutual(mutIters);
            long t5 = System.nanoTime();
            last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(FNV_OFFSET, h1), h2), h3), h4), h5);
            System.out.printf("PHASE_MS=direct=%.6f%n", (t1 - t0) / 1e6);
            System.out.printf("PHASE_MS=closure=%.6f%n", (t2 - t1) / 1e6);
            System.out.printf("PHASE_MS=megamorphic=%.6f%n", (t3 - t2) / 1e6);
            System.out.printf("PHASE_MS=cleanup=%.6f%n", (t4 - t3) / 1e6);
            System.out.printf("PHASE_MS=mutual=%.6f%n", (t5 - t4) / 1e6);
            System.out.printf("RUN_MS=%.6f%n", (t5 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
