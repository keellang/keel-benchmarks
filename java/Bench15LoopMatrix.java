import jdk.incubator.vector.ByteVector;
import jdk.incubator.vector.ShortVector;
import jdk.incubator.vector.VectorOperators;
import jdk.incubator.vector.VectorSpecies;

public class Bench15LoopMatrix {
    static final long FNV_OFFSET = 0xcbf29ce484222325L;
    static final long FNV_PRIME = 1099511628211L;
    static final VectorSpecies<Byte> B128 = ByteVector.SPECIES_128;
    static final VectorSpecies<Short> S256 = ShortVector.SPECIES_256;

    static long fnvMix(long h, long v) { return (h ^ v) * FNV_PRIME; }

    static long sm64(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static long kForward(long[] a, long[] b, int n) {
        long acc = 0; for (int i = 0; i < n; i++) acc += a[i] + b[i]; return acc;
    }
    static long kReverse(long[] a, long[] b, int n) {
        long acc = 0; for (int i = n - 1; i >= 0; i--) acc += a[i] + b[i]; return acc;
    }
    static long kStride2(long[] a, long[] b, int n) {
        long acc = 0; for (int i = 0; i < n; i += 2) acc += a[i] + b[i]; return acc;
    }
    static long kOffset(long[] a, long[] b, int n) {
        long acc = 0; for (int i = 0; i < n - 1; i++) acc += a[i + 1] - b[i]; return acc;
    }
    static long kConditional(long[] a, long[] b, int n) {
        long acc = 0; for (int i = 0; i < n; i++) acc += a[i] > b[i] ? a[i] - b[i] : b[i] - a[i]; return acc;
    }
    static long kFlat2D(long[] a, int rows, int cols) {
        long acc = 0;
        for (int r = 0; r < rows; r++) {
            int base = r * cols;
            for (int c = 0; c < cols; c++) acc += a[base + c] * (r + 1L);
        }
        return acc;
    }
    static long kSimdStream(byte[] buf) {
        long acc = 0;
        ByteVector bias = ByteVector.broadcast(B128, (byte) 3);
        ByteVector satVal = ByteVector.broadcast(B128, (byte) 255);
        ByteVector maxSafe = ByteVector.broadcast(B128, (byte) 252);
        for (int off = 0; off + 16 <= buf.length; off += 16) {
            ByteVector v = ByteVector.fromArray(B128, buf, off);
            ByteVector sat = v.add(bias).blend(satVal, v.compare(VectorOperators.UGT, maxSafe));
            ShortVector wide = (ShortVector) sat.convertShape(VectorOperators.ZERO_EXTEND_B2S, S256, 0);
            acc += wide.reduceLanesToLong(VectorOperators.ADD);
        }
        return acc;
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int n = args.length > 2 ? Integer.parseInt(args[2]) : 65536;
        int reps = args.length > 3 ? Integer.parseInt(args[3]) : 8;
        int cols = 64, rows = n / cols;
        long[] a = new long[n], b = new long[n];
        byte[] sb = new byte[n];
        for (int i = 0; i < n; i++) {
            a[i] = sm64(101L + i) & 0xFFFFL;
            b[i] = sm64(202L + i) & 0xFFFFL;
            sb[i] = (byte) (sm64(i) & 255L);
        }
        long last = 0;
        for (int w = 0; w < warmup; w++) {
            long s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
            for (int k = 0; k < reps; k++) {
                s1 += kForward(a, b, n); s2 += kReverse(a, b, n); s3 += kStride2(a, b, n);
                s4 += kOffset(a, b, n); s5 += kConditional(a, b, n); s6 += kFlat2D(a, rows, cols);
                s7 += kSimdStream(sb);
            }
            last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(FNV_OFFSET, s1), s2), s3), s4), s5), s6), s7);
        }
        for (int r = 0; r < runs; r++) {
            long s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
            long t0 = System.nanoTime(); for (int k = 0; k < reps; k++) s1 += kForward(a, b, n);
            long t1 = System.nanoTime(); for (int k = 0; k < reps; k++) s2 += kReverse(a, b, n);
            long t2 = System.nanoTime(); for (int k = 0; k < reps; k++) s3 += kStride2(a, b, n);
            long t3 = System.nanoTime(); for (int k = 0; k < reps; k++) s4 += kOffset(a, b, n);
            long t4 = System.nanoTime(); for (int k = 0; k < reps; k++) s5 += kConditional(a, b, n);
            long t5 = System.nanoTime(); for (int k = 0; k < reps; k++) s6 += kFlat2D(a, rows, cols);
            long t6 = System.nanoTime(); for (int k = 0; k < reps; k++) s7 += kSimdStream(sb);
            long t7 = System.nanoTime();
            last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(FNV_OFFSET, s1), s2), s3), s4), s5), s6), s7);
            System.out.printf("PHASE_MS=forward=%.6f%n", (t1 - t0) / 1e6);
            System.out.printf("PHASE_MS=reverse=%.6f%n", (t2 - t1) / 1e6);
            System.out.printf("PHASE_MS=stride2=%.6f%n", (t3 - t2) / 1e6);
            System.out.printf("PHASE_MS=offset=%.6f%n", (t4 - t3) / 1e6);
            System.out.printf("PHASE_MS=conditional=%.6f%n", (t5 - t4) / 1e6);
            System.out.printf("PHASE_MS=flat2d=%.6f%n", (t6 - t5) / 1e6);
            System.out.printf("PHASE_MS=simd_stream=%.6f%n", (t7 - t6) / 1e6);
            System.out.printf("RUN_MS=%.6f%n", (t7 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
