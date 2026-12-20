public final class Bench06Fannkuch {
    static long fannkuch(int n) {
        int[] p = new int[n], q = new int[n], s = new int[n];
        for (int i = 0; i < n; i++) p[i] = q[i] = s[i] = i;
        int sign = 1, maxFlips = 0, sum = 0;
        while (true) {
            int q0 = p[0];
            if (q0 != 0) {
                for (int k = 1; k < n; k++) q[k] = p[k];
                int flips = 1;
                while (true) {
                    int qq = q[q0];
                    if (qq == 0) {
                        sum += sign * flips;
                        if (flips > maxFlips) maxFlips = flips;
                        break;
                    }
                    q[q0] = q0;
                    if (q0 >= 3) {
                        int lo = 1, hi = q0 - 1;
                        while (lo < hi) {
                            int t = q[lo]; q[lo] = q[hi]; q[hi] = t;
                            lo++; hi--;
                        }
                    }
                    q0 = qq;
                    flips++;
                }
            }
            if (sign == 1) {
                int t = p[1]; p[1] = p[0]; p[0] = t;
                sign = -1;
            } else {
                int t = p[1]; p[1] = p[2]; p[2] = t;
                sign = 1;
                for (int idx = 2; idx < n; idx++) {
                    int sx = s[idx];
                    if (sx != 0) { s[idx] = sx - 1; break; }
                    if (idx == n - 1) {
                        return Integer.toUnsignedLong(sum) | (Integer.toUnsignedLong(maxFlips) << 32);
                    }
                    s[idx] = idx;
                    int t0 = p[0];
                    for (int m = 0; m <= idx; m++) p[m] = p[m + 1];
                    p[idx + 1] = t0;
                }
            }
        }
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int reps = args.length > 1 ? Integer.parseInt(args[1]) : 5;
        int n = args.length > 2 ? Integer.parseInt(args[2]) : 9;
        long last = 0;
        for (int w = 0; w < warmup; w++) last = fannkuch(n);
        for (int r = 0; r < reps; r++) {
            long t0 = System.nanoTime();
            last = fannkuch(n);
            long t1 = System.nanoTime();
            System.out.printf("RUN_MS=%.6f%n", (t1 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
