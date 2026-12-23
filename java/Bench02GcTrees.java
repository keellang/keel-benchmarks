public final class Bench02GcTrees {
    public static volatile long SINK_GUARD;
    private static final class Tree {
        final Tree left;
        final Tree right;
        final long val;
        Tree(Tree left, Tree right, long val) {
            this.left = left;
            this.right = right;
            this.val = val;
        }
    }

    private static final class Holder {
        Tree tree;
        String label;
        long rev;
        Holder(Tree tree, String label, long rev) {
            this.tree = tree;
            this.label = label;
            this.rev = rev;
        }
    }

    private static Tree makeTree(int depth, long seed) {
        if (depth <= 0) return new Tree(null, null, seed);
        return new Tree(
            makeTree(depth - 1, seed * 3L + 1L),
            makeTree(depth - 1, seed * 5L + 2L),
            (seed ^ depth) & 0xFFFFL
        );
    }

    private static long checkTree(Tree t) {
        if (t.left == null) return t.val;
        return checkTree(t.left) - checkTree(t.right) + t.val;
    }

    private static long runOnce(int maxDepth, int barrierRounds) {
        Tree stretch = makeTree(maxDepth + 1, 7L);
        long acc = checkTree(stretch);
        Tree longLived = makeTree(maxDepth, 13L);

        for (int depth = 4; depth <= maxDepth; depth += 2) {
            int iters = 1 << (maxDepth - depth + 4);
            long chk = 0L;
            for (int i = 0; i < iters; i++) {
                chk += checkTree(makeTree(depth, i));
            }
            acc = acc * 31L + chk;
        }

        final int numHolders = 2048;
        Holder[] holders = new Holder[numHolders];
        for (int i = 0; i < numHolders; i++) {
            holders[i] = new Holder(makeTree(3, i), "h_" + i, 0L);
        }
        long sink = 0L;
        for (int p = 0; p < 16; p++) {
            sink ^= checkTree(makeTree(11, p));
        }
        SINK_GUARD = sink;

        for (int r = 0; r < barrierRounds; r++) {
            String prefix = "r" + r + "_k";
            for (int k = 0; k < 128; k++) {
                int idx = (r * 37 + k * 17) & (numHolders - 1);
                Holder h = holders[idx];
                h.tree = makeTree(4, (long) r * 1000L + k);
                h.label = prefix + k;
                h.rev++;
            }
        }

        long hAcc = checkTree(longLived);
        for (Holder h : holders) {
            hAcc = hAcc * 33L + checkTree(h.tree) + h.label.length() + h.rev;
        }
        return acc ^ hAcc;
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int maxDepth = args.length > 2 ? Integer.parseInt(args[2]) : 14;
        int barrierRounds = args.length > 3 ? Integer.parseInt(args[3]) : 120;
        long last = 0L;
        for (int w = 0; w < warmup; w++) last = runOnce(maxDepth, barrierRounds);
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            last = runOnce(maxDepth, barrierRounds);
            double ms = (System.nanoTime() - t0) / 1e6;
            System.out.printf("RUN_MS=%.6f%n", ms);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
