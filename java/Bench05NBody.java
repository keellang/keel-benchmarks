public final class Bench05NBody {
    static final double SOLAR_MASS = 39.47841760435743;
    static final double DAYS_PER_YEAR = 365.24;

    static final class Body {
        double x, y, z, vx, vy, vz, mass;
        Body(double x, double y, double z, double vx, double vy, double vz, double mass) {
            this.x = x; this.y = y; this.z = z;
            this.vx = vx; this.vy = vy; this.vz = vz; this.mass = mass;
        }
    }

    static double sqrtNr(double x) {
        double g = x > 1.0 ? x * 0.5 : 1.0;
        for (int i = 0; i < 12; i++) g = 0.5 * (g + x / g);
        return g;
    }

    static Body[] makeBodies() {
        Body[] b = new Body[] {
            new Body(0, 0, 0, 0, 0, 0, SOLAR_MASS),
            new Body(4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
                1.66007664274403694e-03 * DAYS_PER_YEAR, 7.69901118419740425e-03 * DAYS_PER_YEAR, -6.90460016972063023e-05 * DAYS_PER_YEAR,
                9.54791938424326609e-04 * SOLAR_MASS),
            new Body(8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
                -2.76742510726862411e-03 * DAYS_PER_YEAR, 4.99852801234917238e-03 * DAYS_PER_YEAR, 2.30417297573763929e-05 * DAYS_PER_YEAR,
                2.85885980666130812e-04 * SOLAR_MASS),
            new Body(1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
                2.96460137564761618e-03 * DAYS_PER_YEAR, 2.37847173959480950e-03 * DAYS_PER_YEAR, -2.96589568540237556e-05 * DAYS_PER_YEAR,
                4.36624404335156298e-05 * SOLAR_MASS),
            new Body(1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
                2.68067772490389322e-03 * DAYS_PER_YEAR, 1.62824170038242295e-03 * DAYS_PER_YEAR, -9.51592254519715870e-05 * DAYS_PER_YEAR,
                5.15138902046611451e-05 * SOLAR_MASS)
        };
        double px = 0, py = 0, pz = 0;
        for (int i = 0; i < 5; i++) {
            px += b[i].vx * b[i].mass;
            py += b[i].vy * b[i].mass;
            pz += b[i].vz * b[i].mass;
        }
        b[0].vx = -px / SOLAR_MASS;
        b[0].vy = -py / SOLAR_MASS;
        b[0].vz = -pz / SOLAR_MASS;
        return b;
    }

    static double energy(Body[] b) {
        double e = 0.0;
        for (int i = 0; i < 5; i++) {
            Body bi = b[i];
            e += 0.5 * bi.mass * (bi.vx * bi.vx + bi.vy * bi.vy + bi.vz * bi.vz);
            for (int j = i + 1; j < 5; j++) {
                Body bj = b[j];
                double dx = bi.x - bj.x, dy = bi.y - bj.y, dz = bi.z - bj.z;
                double dist = sqrtNr(dx * dx + dy * dy + dz * dz);
                e -= (bi.mass * bj.mass) / dist;
            }
        }
        return e;
    }

    static void advance(Body[] b, double dt) {
        for (int i = 0; i < 5; i++) {
            Body bi = b[i];
            for (int j = i + 1; j < 5; j++) {
                Body bj = b[j];
                double dx = bi.x - bj.x, dy = bi.y - bj.y, dz = bi.z - bj.z;
                double dsq = dx * dx + dy * dy + dz * dz;
                double dist = sqrtNr(dsq);
                double mag = dt / (dsq * dist);
                double mj = bj.mass * mag, mi = bi.mass * mag;
                bi.vx -= dx * mj; bi.vy -= dy * mj; bi.vz -= dz * mj;
                bj.vx += dx * mi; bj.vy += dy * mi; bj.vz += dz * mi;
            }
        }
        for (int k = 0; k < 5; k++) {
            Body bk = b[k];
            bk.x += dt * bk.vx; bk.y += dt * bk.vy; bk.z += dt * bk.vz;
        }
    }

    static long runOnce(int steps) {
        Body[] b = makeBodies();
        double e0 = energy(b);
        for (int s = 0; s < steps; s++) advance(b, 0.01);
        double e1 = energy(b);
        return Double.doubleToRawLongBits(e0) ^ Double.doubleToRawLongBits(e1) ^ Double.doubleToRawLongBits(b[1].x);
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int reps = args.length > 1 ? Integer.parseInt(args[1]) : 5;
        int steps = args.length > 2 ? Integer.parseInt(args[2]) : 100000;
        long last = 0;
        for (int w = 0; w < warmup; w++) last = runOnce(steps);
        for (int r = 0; r < reps; r++) {
            long t0 = System.nanoTime();
            last = runOnce(steps);
            long t1 = System.nanoTime();
            System.out.printf("RUN_MS=%.6f%n", (t1 - t0) / 1e6);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
