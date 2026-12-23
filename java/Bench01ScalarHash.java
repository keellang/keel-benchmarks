import java.lang.invoke.MethodHandles;
import java.lang.invoke.VarHandle;
import java.nio.ByteOrder;

public final class Bench01ScalarHash {
    private static final long[] IV = {
        0x6a09e667f3bcc908L, 0xbb67ae8584caa73bL,
        0x3c6ef372fe94f82bL, 0xa54ff53a5f1d36f1L,
        0x510e527fade682d1L, 0x9b05688c2b3e6c1fL,
        0x1f83d9abfb41bd6bL, 0x5be0cd19137e2179L
    };

    private static final int[][] SIGMA = {
        { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15},
        {14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3},
        {11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4},
        { 7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8},
        { 9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13},
        { 2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9},
        {12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11},
        {13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10},
        { 6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5},
        {10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0}
    };

    private static final VarHandle LE_LONG = MethodHandles.byteArrayViewVarHandle(long[].class, ByteOrder.LITTLE_ENDIAN);
    private static final class Scratch { final long[] m = new long[16]; final byte[] tail = new byte[128]; }
    private static final ThreadLocal<Scratch> SCRATCH = ThreadLocal.withInitial(Scratch::new);

    private static long blake2bXorFirst(byte[] data, long salt) {
        long h0 = IV[0] ^ 0x01010020L, h1 = IV[1], h2 = IV[2], h3 = IV[3];
        long h4 = IV[4], h5 = IV[5], h6 = IV[6], h7 = IV[7];
        Scratch scratch = SCRATCH.get();
        long[] m = scratch.m;
        byte[] tail = scratch.tail;
        int total = data.length;
        int offset = 0;
        while (true) {
            boolean last = (total - offset) <= 128;
            int endPos = last ? total : offset + 128;
            long flag = last ? -1L : 0L;
            if (endPos - offset == 128) {
                for (int i = 0; i < 16; i++) m[i] = (long) LE_LONG.get(data, offset + (i << 3));
            } else {
                java.util.Arrays.fill(tail, (byte) 0);
                System.arraycopy(data, offset, tail, 0, endPos - offset);
                for (int i = 0; i < 16; i++) m[i] = (long) LE_LONG.get(tail, i << 3);
            }
            if (offset == 0) m[0] ^= (salt & 255L);

            long v0 = h0, v1 = h1, v2 = h2, v3 = h3, v4 = h4, v5 = h5, v6 = h6, v7 = h7;
            long v8 = IV[0], v9 = IV[1], v10 = IV[2], v11 = IV[3];
            long v12 = IV[4] ^ endPos, v13 = IV[5], v14 = IV[6] ^ flag, v15 = IV[7];

            for (int r = 0; r < 12; r++) {
                int[] s = SIGMA[r % 10];
                v0 = v0 + v4 + m[s[0]]; v12 = Long.rotateRight(v12 ^ v0, 32);
                v8 = v8 + v12; v4 = Long.rotateRight(v4 ^ v8, 24);
                v0 = v0 + v4 + m[s[1]]; v12 = Long.rotateRight(v12 ^ v0, 16);
                v8 = v8 + v12; v4 = Long.rotateRight(v4 ^ v8, 63);

                v1 = v1 + v5 + m[s[2]]; v13 = Long.rotateRight(v13 ^ v1, 32);
                v9 = v9 + v13; v5 = Long.rotateRight(v5 ^ v9, 24);
                v1 = v1 + v5 + m[s[3]]; v13 = Long.rotateRight(v13 ^ v1, 16);
                v9 = v9 + v13; v5 = Long.rotateRight(v5 ^ v9, 63);

                v2 = v2 + v6 + m[s[4]]; v14 = Long.rotateRight(v14 ^ v2, 32);
                v10 = v10 + v14; v6 = Long.rotateRight(v6 ^ v10, 24);
                v2 = v2 + v6 + m[s[5]]; v14 = Long.rotateRight(v14 ^ v2, 16);
                v10 = v10 + v14; v6 = Long.rotateRight(v6 ^ v10, 63);

                v3 = v3 + v7 + m[s[6]]; v15 = Long.rotateRight(v15 ^ v3, 32);
                v11 = v11 + v15; v7 = Long.rotateRight(v7 ^ v11, 24);
                v3 = v3 + v7 + m[s[7]]; v15 = Long.rotateRight(v15 ^ v3, 16);
                v11 = v11 + v15; v7 = Long.rotateRight(v7 ^ v11, 63);

                v0 = v0 + v5 + m[s[8]]; v15 = Long.rotateRight(v15 ^ v0, 32);
                v10 = v10 + v15; v5 = Long.rotateRight(v5 ^ v10, 24);
                v0 = v0 + v5 + m[s[9]]; v15 = Long.rotateRight(v15 ^ v0, 16);
                v10 = v10 + v15; v5 = Long.rotateRight(v5 ^ v10, 63);

                v1 = v1 + v6 + m[s[10]]; v12 = Long.rotateRight(v12 ^ v1, 32);
                v11 = v11 + v12; v6 = Long.rotateRight(v6 ^ v11, 24);
                v1 = v1 + v6 + m[s[11]]; v12 = Long.rotateRight(v12 ^ v1, 16);
                v11 = v11 + v12; v6 = Long.rotateRight(v6 ^ v11, 63);

                v2 = v2 + v7 + m[s[12]]; v13 = Long.rotateRight(v13 ^ v2, 32);
                v8 = v8 + v13; v7 = Long.rotateRight(v7 ^ v8, 24);
                v2 = v2 + v7 + m[s[13]]; v13 = Long.rotateRight(v13 ^ v2, 16);
                v8 = v8 + v13; v7 = Long.rotateRight(v7 ^ v8, 63);

                v3 = v3 + v4 + m[s[14]]; v14 = Long.rotateRight(v14 ^ v3, 32);
                v9 = v9 + v14; v4 = Long.rotateRight(v4 ^ v9, 24);
                v3 = v3 + v4 + m[s[15]]; v14 = Long.rotateRight(v14 ^ v3, 16);
                v9 = v9 + v14; v4 = Long.rotateRight(v4 ^ v9, 63);
            }
            h0 ^= v0 ^ v8; h1 ^= v1 ^ v9; h2 ^= v2 ^ v10; h3 ^= v3 ^ v11;
            h4 ^= v4 ^ v12; h5 ^= v5 ^ v13; h6 ^= v6 ^ v14; h7 ^= v7 ^ v15;
            if (last) break;
            offset += 128;
        }
        return h0 ^ h1 ^ h2 ^ h3;
    }

