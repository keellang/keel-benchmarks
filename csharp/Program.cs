using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Numerics;
using System.Text;
using System.Threading.Channels;

static class Program
{
    static async Task Main(string[] args)
    {
        if (args.Length == 0)
        {
            Console.Error.WriteLine("Usage: KeelBench <01|02|03|04> [args...]");
            Environment.Exit(1);
        }
        string bench = args[0];
        string[] rest = args.Length > 1 ? args[1..] : Array.Empty<string>();
        switch (bench)
        {
            case "01": Bench01.Run(rest); break;
            case "02": Bench02.Run(rest); break;
            case "03": Bench03.Run(rest); break;
            case "04": await Bench04.RunAsync(rest); break;
            case "05": Bench05.Run(rest); break;
            case "06": Bench06.Run(rest); break;
            case "07": Bench07.Run(rest); break;
            case "08": Bench08.Run(rest); break;
            case "09": await Bench09.RunAsync(rest); break;
            case "10": await Bench10.RunAsync(rest); break;
            case "11": await Bench11.RunAsync(rest); break;
            default:
                Console.Error.WriteLine($"Unknown bench: {bench}");
                Environment.Exit(1);
                break;
        }
    }
}

static class Bench01
{
    static readonly ulong[] IV =
    [
        0x6a09e667f3bcc908UL, 0xbb67ae8584caa73bUL,
        0x3c6ef372fe94f82bUL, 0xa54ff53a5f1d36f1UL,
        0x510e527fade682d1UL, 0x9b05688c2b3e6c1fUL,
        0x1f83d9abfb41bd6bUL, 0x5be0cd19137e2179UL
    ];

    static readonly byte[][] SIGMA =
    [
        [ 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15],
        [14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3],
        [11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4],
        [ 7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8],
        [ 9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13],
        [ 2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9],
        [12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11],
        [13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10],
        [ 6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5],
        [10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0]
    ];

    static ulong Blake2bXorFirst(ReadOnlySpan<byte> data, ulong salt)
    {
        ulong h0 = IV[0] ^ 0x01010020UL, h1 = IV[1], h2 = IV[2], h3 = IV[3];
        ulong h4 = IV[4], h5 = IV[5], h6 = IV[6], h7 = IV[7];
        Span<ulong> m = stackalloc ulong[16];
        Span<byte> tail = stackalloc byte[128];
        int total = data.Length;
        int offset = 0;
        while (true)
        {
            bool last = (total - offset) <= 128;
            int endPos = last ? total : offset + 128;
            ulong flag = last ? ~0UL : 0UL;
            if (endPos - offset == 128)
            {
                var chunk = data.Slice(offset, 128);
                for (int i = 0; i < 16; i++) m[i] = BinaryPrimitives.ReadUInt64LittleEndian(chunk.Slice(i * 8, 8));
            }
            else
            {
                tail.Clear();
                data.Slice(offset, endPos - offset).CopyTo(tail);
                for (int i = 0; i < 16; i++) m[i] = BinaryPrimitives.ReadUInt64LittleEndian(tail.Slice(i * 8, 8));
            }
            if (offset == 0) m[0] ^= (salt & 255UL);

            ulong v0 = h0, v1 = h1, v2 = h2, v3 = h3, v4 = h4, v5 = h5, v6 = h6, v7 = h7;
            ulong v8 = IV[0], v9 = IV[1], v10 = IV[2], v11 = IV[3];
            ulong v12 = IV[4] ^ (ulong)endPos, v13 = IV[5], v14 = IV[6] ^ flag, v15 = IV[7];

            for (int r = 0; r < 12; r++)
            {
                var s = SIGMA[r % 10];
                v0 = v0 + v4 + m[s[0]]; v12 = BitOperations.RotateRight(v12 ^ v0, 32);
                v8 += v12; v4 = BitOperations.RotateRight(v4 ^ v8, 24);
                v0 = v0 + v4 + m[s[1]]; v12 = BitOperations.RotateRight(v12 ^ v0, 16);
                v8 += v12; v4 = BitOperations.RotateRight(v4 ^ v8, 63);

                v1 = v1 + v5 + m[s[2]]; v13 = BitOperations.RotateRight(v13 ^ v1, 32);
                v9 += v13; v5 = BitOperations.RotateRight(v5 ^ v9, 24);
                v1 = v1 + v5 + m[s[3]]; v13 = BitOperations.RotateRight(v13 ^ v1, 16);
                v9 += v13; v5 = BitOperations.RotateRight(v5 ^ v9, 63);

                v2 = v2 + v6 + m[s[4]]; v14 = BitOperations.RotateRight(v14 ^ v2, 32);
                v10 += v14; v6 = BitOperations.RotateRight(v6 ^ v10, 24);
                v2 = v2 + v6 + m[s[5]]; v14 = BitOperations.RotateRight(v14 ^ v2, 16);
                v10 += v14; v6 = BitOperations.RotateRight(v6 ^ v10, 63);

                v3 = v3 + v7 + m[s[6]]; v15 = BitOperations.RotateRight(v15 ^ v3, 32);
                v11 += v15; v7 = BitOperations.RotateRight(v7 ^ v11, 24);
                v3 = v3 + v7 + m[s[7]]; v15 = BitOperations.RotateRight(v15 ^ v3, 16);
                v11 += v15; v7 = BitOperations.RotateRight(v7 ^ v11, 63);

                v0 = v0 + v5 + m[s[8]]; v15 = BitOperations.RotateRight(v15 ^ v0, 32);
                v10 += v15; v5 = BitOperations.RotateRight(v5 ^ v10, 24);
                v0 = v0 + v5 + m[s[9]]; v15 = BitOperations.RotateRight(v15 ^ v0, 16);
                v10 += v15; v5 = BitOperations.RotateRight(v5 ^ v10, 63);

                v1 = v1 + v6 + m[s[10]]; v12 = BitOperations.RotateRight(v12 ^ v1, 32);
                v11 += v12; v6 = BitOperations.RotateRight(v6 ^ v11, 24);
                v1 = v1 + v6 + m[s[11]]; v12 = BitOperations.RotateRight(v12 ^ v1, 16);
                v11 += v12; v6 = BitOperations.RotateRight(v6 ^ v11, 63);

                v2 = v2 + v7 + m[s[12]]; v13 = BitOperations.RotateRight(v13 ^ v2, 32);
                v8 += v13; v7 = BitOperations.RotateRight(v7 ^ v8, 24);
                v2 = v2 + v7 + m[s[13]]; v13 = BitOperations.RotateRight(v13 ^ v2, 16);
                v8 += v13; v7 = BitOperations.RotateRight(v7 ^ v8, 63);

                v3 = v3 + v4 + m[s[14]]; v14 = BitOperations.RotateRight(v14 ^ v3, 32);
                v9 += v14; v4 = BitOperations.RotateRight(v4 ^ v9, 24);
                v3 = v3 + v4 + m[s[15]]; v14 = BitOperations.RotateRight(v14 ^ v3, 16);
                v9 += v14; v4 = BitOperations.RotateRight(v4 ^ v9, 63);
            }
            h0 ^= v0 ^ v8; h1 ^= v1 ^ v9; h2 ^= v2 ^ v10; h3 ^= v3 ^ v11;
            h4 ^= v4 ^ v12; h5 ^= v5 ^ v13; h6 ^= v6 ^ v14; h7 ^= v7 ^ v15;
            if (last) break;
            offset += 128;
        }
        return h0 ^ h1 ^ h2 ^ h3;
    }

