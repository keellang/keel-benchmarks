import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public class Bench12GcLifecycle {
    static final long FNV_OFFSET = 0xcbf29ce484222325L;
    static final long FNV_PRIME = 1099511628211L;

    static long fnvMix(long h, long v) { return (h ^ v) * FNV_PRIME; }

    static long sm64(long x) {
        long z = x + 0x9e3779b97f4a7c15L;
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    static final class GraphNode {
        final long tag, a, b;
        final byte[] payload;
        final GraphNode next;
        GraphNode(long tag, long a, long b, byte[] payload, GraphNode next) {
            this.tag = tag; this.a = a; this.b = b; this.payload = payload; this.next = next;
        }
    }

    static byte[] makeBlob(long seed, int sizeBytes) {
        int nWords = sizeBytes / 8;
        byte[] d = new byte[nWords * 8];
        for (int i = 0; i < nWords; i++) {
            long v = sm64(seed * 131L + i);
            int o = i * 8;
            d[o] = (byte) v;
            d[o + 1] = (byte) (v >>> 8);
            d[o + 2] = (byte) (v >>> 16);
            d[o + 3] = (byte) (v >>> 24);
            d[o + 4] = (byte) (v >>> 32);
            d[o + 5] = (byte) (v >>> 40);
            d[o + 6] = (byte) (v >>> 48);
            d[o + 7] = (byte) (v >>> 56);
        }
        return d;
    }

    static GraphNode makeChain(long seed, int depth, int blobBytes) {
        GraphNode cur = new GraphNode(seed & 0xFFFFL, seed, seed * 3L, makeBlob(seed, blobBytes), null);
        for (int d = 1; d < depth; d++) {
            long s = seed + d * 17L;
            cur = new GraphNode(s & 0xFFFFL, s, d, makeBlob(s, 64), cur);
        }
        return cur;
    }

    static long hashNode(GraphNode n) {
        long h = FNV_OFFSET;
        for (GraphNode cur = n; cur != null; cur = cur.next) {
            h = fnvMix(h, cur.tag);
            h = fnvMix(h, cur.a);
            h = fnvMix(h, cur.payload.length);
            if (cur.payload.length > 0) {
                h = fnvMix(h, cur.payload[0] & 0xFFL);
                h = fnvMix(h, cur.payload[cur.payload.length - 1] & 0xFFL);
            }
        }
        return h;
    }

    static long survivalPhase(int rounds, int items, int survivePct, int blobBytes) {
        final int ringCap = 256;
        GraphNode empty = new GraphNode(0, 0, 0, new byte[0], null);
        GraphNode[] ring = new GraphNode[ringCap];
        for (int i = 0; i < ringCap; i++) ring[i] = empty;
        long keepCount = 0;
        long h = FNV_OFFSET;
        for (int r = 0; r < rounds; r++) {
            for (int i = 0; i < items; i++) {
                long seed = r * 100003L + i * 37L + survivePct;
                int bsz = (i & 31) == 0 ? blobBytes : 128;
                GraphNode node = makeChain(seed, 4, bsz);
                if (((i * 29 + r * 13) % 100) < survivePct) {
                    ring[(int) (keepCount & (ringCap - 1))] = node;
                    keepCount++;
                } else {
                    h = fnvMix(h, node.tag ^ node.payload.length);
                }
            }
            if ((r & 3) == 3) {
                for (int s = 0; s < ringCap; s++) {
                    if ((s & 1) == 0) ring[s] = empty;
                }
            }
        }
        for (int j = 0; j < ringCap; j++) h = fnvMix(h, hashNode(ring[j]));
        return fnvMix(h, keepCount);
    }

    static final class Boxed {
        final long val, tag;
        Boxed(long val, long tag) { this.val = val; this.tag = tag; }
    }

    static volatile int sinkLen;

    static long remsetPhase(int arrLen, int mutRounds) {
        Boxed[] table = new Boxed[arrLen];
        for (int i = 0; i < arrLen; i++) table[i] = new Boxed(i, i & 255);
        for (int p = 0; p < 12; p++) {
            byte[] tmp = makeBlob(p + 999L, 4194304 / 16);
            sinkLen += tmp.length;
        }
        long h = FNV_OFFSET;
        for (int r = 0; r < mutRounds; r++) {
            int i1 = (r * 997 + 17) % arrLen;
            int i2 = (r * 1301 + 53) % arrLen;
            table[i1] = new Boxed(r * 3L + 1L, i1 & 255);
            table[i2] = new Boxed(r * 5L + 2L, i2 & 255);
            for (int k = 0; k < 32; k++) {
                GraphNode tr = makeChain(r * 1000L + k, 2, 16384);
                h = fnvMix(h, tr.tag);
            }
        }
        for (Boxed item : table) h = fnvMix(h, item.val ^ item.tag);
        return h;
    }

    @FunctionalInterface
    interface IntOp { long apply(long x); }

    static long fatHandlePhase(int churnRounds) {
        byte[] buf = makeBlob(424242L, 16384);
        ByteBuffer sl = ByteBuffer.wrap(buf, 512, 4096).slice().order(ByteOrder.LITTLE_ENDIAN);
        long bias = (sl.get(0) & 0xFFL) + 7L;
        IntOp nested = x -> {
            IntOp inner = y -> y + bias;
            return inner.apply(x * 3L);
        };
        long acc = 0;
        for (int r = 0; r < churnRounds; r++) {
            long[] tmp = new long[64];
            for (int j = 0; j < 64; j++) tmp[j] = nested.apply(r * 64L + j);
            acc += tmp.length + tmp[0];
        }
        long h = fnvMix(FNV_OFFSET, acc);
        for (int i = 0; i < sl.remaining(); i += 8) h = fnvMix(h, (sl.get(i) & 0xFFL) + i);
        return h;
    }

    static long majorGcWavePhase(int waves, int waveBlobs, int blobBytes) {
        long h = FNV_OFFSET;
        for (int w = 0; w < waves; w++) {
            byte[][] keep = new byte[waveBlobs][];
            for (int i = 0; i < waveBlobs; i++) keep[i] = makeBlob(w * 10007L + i, blobBytes);
            for (byte[] b : keep) {
                if (b.length > 0) h = fnvMix(h, ((b[0] ^ b[b.length - 1]) & 0xFFL) ^ b.length);
            }
        }
        return h;
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 0;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int rounds = args.length > 2 ? Integer.parseInt(args[2]) : 12;
        int items = args.length > 3 ? Integer.parseInt(args[3]) : 256;
        int blobBytes = args.length > 4 ? Integer.parseInt(args[4]) : 65536;
        int remLen = args.length > 5 ? Integer.parseInt(args[5]) : 16384;
        int majorWaves = args.length > 6 ? Integer.parseInt(args[6]) : 4;
        int waveBlobs = args.length > 7 ? Integer.parseInt(args[7]) : 128;
        int waveBlobBytes = args.length > 8 ? Integer.parseInt(args[8]) : 131072;

        long last = 0;
        for (int w = 0; w < warmup; w++) {
            long h1 = survivalPhase(rounds, items, 1, blobBytes);
            long h2 = survivalPhase(rounds, items, 25, blobBytes);
            long h3 = survivalPhase(rounds, items, 75, blobBytes);
            long h4 = remsetPhase(remLen, 40);
            long h5 = fatHandlePhase(200);
            long h6 = majorGcWavePhase(majorWaves, waveBlobs, waveBlobBytes);
            last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(h1, h2), h3), h4), h5), h6);
        }
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            long h1 = survivalPhase(rounds, items, 1, blobBytes);
            long h2 = survivalPhase(rounds, items, 25, blobBytes);
            long h3 = survivalPhase(rounds, items, 75, blobBytes);
            long t1 = System.nanoTime();
            long h4 = remsetPhase(remLen, 40);
            long t2 = System.nanoTime();
            long h5 = fatHandlePhase(200);
            long t3 = System.nanoTime();
            long h6 = majorGcWavePhase(majorWaves, waveBlobs, waveBlobBytes);
            long t4 = System.nanoTime();
            last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(h1, h2), h3), h4), h5), h6);
            System.out.printf("PHASE_MS=survival=%.6f%n", (t1 - t0) / 1e6);
            System.out.printf("PHASE_MS=remset=%.6f%n", (t2 - t1) / 1e6);
            System.out.printf("PHASE_MS=fat_handle=%.6f%n", (t3 - t2) / 1e6);
            System.out.printf("PHASE_MS=major_waves=%.6f%n", (t4 - t3) / 1e6);
            System.out.printf("RUN_MS=%.6f%n", (t4 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
