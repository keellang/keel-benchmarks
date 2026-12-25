import java.util.concurrent.*;
import jdk.incubator.vector.*;

public final class Bench08CpuParallelSimd {
    private static final VectorSpecies<Long> L128 = LongVector.SPECIES_128;
    private static final VectorSpecies<Double> D128 = DoubleVector.SPECIES_128;
    private static final LongVector STEP = LongVector.fromArray(L128, new long[]{0x9e3779b97f4a7c15L, 0x517cc1b727220a95L}, 0);
    private static final DoubleVector MUL = DoubleVector.fromArray(D128, new double[]{1.0001220703125, 0.9998779296875}, 0);
    private static final DoubleVector ADD = DoubleVector.fromArray(D128, new double[]{0.0078125, -0.00390625}, 0);

    static long sm(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static long ck(long c, int rounds) {
        LongVector iv = LongVector.fromArray(L128, new long[]{sm(c * 2 + 1), sm(c * 2 + 2)}, 0);
        DoubleVector fv = DoubleVector.fromArray(D128, new double[]{0.5 + (c % 17) * 0.125, 1.0 + (c % 13) * 0.25}, 0);
        LongVector mask = LongVector.fromArray(L128, new long[]{0L, 1L}, 0);
        LongVector maskStep = LongVector.fromArray(L128, new long[]{1L, 3L}, 0);
        for (int r = 0; r < rounds; r++) {
            iv = iv.add(STEP).lanewise(VectorOperators.XOR, mask);
            mask = mask.add(maskStep);
            fv = fv.mul(MUL).add(ADD);
        }
        long a = iv.lane(0);
        long b = iv.lane(1);
        long u = Double.doubleToRawLongBits(fv.lane(0));
        long v = Double.doubleToRawLongBits(fv.lane(1));
        return sm(a ^ b ^ u ^ v ^ c);
    }

    static long run(int n, int rounds, ExecutorService e) throws Exception {
        int workers = Math.max(1, Math.min(n, Runtime.getRuntime().availableProcessors()));
        @SuppressWarnings("unchecked")
        Future<Long>[] f = new Future[workers];
        for (int k = 0; k < workers; k++) {
            final int q = k;
            f[k] = e.submit(() -> {
                long x = 0;
                int lo = (int) ((long) n * q / workers);
                int hi = (int) ((long) n * (q + 1) / workers);
                for (int c = lo; c < hi; c++) x ^= ck(c, rounds);
                return x;
            });
        }
        long x = 0;
        for (Future<Long> h : f) x ^= h.get();
        return x;
    }

    public static void main(String[] a) throws Exception {
        int w = a.length > 0 ? Integer.parseInt(a[0]) : 1;
        int r = a.length > 1 ? Integer.parseInt(a[1]) : 3;
        int n = a.length > 2 ? Integer.parseInt(a[2]) : 128;
        int rounds = a.length > 3 ? Integer.parseInt(a[3]) : 256;
        int workers = Math.max(1, Math.min(n, Runtime.getRuntime().availableProcessors()));
        ExecutorService e = Executors.newFixedThreadPool(workers);
        for (int i = 0; i < w; i++) run(n, rounds, e);
        long z = 0;
        for (int i = 0; i < r; i++) {
            long t = System.nanoTime();
            z = run(n, rounds, e);
            System.out.printf("RUN_MS=%.6f%n", (System.nanoTime() - t) / 1e6);
        }
        e.shutdown();
        e.awaitTermination(1, TimeUnit.MINUTES);
        System.out.printf("CHECKSUM=%016x%n", z);
    }
}