    static byte[] MakeBuffer(int size)
    {
        byte[] buf = new byte[size];
        ulong state = 0x123456789abcdef0UL;
        for (int i = 0; i < size; i += 8)
        {
            state += 0x9e3779b97f4a7c15UL;
            ulong z = state;
            z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
            z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
            z ^= z >> 31;
            BinaryPrimitives.WriteUInt64LittleEndian(buf.AsSpan(i, 8), z);
        }
        return buf;
    }

    static ulong ScalarKernel(int rounds)
    {
        ulong acc = 0x8000000000000000UL;
        double f = -0.0;
        for (int i = 0; i < rounds; i++)
        {
            int sh = i & 63;
            acc = acc * 6364136223846793005UL + 1442695040888963407UL;
            acc = acc ^ (acc >> sh) ^ (acc << (63 - sh));
            double x = ((i & 1023) - 512) * 0.0009765625;
            f = f * 0.5 + (x * x - 0.125) * 0.25;
        }
        ulong fi = f > 0.0 ? 1UL : (f < 0.0 ? 2UL : 3UL);
        return acc ^ fi;
    }

    static ulong RunOnce(byte[] buf, int hashReps, int scalarReps)
    {
        ulong acc = 0;
        for (int i = 0; i < hashReps; i++) acc ^= Blake2bXorFirst(buf, (ulong)i);
        return acc ^ ScalarKernel(scalarReps);
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int hashReps = args.Length > 2 ? int.Parse(args[2]) : 4;
        byte[] buf = MakeBuffer(1048576);
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce(buf, hashReps, 1_000_000);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce(buf, hashReps, 1_000_000);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench05
{
    const double SolarMass = 39.47841760435743;
    const double DaysPerYear = 365.24;

    struct Body
    {
        public double X, Y, Z, Vx, Vy, Vz, Mass;
    }

    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.AggressiveInlining)]
    static double SqrtNr(double x)
    {
        double g = x > 1.0 ? x * 0.5 : 1.0;
        g = 0.5 * (g + x / g); g = 0.5 * (g + x / g); g = 0.5 * (g + x / g); g = 0.5 * (g + x / g);
        g = 0.5 * (g + x / g); g = 0.5 * (g + x / g); g = 0.5 * (g + x / g); g = 0.5 * (g + x / g);
        g = 0.5 * (g + x / g); g = 0.5 * (g + x / g); g = 0.5 * (g + x / g); g = 0.5 * (g + x / g);
        return g;
    }

    static Body[] MakeBodies()
    {
        var b = new Body[5];
        b[0] = new Body { Mass = SolarMass };
        b[1] = new Body
        {
            X = 4.84143144246472090e+00, Y = -1.16032004402742839e+00, Z = -1.03622044471123109e-01,
            Vx = 1.66007664274403694e-03 * DaysPerYear, Vy = 7.69901118419740425e-03 * DaysPerYear, Vz = -6.90460016972063023e-05 * DaysPerYear,
            Mass = 9.54791938424326609e-04 * SolarMass
        };
        b[2] = new Body
        {
            X = 8.34336671824457987e+00, Y = 4.12479856412430479e+00, Z = -4.03523417114321381e-01,
            Vx = -2.76742510726862411e-03 * DaysPerYear, Vy = 4.99852801234917238e-03 * DaysPerYear, Vz = 2.30417297573763929e-05 * DaysPerYear,
            Mass = 2.85885980666130812e-04 * SolarMass
        };
        b[3] = new Body
        {
            X = 1.28943695621391310e+01, Y = -1.51111514016986312e+01, Z = -2.23307578892655734e-01,
            Vx = 2.96460137564761618e-03 * DaysPerYear, Vy = 2.37847173959480950e-03 * DaysPerYear, Vz = -2.96589568540237556e-05 * DaysPerYear,
            Mass = 4.36624404335156298e-05 * SolarMass
        };
        b[4] = new Body
        {
            X = 1.53796971148509165e+01, Y = -2.59193146099879641e+01, Z = 1.79258772950371181e-01,
            Vx = 2.68067772490389322e-03 * DaysPerYear, Vy = 1.62824170038242295e-03 * DaysPerYear, Vz = -9.51592254519715870e-05 * DaysPerYear,
            Mass = 5.15138902046611451e-05 * SolarMass
        };
        double px = 0, py = 0, pz = 0;
        for (int i = 0; i < 5; i++) { px += b[i].Vx * b[i].Mass; py += b[i].Vy * b[i].Mass; pz += b[i].Vz * b[i].Mass; }
        b[0].Vx = -px / SolarMass; b[0].Vy = -py / SolarMass; b[0].Vz = -pz / SolarMass;
        return b;
    }