    private static byte[] makeBuffer(int size) {
        byte[] buf = new byte[size];
        long state = 0x123456789abcdef0L;
        for (int i = 0; i < size; i += 8) {
            state += 0x9e3779b97f4a7c15L;
            long z = state;
            z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
            z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
            z ^= z >>> 31;
            LE_LONG.set(buf, i, z);
        }
        return buf;
    }

    private static long scalarKernel(int rounds) {
        long acc = Long.MIN_VALUE;
        double f = -0.0;
        for (int i = 0; i < rounds; i++) {
            int sh = i & 63;
            acc = acc * 6364136223846793005L + 1442695040888963407L;
            acc = acc ^ (acc >>> sh) ^ (acc << (63 - sh));
            double x = ((i & 1023) - 512) * 0.0009765625;
            f = f * 0.5 + (x * x - 0.125) * 0.25;
        }
        long fi = (f > 0.0) ? 1L : ((f < 0.0) ? 2L : 3L);
        return acc ^ fi;
    }

    private static long runOnce(byte[] buf, int hashReps, int scalarReps) {
        long acc = 0L;
        for (int i = 0; i < hashReps; i++) {
            acc ^= blake2bXorFirst(buf, i);
        }
        return acc ^ scalarKernel(scalarReps);
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int hashReps = args.length > 2 ? Integer.parseInt(args[2]) : 4;
        byte[] buf = makeBuffer(1048576);
        int scalarReps = 1_000_000;
        long last = 0L;
        for (int w = 0; w < warmup; w++) last = runOnce(buf, hashReps, scalarReps);
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            last = runOnce(buf, hashReps, scalarReps);
            double ms = (System.nanoTime() - t0) / 1e6;
            System.out.printf("RUN_MS=%.6f%n", ms);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
