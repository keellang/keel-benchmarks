import java.util.Arrays;

public final class Bench07DsDijkstra {
    static final long FNV_OFFSET = -3750763034362895579L;
    static final long FNV_PRIME = 1099511628211L;

    static long fnvMix(long h, long v) { return (h ^ v) * FNV_PRIME; }

    static long xorshift64(long s) {
        s ^= s << 13;
        s ^= s >>> 7;
        s ^= s << 17;
        return s;
    }

    static long runSieve(int limit) {
        byte[] isComp = new byte[limit + 1];
        for (int p = 2; p * p <= limit; p++) {
            if (isComp[p] == 0) {
                for (int m = p * p; m <= limit; m += p) isComp[m] = 1;
            }
        }
        long h = FNV_OFFSET, count = 0;
        for (int k = 2; k <= limit; k++) {
            if (isComp[k] == 0) { count++; h = fnvMix(h, k); }
        }
        return fnvMix(h, count);
    }

    static long runMergeSort(int n) {
        long[] a = new long[n], b = new long[n];
        long st = 0x123456789ABCDEFL;
        for (int i = 0; i < n; i++) { st = xorshift64(st); a[i] = st & 0x7FFFFFFFL; }
        for (int width = 1; width < n; width *= 2) {
            for (int left = 0; left < n; left += width * 2) {
                int mid = Math.min(left + width, n);
                int right = Math.min(left + width * 2, n);
                int p = left, q = mid, dst = left;
                while (p < mid && q < right) b[dst++] = (a[p] <= a[q]) ? a[p++] : a[q++];
                while (p < mid) b[dst++] = a[p++];
                while (q < right) b[dst++] = a[q++];
                System.arraycopy(b, left, a, left, right - left);
            }
        }
        long h = FNV_OFFSET;
        for (int j = 0; j < n; j++) {
            if (j > 0 && a[j - 1] > a[j]) throw new AssertionError("sort");
            if ((j & 63) == 0) h = fnvMix(h, a[j]);
        }
        return fnvMix(h, a[n - 1]);
    }

    static final class MinHeap {
        long[] k = new long[1024];
        int[] v = new int[1024];
        int len = 0;
        void push(long key, int val) {
            if (len == k.length) {
                k = Arrays.copyOf(k, k.length * 2);
                v = Arrays.copyOf(v, v.length * 2);
            }
            int idx = len++;
            k[idx] = key; v[idx] = val;
            while (idx > 0) {
                int par = (idx - 1) >>> 1;
                if (k[par] <= k[idx]) break;
                long tk = k[par]; k[par] = k[idx]; k[idx] = tk;
                int tv = v[par]; v[par] = v[idx]; v[idx] = tv;
                idx = par;
            }
        }
        long popKey;
        int popVal;
        void pop() {
            popKey = k[0]; popVal = v[0];
            int n = --len;
            if (n > 0) {
                k[0] = k[n]; v[0] = v[n];
                int idx = 0;
                while (true) {
                    int l = idx * 2 + 1;
                    if (l >= n) break;
                    int r = l + 1;
                    int best = (r < n && k[r] < k[l]) ? r : l;
                    if (k[idx] <= k[best]) break;
                    long tk = k[idx]; k[idx] = k[best]; k[best] = tk;
                    int tv = v[idx]; v[idx] = v[best]; v[best] = tv;
                    idx = best;
                }
            }
        }
    }

    static long runDijkstra(int vCount) {
        final int deg = 6;
        int[] to = new int[vCount * deg];
        long[] wt = new long[vCount * deg];
        long st = 0x517CC1B727220A95L;
        for (int u = 0; u < vCount; u++) {
            for (int e = 0; e < deg; e++) {
                st = xorshift64(st);
                to[u * deg + e] = (int)((st & 0x7FFFFFFFL) % vCount);
                st = xorshift64(st);
                wt[u * deg + e] = ((st & 0x7FFFFFFFL) % 997L) + 1L;
            }
        }
        final long INF = 1_000_000_000_000L;
        long[] dist = new long[vCount];
        MinHeap hp = new MinHeap();
        long h = FNV_OFFSET;
        for (int sIdx = 0; sIdx < 4; sIdx++) {
            int src = (sIdx * (vCount / 4)) % vCount;
            Arrays.fill(dist, INF);
            dist[src] = 0;
            hp.len = 0;
            hp.push(0, src);
            while (hp.len > 0) {
                hp.pop();
                long d = hp.popKey;
                int cur = hp.popVal;
                if (d <= dist[cur]) {
                    int base = cur * deg;
                    for (int e = 0; e < deg; e++) {
                        int nxt = to[base + e];
                        long nd = d + wt[base + e];
                        if (nd < dist[nxt]) {
                            dist[nxt] = nd;
                            hp.push(nd, nxt);
                        }
                    }
                }
            }
            for (int k = 0; k < vCount; k++) {
                if (dist[k] < INF) h = fnvMix(h, dist[k]);
            }
        }
        return h;
    }

    static long runOnce() {
        return runSieve(200000) ^ runMergeSort(65536) ^ runDijkstra(2048);
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int reps = args.length > 1 ? Integer.parseInt(args[1]) : 5;
        long last = 0;
        for (int w = 0; w < warmup; w++) last = runOnce();
        for (int r = 0; r < reps; r++) {
            long t0 = System.nanoTime();
            last = runOnce();
            long t1 = System.nanoTime();
            System.out.printf("RUN_MS=%.6f%n", (t1 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
