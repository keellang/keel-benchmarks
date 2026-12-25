import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

public class Bench13TableChurn {
    static final long FNV_OFFSET = 0xcbf29ce484222325L;
    static final long FNV_PRIME = 1099511628211L;

    static long fnvMix(long h, long v) { return (h ^ v) * FNV_PRIME; }

    static long sm64(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static long churnPhase(long n, long ops) {
        LinkedHashMap<Long, Long> m = new LinkedHashMap<>();
        for (long i = 0; i < n; i++) m.put(i, sm64(i));
        long h = FNV_OFFSET;
        long nextKey = n;
        for (long step = 0; step < ops; step++) {
            long rmKey = (sm64(step) & 0x7FFFFFFFL) % nextKey;
            Long old = m.remove(rmKey);
            h = fnvMix(h, old != null ? old : -1L);
            m.put(nextKey, sm64(nextKey ^ step));
            nextKey++;
        }
        h = fnvMix(h, m.size());
        for (Map.Entry<Long, Long> e : m.entrySet()) {
            h = fnvMix(fnvMix(h, e.getKey()), e.getValue());
        }
        return h;
    }

    static long lookupMissPhase(long n, long queries) {
        HashMap<String, Long> m = new HashMap<>((int) n * 2);
        for (long i = 0; i < n; i++) m.put("key_" + i, i * 17L);
        long h = FNV_OFFSET;
        for (long q = 0; q < queries; q++) {
            String k = ((q & 1) == 0) ? ("key_" + ((sm64(q) & 0x7FFFFFFFL) % n)) : ("miss_" + q);
            Long v = m.get(k);
            h = fnvMix(h, v != null ? v : 0x55L);
        }
        return h;
    }

    static long snapshotCowPhase(long n, long mutCount) {
        LinkedHashMap<Long, Long> m = new LinkedHashMap<>((int) n * 2);
        for (long i = 0; i < n; i++) m.put(i, i * 31L);
        long h = FNV_OFFSET;
        for (long k = 0; k < mutCount; k++) {
            LinkedHashMap<Long, Long> snap = new LinkedHashMap<>(m);
            long target = (k * 37L) % n;
            m.put(target, k * 131L);
            Long v = snap.get(target);
            h = fnvMix(h, v != null ? v : -7L);
        }
        Long v0 = m.get(0L);
        return v0 != null ? fnvMix(h, v0) : h;
    }

    record TupKey(long a, String s) {}
    record NomKey(long hi, long lo) {}

    static long nominalAndTuplePhase(long n) {
        HashMap<TupKey, Long> tm = new HashMap<>((int) n * 2);
        HashMap<NomKey, Long> nm = new HashMap<>((int) n * 2);
        for (long i = 0; i < n; i++) {
            tm.put(new TupKey(i & 63L, "t_" + i), i);
            nm.put(new NomKey(i / 64L, i % 64L), i * 7L);
        }
        long h = FNV_OFFSET;
        for (long j = 0; j < n; j++) {
            Long tv = tm.get(new TupKey(j & 63L, "t_" + j));
            if (tv != null) h = fnvMix(h, tv);
            Long nv = nm.get(new NomKey(j / 64L, j % 64L));
            if (nv != null) h = fnvMix(h, nv);
        }
        return h;
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 0;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        long n = args.length > 2 ? Long.parseLong(args[2]) : 1024;
        long ops = args.length > 3 ? Long.parseLong(args[3]) : 2048;
        long cowIters = args.length > 4 ? Long.parseLong(args[4]) : 8;
        long ntN = Math.min(n, 1024L);

        long last = 0;
        for (int w = 0; w < warmup; w++) {
            long h1 = churnPhase(n, ops);
            long h2 = lookupMissPhase(n, ops);
            long h3 = snapshotCowPhase(n, cowIters);
            long h4 = nominalAndTuplePhase(ntN);
            last = fnvMix(fnvMix(fnvMix(h1, h2), h3), h4);
        }
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            long h1 = churnPhase(n, ops);
            long t1 = System.nanoTime();
            long h2 = lookupMissPhase(n, ops);
            long t2 = System.nanoTime();
            long h3 = snapshotCowPhase(n, cowIters);
            long t3 = System.nanoTime();
            long h4 = nominalAndTuplePhase(ntN);
            long t4 = System.nanoTime();
            last = fnvMix(fnvMix(fnvMix(h1, h2), h3), h4);
            System.out.printf("PHASE_MS=churn=%.6f%n", (t1 - t0) / 1e6);
            System.out.printf("PHASE_MS=lookup_miss=%.6f%n", (t2 - t1) / 1e6);
            System.out.printf("PHASE_MS=snapshot_cow=%.6f%n", (t3 - t2) / 1e6);
            System.out.printf("PHASE_MS=nom_tuple=%.6f%n", (t4 - t3) / 1e6);
            System.out.printf("RUN_MS=%.6f%n", (t4 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