    static double Energy(Body[] b)
    {
        double e = 0.0;
        for (int i = 0; i < 5; i++)
        {
            ref readonly Body bi = ref b[i];
            e += 0.5 * bi.Mass * (bi.Vx * bi.Vx + bi.Vy * bi.Vy + bi.Vz * bi.Vz);
            for (int j = i + 1; j < 5; j++)
            {
                ref readonly Body bj = ref b[j];
                double dx = bi.X - bj.X, dy = bi.Y - bj.Y, dz = bi.Z - bj.Z;
                double dist = SqrtNr(dx * dx + dy * dy + dz * dz);
                e -= (bi.Mass * bj.Mass) / dist;
            }
        }
        return e;
    }

    static void Advance(Body[] b, double dt)
    {
        for (int i = 0; i < 5; i++)
        {
            ref Body bi = ref b[i];
            double bix = bi.X, biy = bi.Y, biz = bi.Z, bim = bi.Mass;
            double bivx = bi.Vx, bivy = bi.Vy, bivz = bi.Vz;
            for (int j = i + 1; j < 5; j++)
            {
                ref Body bj = ref b[j];
                double dx = bix - bj.X, dy = biy - bj.Y, dz = biz - bj.Z;
                double dsq = dx * dx + dy * dy + dz * dz;
                double dist = SqrtNr(dsq);
                double mag = dt / (dsq * dist);
                double mj = bj.Mass * mag, mi = bim * mag;
                bivx -= dx * mj; bivy -= dy * mj; bivz -= dz * mj;
                bj.Vx += dx * mi; bj.Vy += dy * mi; bj.Vz += dz * mi;
            }
            bi.Vx = bivx; bi.Vy = bivy; bi.Vz = bivz;
        }
        for (int k = 0; k < 5; k++) { ref Body bk = ref b[k]; bk.X += dt * bk.Vx; bk.Y += dt * bk.Vy; bk.Z += dt * bk.Vz; }
    }

    static ulong RunOnce(int steps)
    {
        var b = MakeBodies();
        double e0 = Energy(b);
        for (int s = 0; s < steps; s++) Advance(b, 0.01);
        double e1 = Energy(b);
        return BitConverter.DoubleToUInt64Bits(e0) ^ BitConverter.DoubleToUInt64Bits(e1) ^ BitConverter.DoubleToUInt64Bits(b[1].X);
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 5;
        int steps = args.Length > 2 ? int.Parse(args[2]) : 100000;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce(steps);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce(steps);
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench06
{
    static ulong Fannkuch(int n)
    {
        Span<int> p = stackalloc int[32], q = stackalloc int[32], s = stackalloc int[32];
        for (int i = 0; i < n; i++) p[i] = q[i] = s[i] = i;
        int sign = 1, maxFlips = 0, sum = 0;
        while (true)
        {
            int q0 = p[0];
            if (q0 != 0)
            {
                for (int k = 1; k < n; k++) q[k] = p[k];
                int flips = 1;
                while (true)
                {
                    int qq = q[q0];
                    if (qq == 0) { sum += sign * flips; if (flips > maxFlips) maxFlips = flips; break; }
                    q[q0] = q0;
                    if (q0 >= 3)
                    {
                        int lo = 1, hi = q0 - 1;
                        while (lo < hi) { (q[lo], q[hi]) = (q[hi], q[lo]); lo++; hi--; }
                    }
                    q0 = qq; flips++;
                }
            }
            if (sign == 1) { (p[0], p[1]) = (p[1], p[0]); sign = -1; }
            else
            {
                (p[1], p[2]) = (p[2], p[1]); sign = 1;
                for (int idx = 2; idx < n; idx++)
                {
                    int sx = s[idx];
                    if (sx != 0) { s[idx] = sx - 1; break; }
                    if (idx == n - 1) return ((ulong)(uint)sum) | (((ulong)(uint)maxFlips) << 32);
                    s[idx] = idx;
                    int t0 = p[0];
                    for (int m = 0; m <= idx; m++) p[m] = p[m + 1];
                    p[idx + 1] = t0;
                }
            }
        }
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 5;
        int n = args.Length > 2 ? int.Parse(args[2]) : 9;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = Fannkuch(n);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = Fannkuch(n);
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench07
{
    const ulong FnvOffset = 14695981039346656037UL;
    const ulong FnvPrime = 1099511628211UL;
    static ulong FnvMix(ulong h, ulong v) => (h ^ v) * FnvPrime;
    static ulong Xorshift64(ulong s) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; }

    static ulong RunSieve(int limit)
    {
        var isComp = new byte[limit + 1];
        for (int p = 2; p * p <= limit; p++)
            if (isComp[p] == 0)
                for (int m = p * p; m <= limit; m += p) isComp[m] = 1;
        ulong h = FnvOffset, count = 0;
        for (int k = 2; k <= limit; k++) if (isComp[k] == 0) { count++; h = FnvMix(h, (ulong)k); }
        return FnvMix(h, count);
    }

    static ulong RunMergeSort(int n)
    {
        var a = new long[n]; var b = new long[n];
        ulong st = 0x123456789ABCDEFUL;
        for (int i = 0; i < n; i++) { st = Xorshift64(st); a[i] = (long)(st & 0x7FFFFFFFUL); }
        for (int width = 1; width < n; width *= 2)
            for (int left = 0; left < n; left += width * 2)
            {
                int mid = Math.Min(left + width, n), right = Math.Min(left + width * 2, n);
                int p = left, q = mid, dst = left;
                while (p < mid && q < right) b[dst++] = a[p] <= a[q] ? a[p++] : a[q++];
                while (p < mid) b[dst++] = a[p++];
                while (q < right) b[dst++] = a[q++];
                Array.Copy(b, left, a, left, right - left);
            }
        ulong h = FnvOffset;
        for (int j = 0; j < n; j++)
        {
            if (j > 0 && a[j - 1] > a[j]) throw new Exception("sort");
            if ((j & 63) == 0) h = FnvMix(h, (ulong)a[j]);
        }
        return FnvMix(h, (ulong)a[n - 1]);
    }

    sealed class MinHeap
    {
        public long[] K = new long[1024];
        public int[] V = new int[1024];
        public int Len = 0;
        public void Push(long key, int val)
        {
            if (Len == K.Length) { Array.Resize(ref K, K.Length * 2); Array.Resize(ref V, V.Length * 2); }
            int idx = Len++; K[idx] = key; V[idx] = val;
            while (idx > 0)
            {
                int par = (idx - 1) >> 1;
                if (K[par] <= K[idx]) break;
                (K[par], K[idx]) = (K[idx], K[par]);
                (V[par], V[idx]) = (V[idx], V[par]);
                idx = par;
            }
        }
        public (long, int) Pop()
        {
            long tk = K[0]; int tv = V[0]; int n = --Len;
            if (n > 0)
            {
                K[0] = K[n]; V[0] = V[n]; int idx = 0;
                while (true)
                {
                    int l = idx * 2 + 1; if (l >= n) break;
                    int r = l + 1; int best = (r < n && K[r] < K[l]) ? r : l;
                    if (K[idx] <= K[best]) break;
                    (K[idx], K[best]) = (K[best], K[idx]);
                    (V[idx], V[best]) = (V[best], V[idx]);
                    idx = best;
                }
            }
            return (tk, tv);
        }
    }

    static ulong RunDijkstra(int vCount)
    {
        const int deg = 6;
        var to = new int[vCount * deg]; var wt = new long[vCount * deg];
        ulong st = 0x517CC1B727220A95UL;
        for (int u = 0; u < vCount; u++)
            for (int e = 0; e < deg; e++)
            {
                st = Xorshift64(st); to[u * deg + e] = (int)((st & 0x7FFFFFFFUL) % (ulong)vCount);
                st = Xorshift64(st); wt[u * deg + e] = (long)(((st & 0x7FFFFFFFUL) % 997UL) + 1UL);
            }
        const long Inf = 1_000_000_000_000L;
        var dist = new long[vCount]; var hp = new MinHeap();
        ulong h = FnvOffset;
        for (int sIdx = 0; sIdx < 4; sIdx++)
        {
            int src = (sIdx * (vCount / 4)) % vCount;
            Array.Fill(dist, Inf); dist[src] = 0; hp.Len = 0; hp.Push(0, src);
            while (hp.Len > 0)
            {
                var (d, cur) = hp.Pop();
                if (d <= dist[cur])
                {
                    int b = cur * deg;
                    for (int e = 0; e < deg; e++)
                    {
                        int nxt = to[b + e]; long nd = d + wt[b + e];
                        if (nd < dist[nxt]) { dist[nxt] = nd; hp.Push(nd, nxt); }
                    }
                }
            }
            for (int k = 0; k < vCount; k++) if (dist[k] < Inf) h = FnvMix(h, (ulong)dist[k]);
        }
        return h;
    }

    static ulong RunOnce() => RunSieve(200000) ^ RunMergeSort(65536) ^ RunDijkstra(2048);

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 5;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce();
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce();
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench02
{
    public static ulong SinkGuard;
    sealed class Tree(Tree? left, Tree? right, ulong val)
    {
        public readonly Tree? Left = left;
        public readonly Tree? Right = right;
        public readonly ulong Val = val;
    }

    sealed class Holder(Tree tree, string label, ulong rev)
    {
        public Tree Tree = tree;
        public string Label = label;
        public ulong Rev = rev;
    }

    static Tree MakeTree(int depth, ulong seed)
    {
        if (depth <= 0) return new Tree(null, null, seed);
        return new Tree(
            MakeTree(depth - 1, seed * 3UL + 1UL),
            MakeTree(depth - 1, seed * 5UL + 2UL),
            (seed ^ (ulong)depth) & 0xFFFFUL
        );
    }

    static ulong CheckTree(Tree t) =>
        t.Left is null ? t.Val : CheckTree(t.Left) - CheckTree(t.Right!) + t.Val;

    static ulong RunOnce(int maxDepth, int barrierRounds)
    {
        var stretch = MakeTree(maxDepth + 1, 7UL);
        ulong acc = CheckTree(stretch);
        var longLived = MakeTree(maxDepth, 13UL);

        for (int depth = 4; depth <= maxDepth; depth += 2)
        {
            int iters = 1 << (maxDepth - depth + 4);
            ulong chk = 0;
            for (int i = 0; i < iters; i++) chk += CheckTree(MakeTree(depth, (ulong)i));
            acc = acc * 31UL + chk;
        }

        const int numHolders = 2048;
        var holders = new Holder[numHolders];
        for (int i = 0; i < numHolders; i++) holders[i] = new Holder(MakeTree(3, (ulong)i), $"h_{i}", 0UL);
        ulong sink = 0;
        for (int p = 0; p < 16; p++) sink ^= CheckTree(MakeTree(11, (ulong)p));

        for (int r = 0; r < barrierRounds; r++)
        {
            string prefix = $"r{r}_k";
            for (int k = 0; k < 128; k++)
            {
                int idx = (r * 37 + k * 17) & (numHolders - 1);
                var h = holders[idx];
                h.Tree = MakeTree(4, (ulong)(r * 1000 + k));
                h.Label = prefix + k;
                h.Rev++;
            }
        }

        ulong hAcc = CheckTree(longLived);
        foreach (var h in holders)
            hAcc = hAcc * 33UL + CheckTree(h.Tree) + (ulong)h.Label.Length + h.Rev;
        Volatile.Write(ref SinkGuard, sink);
        return acc ^ hAcc;
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int maxDepth = args.Length > 2 ? int.Parse(args[2]) : 14;
        int barrierRounds = args.Length > 3 ? int.Parse(args[3]) : 120;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce(maxDepth, barrierRounds);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce(maxDepth, barrierRounds);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench03
{
    abstract record Json;
    sealed record JNull : Json { public static readonly JNull Instance = new(); }
    sealed record JBool(bool V) : Json;
    sealed record JInt(long V) : Json;
    sealed record JStr(string V) : Json;
    sealed record JArr(List<Json> Items) : Json;
    sealed record JObj(List<(string Key, Json Val)> Entries) : Json;

    sealed class Parser(byte[] src)
    {
        int _pos;
        void SkipWs()
        {
            while (_pos < src.Length)
            {
                byte c = src[_pos];
                if (c is (byte)' ' or (byte)'\t' or (byte)'\n' or (byte)'\r') _pos++;
                else break;
            }
        }
        string ParseStr()
        {
            _pos++;
            var buf = new List<byte>(32);
            while (_pos < src.Length)
            {
                byte c = src[_pos];
                if (c == '"') { _pos++; break; }
                if (c == '\\')
                {
                    _pos++;
                    byte e = src[_pos++];
                    buf.Add(e switch { (byte)'n' => (byte)'\n', (byte)'t' => (byte)'\t', (byte)'r' => (byte)'\r', _ => e });
                }
                else { buf.Add(c); _pos++; }
            }
            return Encoding.UTF8.GetString(System.Runtime.InteropServices.CollectionsMarshal.AsSpan(buf));
        }
        long ParseInt()
        {
            bool neg = false;
            if (_pos < src.Length && src[_pos] == '-') { neg = true; _pos++; }
            ulong n = 0;
            while (_pos < src.Length)
            {
                byte c = src[_pos];
                if (c >= '0' && c <= '9') { n = n * 10UL + (ulong)(c - '0'); _pos++; }
                else break;
            }
            return neg ? (long)(0UL - n) : (long)n;
        }
        public Json ParseValue()
        {
            SkipWs();
            byte c = src[_pos];
            if (c == '"') return new JStr(ParseStr());
            if (c == '[')
            {
                _pos++; SkipWs();
                var items = new List<Json>();
                if (_pos < src.Length && src[_pos] == ']') { _pos++; return new JArr(items); }
                while (true)
                {
                    items.Add(ParseValue());
                    SkipWs();
                    if (src[_pos] == ',') _pos++;
                    else { _pos++; break; }
                }
                return new JArr(items);
            }
            if (c == '{')
            {
                _pos++; SkipWs();
                var entries = new List<(string, Json)>();
                if (_pos < src.Length && src[_pos] == '}') { _pos++; return new JObj(entries); }
                while (true)
                {
                    SkipWs();
                    string k = ParseStr();
                    SkipWs(); _pos++; // ':'
                    var v = ParseValue();
                    int found = -1;
                    for (int i = 0; i < entries.Count; i++) if (entries[i].Item1 == k) { found = i; break; }
                    if (found >= 0) entries[found] = (k, v); else entries.Add((k, v));
                    SkipWs();
                    if (src[_pos] == ',') _pos++;
                    else { _pos++; break; }
                }
                return new JObj(entries);
            }
            if (c == 't') { _pos += 4; return new JBool(true); }
            if (c == 'f') { _pos += 5; return new JBool(false); }
            if (c == 'n') { _pos += 4; return JNull.Instance; }
            return new JInt(ParseInt());
        }
    }

    static Json Transform(Json j, long depth) => j switch
    {
        JNull => JNull.Instance,
        JBool b => new JBool(!b.V),
        JInt n => new JInt(unchecked(n.V * 3L + depth)),
        JStr s => s,
        JArr a => new JArr(a.Items.ConvertAll(x => Transform(x, depth + 1))),
        JObj o => new JObj(o.Entries.ConvertAll(e => (e.Key, Transform(e.Val, depth + 1)))),
        _ => j
    };

    static void WriteEscaped(StringBuilder sb, string s)
    {
        sb.Append('"');
        foreach (char c in s)
        {
            if (c == '"') sb.Append("\\\"");
            else if (c == '\\') sb.Append("\\\\");
            else if (c == '\n') sb.Append("\\n");
            else sb.Append(c);
        }
        sb.Append('"');
    }

    static void WriteJson(StringBuilder sb, Json j)
    {
        switch (j)
        {
            case JNull: sb.Append("null"); break;
            case JBool b: sb.Append(b.V ? "true" : "false"); break;
            case JInt n: sb.Append(n.V); break;
            case JStr s: WriteEscaped(sb, s.V); break;
            case JArr a:
                sb.Append('[');
                for (int i = 0; i < a.Items.Count; i++) { if (i > 0) sb.Append(','); WriteJson(sb, a.Items[i]); }
                sb.Append(']');
                break;
            case JObj o:
                sb.Append('{');
                for (int i = 0; i < o.Entries.Count; i++)
                {
                    if (i > 0) sb.Append(',');
                    WriteEscaped(sb, o.Entries[i].Key);
                    sb.Append(':');
                    WriteJson(sb, o.Entries[i].Val);
                }
                sb.Append('}');
                break;
        }
    }

    static ulong CountRunes(string s)
    {
        ulong cnt = 0;
        foreach (var _ in s.EnumerateRunes()) cnt++;
        return cnt;
    }

    static ulong CountRunesAndTags(Json j, HashSet<string> tags) => j switch
    {
        JNull => 1UL,
        JBool b => b.V ? 2UL : 3UL,
        JInt n => (ulong)(n.V & 255L),
        JStr s => AddAndCount(s.V, tags),
        JArr a => SumArr(a.Items, tags),
        JObj o => SumObj(o.Entries, tags),
        _ => 0UL
    };

    static ulong AddAndCount(string s, HashSet<string> tags) { tags.Add(s); return CountRunes(s); }
    static ulong SumArr(List<Json> items, HashSet<string> tags) { ulong s = 0; foreach (var v in items) s += CountRunesAndTags(v, tags); return s; }
    static ulong SumObj(List<(string Key, Json Val)> ents, HashSet<string> tags)
    {
        ulong s = 0;
        foreach (var e in ents) { s += CountRunes(e.Key); s += CountRunesAndTags(e.Val, tags); }
        return s;
    }

    static ulong Fnv1a(ReadOnlySpan<byte> b)
    {
        ulong h = 0xcbf29ce484222325UL;
        foreach (byte c in b) h = (h ^ c) * 1099511628211UL;
        return h;
    }

    readonly struct Bounce
    {
        public readonly bool IsDone; public readonly ulong Val; public readonly Func<Bounce>? Next;
        public Bounce(ulong val) { IsDone = true; Val = val; Next = null; }
        public Bounce(Func<Bounce> next) { IsDone = false; Val = 0; Next = next; }
    }
    static Bounce MutualA(ulong n, ulong acc) => n == 0 ? new Bounce(acc) : new Bounce(() => MutualB(n - 1, acc + n * 7UL));
    static Bounce MutualB(ulong n, ulong acc) => n == 0 ? new Bounce(acc) : new Bounce(() => MutualA(n - 1, acc ^ (n * 13UL)));
    static ulong Trampoline(Bounce b) { while (!b.IsDone) b = b.Next!(); return b.Val; }
    static ulong MutualIter(ulong n, ulong acc) => Trampoline(MutualA(n, acc));

    static byte[] BuildFixture(int nItems)
    {
        var sb = new StringBuilder(nItems * 140);
        sb.Append("{\"records\":[");
        for (int i = 0; i < nItems; i++)
        {
            if (i > 0) sb.Append(',');
            string tag = (i % 4) switch
            {
                0 => $"alpha_雪_{i % 16}",
                1 => $"beta_🚀_{i % 16}",
                2 => $"gamma_αβ_{i % 16}",
                _ => $"delta\\nquote\\\"_{i % 16}"
            };
            string flag = (i % 2 == 0) ? "true" : "false";
            sb.Append($"{{\"id\":{i},\"name\":\"{tag}\",\"active\":{flag},\"meta\":{{\"score\":{i * 17 - 500},\"nil\":null,\"nums\":[{i},{i + 1},{i * 2}]}}}}");
        }
        sb.Append("]}");
        return Encoding.UTF8.GetBytes(sb.ToString());
    }

    static ulong RunOnce(byte[] src, int reps, ulong trampSteps)
    {
        ulong acc = 0;
        var sb = new StringBuilder(src.Length);
        for (int i = 0; i < reps; i++)
        {
            var ast = new Parser(src).ParseValue();
            var ast2 = Transform(ast, 1);
            var tags = new HashSet<string>(128);
            ulong rcount = CountRunesAndTags(ast2, tags);
            sb.Clear();
            WriteJson(sb, ast2);
            ulong h = Fnv1a(Encoding.UTF8.GetBytes(sb.ToString()));
            acc = acc * 31UL + h + rcount + (ulong)tags.Count;
        }
        return acc ^ MutualIter(trampSteps, 17UL);
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int reps = args.Length > 2 ? int.Parse(args[2]) : 10;
        byte[] src = BuildFixture(250);
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce(src, reps, 10000UL);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce(src, reps, 10000UL);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench04
{
    static ulong Mix64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    static async Task<ulong> RunOnceAsync(ulong msgsPerProd, int cancelWaves)
    {
        var ch = Channel.CreateBounded<ulong>(new BoundedChannelOptions(64) { AllowSynchronousContinuations = true, SingleReader = false, SingleWriter = false, FullMode = BoundedChannelFullMode.Wait });
        var mu = new Lock();
        ulong totalCount = 0;
        long cancelled = 0;
        ulong totalXor = 0;

        var prodTasks = new Task[4];
        for (int pid = 0; pid < 4; pid++)
        {
            ulong id = (ulong)pid;
            prodTasks[pid] = Task.Run(async () =>
            {
                for (ulong i = 0; i < msgsPerProd; i++)
                    await ch.Writer.WriteAsync(Mix64(id * 1_000_000UL + i));
            });
        }
        var closeTask = Task.WhenAll(prodTasks).ContinueWith(_ => ch.Writer.Complete());

        var consTasks = new Task<ulong>[4];
        for (int c = 0; c < 4; c++)
        {
            consTasks[c] = Task.Run(async () =>
            {
                ulong lx = 0, lc = 0;
                await foreach (var v in ch.Reader.ReadAllAsync())
                {
                    lx ^= v;
                    lc++;
                    if ((lc & 15UL) == 0UL) { lock (mu) totalCount += 16UL; }
                }
                ulong rem = lc & 15UL;
                if (rem > 0) { lock (mu) totalCount += rem; }
                return lx;
            });
        }

        await closeTask;
        var xors = await Task.WhenAll(consTasks);
        foreach (var x in xors) totalXor ^= x;

        for (int w = 0; w < cancelWaves; w++)
        {
            using var cts = new CancellationTokenSource();
            var tcs = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var a = Task.Run(async () => { try { await tcs.Task.WaitAsync(cts.Token); } catch (OperationCanceledException) {} finally { Interlocked.Increment(ref cancelled); } });
            var b = Task.Run(async () => { try { await tcs.Task.WaitAsync(cts.Token); } catch (OperationCanceledException) {} finally { Interlocked.Increment(ref cancelled); } });
            cts.Cancel();
            await Task.WhenAll(a, b);
        }

        return totalXor ^ Mix64(totalCount) ^ Mix64((ulong)cancelled * 997UL);
    }

    public static async Task RunAsync(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 3;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        ulong msgsPerProd = args.Length > 2 ? ulong.Parse(args[2]) : 5000UL;
        int cancelWaves = args.Length > 3 ? int.Parse(args[3]) : 100;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = await RunOnceAsync(msgsPerProd, cancelWaves);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = await RunOnceAsync(msgsPerProd, cancelWaves);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench08
{
    static ulong SplitMix64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    static ulong ChunkKernel(int c)
    {
        ulong cu = (ulong)c;
        ulong i0 = SplitMix64(cu * 2UL + 1UL);
        ulong i1 = SplitMix64(cu * 2UL + 2UL);
        const ulong s0 = 0x9e3779b97f4a7c15UL;
        const ulong s1 = 0x517cc1b727220a95UL;
        double f0 = 0.5 + (c % 17) * 0.125;
        double f1 = 1.0 + (c % 13) * 0.25;
        const double m0 = 1.0001220703125;
        const double m1 = 0.9998779296875;
        const double a0 = 0.0078125;
        const double a1 = -0.00390625;
        for (int r = 0; r < 256; r++)
        {
            ulong ru = (ulong)r;
            i0 = (i0 + s0) ^ ru;
            i1 = (i1 + s1) ^ (ru * 3UL + 1UL);
            f0 = (f0 * m0) + a0;
            f1 = (f1 * m1) + a1;
        }
        ulong fb0 = BitConverter.DoubleToUInt64Bits(f0);
        ulong fb1 = BitConverter.DoubleToUInt64Bits(f1);
        return SplitMix64(i0 ^ i1 ^ fb0 ^ fb1 ^ cu);
    }

    static ulong RunOnce(int chunks)
    {
        int workers = Math.Max(1, Math.Min(chunks, Environment.ProcessorCount));
        var partials = new ulong[workers];
        Parallel.For(0, workers, w =>
        {
            int lo = (int)((long)chunks * w / workers);
            int hi = (int)((long)chunks * (w + 1) / workers);
            ulong acc = 0;
            for (int c = lo; c < hi; c++) acc ^= ChunkKernel(c);
            partials[w] = acc;
        });
        ulong total = 0;
        for (int w = 0; w < workers; w++) total ^= partials[w];
        return total;
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int chunks = args.Length > 2 ? int.Parse(args[2]) : 128;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce(chunks);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce(chunks);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench09
{
    static ulong SplitMix64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    static async Task<ulong> RunOnceAsync(int msgsPerProd)
    {
        var ch = Channel.CreateBounded<ulong>(new BoundedChannelOptions(256) { AllowSynchronousContinuations = true, SingleReader = false, SingleWriter = false, FullMode = BoundedChannelFullMode.Wait });
        long totalOps = 0;
        ulong accXor = 0;
        ulong accCnt = 0;
        var mu = new object();

        var prodTasks = new Task[4];
        for (int pid = 0; pid < 4; pid++)
        {
            ulong id = (ulong)pid;
            prodTasks[pid] = Task.Run(async () =>
            {
                for (int i = 0; i < msgsPerProd; i++)
                    await ch.Writer.WriteAsync(SplitMix64(id * 1_000_000UL + (ulong)i));
            });
        }
        var closeTask = Task.WhenAll(prodTasks).ContinueWith(_ => ch.Writer.Complete());

        var consTasks = new Task[4];
        for (int c = 0; c < 4; c++)
        {
            consTasks[c] = Task.Run(async () =>
            {
                ulong bx = 0;
                ulong bc = 0;
                await foreach (var v in ch.Reader.ReadAllAsync())
                {
                    Interlocked.Increment(ref totalOps);
                    bx ^= v;
                    bc++;
                    if (bc == 4)
                    {
                        lock (mu) { accXor ^= bx; accCnt += 4; }
                        bx = 0;
                        bc = 0;
                    }
                }
                if (bc > 0)
                {
                    lock (mu) { accXor ^= bx; accCnt += bc; }
                }
            });
        }

        await closeTask;
        await Task.WhenAll(consTasks);

        int waves = Math.Max(8, msgsPerProd / 250);
        long waveAtomic = 0;
        ulong waveXor = 0;
        for (int w = 0; w < waves; w++)
        {
            var wch = Channel.CreateBounded<ulong>(new BoundedChannelOptions(4) { AllowSynchronousContinuations = true, SingleReader = false, SingleWriter = false, FullMode = BoundedChannelFullMode.Wait });
            var wtasks = new Task[4];
            for (int t = 0; t < 4; t++)
            {
                ulong wv = (ulong)w;
                ulong tv = (ulong)t;
                wtasks[t] = Task.Run(async () =>
                {
                    for (int k = 0; k < 16; k++) Interlocked.Increment(ref waveAtomic);
                    await wch.Writer.WriteAsync(SplitMix64(wv * 17UL + tv));
                });
            }
            await Task.WhenAll(wtasks);
            wch.Writer.Complete();
            await foreach (var v in wch.Reader.ReadAllAsync()) waveXor ^= v;
        }

        return accXor ^ waveXor ^ SplitMix64((ulong)totalOps) ^ SplitMix64(accCnt * 31UL + (ulong)waveAtomic);
    }

    public static async Task RunAsync(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int msgsPerProd = args.Length > 2 ? int.Parse(args[2]) : 1000;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = await RunOnceAsync(msgsPerProd);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = await RunOnceAsync(msgsPerProd);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench10
{
    static ulong SplitMix64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    static async Task ReadExactAsync(NetworkStream ns, byte[] buf)
    {
        int off = 0;
        while (off < buf.Length)
        {
            int n = await ns.ReadAsync(buf.AsMemory(off, buf.Length - off));
            if (n <= 0) throw new IOException("unexpected eof");
            off += n;
        }
    }

    static async Task<ulong> RunOnceAsync(int conns, int reqs, int numFiles)
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start(Math.Max(64, conns));
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;

        var srvTask = Task.Run(async () =>
        {
            var handlers = new Task[conns];
            for (int i = 0; i < conns; i++)
            {
                var client = await listener.AcceptTcpClientAsync();
                handlers[i] = Task.Run(async () =>
                {
                    using (client)
                    {
                        client.NoDelay = true;
                        var ns = client.GetStream();
                        var buf = new byte[128];
                        for (int r = 0; r < reqs; r++)
                        {
                            await ReadExactAsync(ns, buf);
                            for (int w = 0; w < 16; w++)
                            {
                                ulong v = BinaryPrimitives.ReadUInt64LittleEndian(buf.AsSpan(w * 8, 8)) ^ 0x5a5a5a5a5a5a5a5aUL;
                                BinaryPrimitives.WriteUInt64LittleEndian(buf.AsSpan(w * 8, 8), v);
                            }
                            await ns.WriteAsync(buf);
                        }
                    }
                });
            }
            await Task.WhenAll(handlers);
        });

        var cliTasks = new Task<ulong>[conns];
        for (int cid = 0; cid < conns; cid++)
        {
            int id = cid;
            cliTasks[cid] = Task.Run(async () =>
            {
                using var client = new TcpClient();
                await client.ConnectAsync(IPAddress.Loopback, port);
                client.NoDelay = true;
                var ns = client.GetStream();
                var buf = new byte[128];
                ulong acc = 0;
                for (int r = 0; r < reqs; r++)
                {
                    for (int w = 0; w < 16; w++)
                    {
                        ulong v = SplitMix64(((ulong)id << 20) ^ ((ulong)r << 4) ^ (ulong)w);
                        BinaryPrimitives.WriteUInt64LittleEndian(buf.AsSpan(w * 8, 8), v);
                    }
                    await ns.WriteAsync(buf);
                    await ReadExactAsync(ns, buf);
                    for (int w = 0; w < 16; w++)
                        acc ^= BinaryPrimitives.ReadUInt64LittleEndian(buf.AsSpan(w * 8, 8));
                }
                return acc;
            });
        }

        var xors = await Task.WhenAll(cliTasks);
        await srvTask;
        listener.Stop();

        ulong netXor = 0;
        foreach (var x in xors) netXor ^= x;

        string dir = Path.Combine(Path.GetTempPath(), $"keel_bench10_{Environment.ProcessId}");
        Directory.CreateDirectory(dir);
        var page = new byte[4096];
        for (int f = 0; f < numFiles; f++)
        {
            for (int w = 0; w < 512; w++)
            {
                ulong v = SplitMix64(((ulong)f << 16) ^ (ulong)w ^ 0x1234UL);
                BinaryPrimitives.WriteUInt64LittleEndian(page.AsSpan(w * 8, 8), v);
            }
            await File.WriteAllBytesAsync(Path.Combine(dir, $"f_{f}.bin"), page);
        }
        ulong fsXor = 0;
        for (int f = 0; f < numFiles; f++)
        {
            string p = Path.Combine(dir, $"f_{f}.bin");
            var raw = await File.ReadAllBytesAsync(p);
            for (int w = 0; w < 512; w++)
                fsXor ^= SplitMix64(BinaryPrimitives.ReadUInt64LittleEndian(raw.AsSpan(w * 8, 8)));
            File.Delete(p);
        }
        Directory.Delete(dir);

        return netXor ^ fsXor ^ SplitMix64((ulong)conns * 1000003UL + (ulong)reqs * 1009UL + (ulong)numFiles);
    }

    public static async Task RunAsync(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int conns = args.Length > 2 ? int.Parse(args[2]) : 4;
        int reqs = args.Length > 3 ? int.Parse(args[3]) : 16;
        int files = args.Length > 4 ? int.Parse(args[4]) : 16;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = await RunOnceAsync(conns, reqs, files);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = await RunOnceAsync(conns, reqs, files);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench11
{
    static ulong SplitMix64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    static async Task ReadExactAsync(NetworkStream ns, byte[] buf)
    {
        int off = 0;
        while (off < buf.Length)
        {
            int n = await ns.ReadAsync(buf.AsMemory(off, buf.Length - off));
            if (n <= 0) throw new IOException("unexpected eof");
            off += n;
        }
    }

    static async Task<ulong> RunOnceAsync(int numTasks)
    {
        int sockTasks = Math.Max(1, numTasks / 4);
        int timerTasks = numTasks - sockTasks;

        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start(Math.Max(128, sockTasks));
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;

        var srvTask = Task.Run(async () =>
        {
            var handlers = new Task[sockTasks];
            for (int i = 0; i < sockTasks; i++)
            {
                var client = await listener.AcceptTcpClientAsync();
                handlers[i] = Task.Run(async () =>
                {
                    using (client)
                    {
                        client.NoDelay = true;
                        var ns = client.GetStream();
                        var buf = new byte[32];
                        for (int r = 0; r < 4; r++)
                        {
                            await ReadExactAsync(ns, buf);
                            for (int w = 0; w < 4; w++)
                            {
                                ulong v = BinaryPrimitives.ReadUInt64LittleEndian(buf.AsSpan(w * 8, 8)) ^ 0xa5a5a5a5a5a5a5a5UL;
                                BinaryPrimitives.WriteUInt64LittleEndian(buf.AsSpan(w * 8, 8), v);
                            }
                            await ns.WriteAsync(buf);
                        }
                    }
                });
            }
            await Task.WhenAll(handlers);
        });

        var cliTasks = new Task<ulong>[sockTasks];
        for (int cid = 0; cid < sockTasks; cid++)
        {
            int id = cid;
            cliTasks[cid] = Task.Run(async () =>
            {
                using var client = new TcpClient();
                await client.ConnectAsync(IPAddress.Loopback, port);
                client.NoDelay = true;
                var ns = client.GetStream();
                var buf = new byte[32];
                ulong acc = 0;
                for (int r = 0; r < 4; r++)
                {
                    for (int w = 0; w < 4; w++)
                    {
                        ulong v = SplitMix64(((ulong)id << 12) ^ ((ulong)r << 4) ^ (ulong)w ^ 0x77UL);
                        BinaryPrimitives.WriteUInt64LittleEndian(buf.AsSpan(w * 8, 8), v);
                    }
                    await ns.WriteAsync(buf);
                    await ReadExactAsync(ns, buf);
                    for (int w = 0; w < 4; w++)
                        acc ^= BinaryPrimitives.ReadUInt64LittleEndian(buf.AsSpan(w * 8, 8));
                }
                return acc;
            });
        }

        var ch = Channel.CreateUnbounded<ulong>(new UnboundedChannelOptions { AllowSynchronousContinuations = true, SingleReader = true, SingleWriter = false });
        var tTasks = new Task[timerTasks];
        for (int tid = 0; tid < timerTasks; tid++)
        {
            int id = tid;
            tTasks[tid] = Task.Run(async () =>
            {
                if (id % 16 == 0) await Task.Delay(1);
                else await Task.Delay(0);
                await ch.Writer.WriteAsync(SplitMix64((ulong)id * 131UL + 0x55UL));
            });
        }

        ulong timerXor = 0;
        for (int i = 0; i < timerTasks; i++) timerXor ^= await ch.Reader.ReadAsync();
        await Task.WhenAll(tTasks);

        var sxArr = await Task.WhenAll(cliTasks);
        await srvTask;
        listener.Stop();

        ulong sockXor = 0;
        foreach (var v in sxArr) sockXor ^= v;

        return sockXor ^ timerXor ^ SplitMix64((ulong)numTasks * 7919UL + 17UL);
    }

    public static async Task RunAsync(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int numTasks = args.Length > 2 ? int.Parse(args[2]) : 64;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = await RunOnceAsync(numTasks);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = await RunOnceAsync(numTasks);
            double ms = Stopwatch.GetElapsedTime(t0).TotalMilliseconds;
            Console.WriteLine($"RUN_MS={ms:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

