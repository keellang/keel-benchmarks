using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Numerics;
using System.Runtime.Intrinsics;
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
            case "12": Bench12.Run(rest); break;
            case "13": Bench13.Run(rest); break;
            case "14": await Bench14.RunAsync(rest); break;
            case "15": Bench15.Run(rest); break;
            case "16": Bench16.Run(rest); break;
            case "17": Bench17.Run(rest); break;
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

    static ulong ChunkKernel(int c, int rounds)
    {
        ulong cu = (ulong)c;
        var iv = Vector128.Create(SplitMix64(cu * 2UL + 1UL), SplitMix64(cu * 2UL + 2UL));
        var step = Vector128.Create(0x9e3779b97f4a7c15UL, 0x517cc1b727220a95UL);
        var mask = Vector128.Create(0UL, 1UL);
        var maskStep = Vector128.Create(1UL, 3UL);
        var fv = Vector128.Create(0.5 + (c % 17) * 0.125, 1.0 + (c % 13) * 0.25);
        var mul = Vector128.Create(1.0001220703125, 0.9998779296875);
        var add = Vector128.Create(0.0078125, -0.00390625);
        for (int r = 0; r < rounds; r++)
        {
            iv = Vector128.Xor(Vector128.Add(iv, step), mask);
            mask = Vector128.Add(mask, maskStep);
            fv = Vector128.Add(Vector128.Multiply(fv, mul), add);
        }
        ulong fb0 = BitConverter.DoubleToUInt64Bits(fv.GetElement(0));
        ulong fb1 = BitConverter.DoubleToUInt64Bits(fv.GetElement(1));
        return SplitMix64(iv.GetElement(0) ^ iv.GetElement(1) ^ fb0 ^ fb1 ^ cu);
    }

    static ulong RunOnce(int chunks, int rounds)
    {
        int workers = Math.Max(1, Math.Min(chunks, Environment.ProcessorCount));
        var partials = new ulong[workers];
        Parallel.For(0, workers, w =>
        {
            int lo = (int)((long)chunks * w / workers);
            int hi = (int)((long)chunks * (w + 1) / workers);
            ulong acc = 0;
            for (int c = lo; c < hi; c++) acc ^= ChunkKernel(c, rounds);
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
        int rounds = args.Length > 3 ? int.Parse(args[3]) : 256;
        ulong last = 0;
        for (int w = 0; w < warmup; w++) last = RunOnce(chunks, rounds);
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            last = RunOnce(chunks, rounds);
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

static class Bench12
{
    const ulong FnvOffset = 0xcbf29ce484222325UL;
    const ulong FnvPrime = 1099511628211UL;
    static ulong FnvMix(ulong h, ulong v) => (h ^ v) * FnvPrime;
    static ulong Sm64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    sealed class GraphNode(long tag, long a, long b, byte[] payload, GraphNode? next)
    {
        public readonly long Tag = tag, A = a, B = b;
        public readonly byte[] Payload = payload;
        public readonly GraphNode? Next = next;
    }

    static byte[] MakeBlob(ulong seed, int sizeBytes)
    {
        int nWords = sizeBytes / 8;
        var d = new byte[nWords * 8];
        for (int i = 0; i < nWords; i++)
            BinaryPrimitives.WriteUInt64LittleEndian(d.AsSpan(i * 8, 8), Sm64(seed * 131UL + (ulong)i));
        return d;
    }

    static GraphNode MakeChain(ulong seed, int depth, int blobBytes)
    {
        var cur = new GraphNode((long)(seed & 0xFFFFUL), (long)seed, (long)(seed * 3UL), MakeBlob(seed, blobBytes), null);
        for (int d = 1; d < depth; d++)
        {
            ulong s = seed + (ulong)d * 17UL;
            cur = new GraphNode((long)(s & 0xFFFFUL), (long)s, d, MakeBlob(s, 64), cur);
        }
        return cur;
    }

    static ulong HashNode(GraphNode n)
    {
        ulong h = FnvOffset;
        for (GraphNode? cur = n; cur != null; cur = cur.Next)
        {
            h = FnvMix(h, (ulong)cur.Tag);
            h = FnvMix(h, (ulong)cur.A);
            h = FnvMix(h, (ulong)cur.Payload.Length);
            if (cur.Payload.Length > 0)
            {
                h = FnvMix(h, cur.Payload[0]);
                h = FnvMix(h, cur.Payload[^1]);
            }
        }
        return h;
    }

    static ulong SurvivalPhase(int rounds, int items, int survivePct, int blobBytes)
    {
        const int ringCap = 256;
        var empty = new GraphNode(0, 0, 0, Array.Empty<byte>(), null);
        var ring = new GraphNode[ringCap];
        Array.Fill(ring, empty);
        long keepCount = 0;
        ulong h = FnvOffset;
        for (int r = 0; r < rounds; r++)
        {
            for (int i = 0; i < items; i++)
            {
                ulong seed = (ulong)r * 100003UL + (ulong)i * 37UL + (ulong)survivePct;
                int bsz = (i & 31) == 0 ? blobBytes : 128;
                var node = MakeChain(seed, 4, bsz);
                if (((i * 29 + r * 13) % 100) < survivePct)
                {
                    ring[keepCount & (ringCap - 1)] = node;
                    keepCount++;
                }
                else
                {
                    h = FnvMix(h, (ulong)node.Tag ^ (ulong)node.Payload.Length);
                }
            }
            if ((r & 3) == 3)
            {
                for (int s = 0; s < ringCap; s++)
                    if ((s & 1) == 0) ring[s] = empty;
            }
        }
        for (int j = 0; j < ringCap; j++) h = FnvMix(h, HashNode(ring[j]));
        return FnvMix(h, (ulong)keepCount);
    }

    sealed class Boxed(long val, long tag) { public readonly long Val = val, Tag = tag; }
    static int _sinkLen;

    static ulong RemsetPhase(int arrLen, int mutRounds)
    {
        var table = new Boxed[arrLen];
        for (int i = 0; i < arrLen; i++) table[i] = new Boxed(i, i & 255);
        for (int p = 0; p < 12; p++)
        {
            var tmp = MakeBlob((ulong)(p + 999), 4194304 / 16);
            Volatile.Write(ref _sinkLen, _sinkLen + tmp.Length);
        }
        ulong h = FnvOffset;
        for (int r = 0; r < mutRounds; r++)
        {
            int i1 = (r * 997 + 17) % arrLen;
            int i2 = (r * 1301 + 53) % arrLen;
            table[i1] = new Boxed(r * 3L + 1L, i1 & 255);
            table[i2] = new Boxed(r * 5L + 2L, i2 & 255);
            for (int k = 0; k < 32; k++)
            {
                var tr = MakeChain((ulong)(r * 1000 + k), 2, 16384);
                h = FnvMix(h, (ulong)tr.Tag);
            }
        }
        foreach (var item in table) h = FnvMix(h, (ulong)(item.Val ^ item.Tag));
        return h;
    }

    static ulong FatHandlePhase(int churnRounds)
    {
        byte[] buf = MakeBlob(424242UL, 16384);
        var mem = buf.AsMemory(512, 4096);
        long bias = mem.Span[0] + 7L;
        Func<long, long> nested = x =>
        {
            Func<long, long> inner = y => unchecked(y + bias);
            return inner(unchecked(x * 3L));
        };
        long acc = 0;
        for (int r = 0; r < churnRounds; r++)
        {
            var tmp = new long[64];
            for (int j = 0; j < 64; j++) tmp[j] = nested(r * 64L + j);
            acc = unchecked(acc + tmp.Length + tmp[0]);
        }
        ulong h = FnvMix(FnvOffset, (ulong)acc);
        var sp = mem.Span;
        for (int i = 0; i < sp.Length; i += 8) h = FnvMix(h, sp[i] + (ulong)i);
        return h;
    }

    static ulong MajorGcWavePhase(int waves, int waveBlobs, int blobBytes)
    {
        ulong h = FnvOffset;
        for (int w = 0; w < waves; w++)
        {
            var keep = new byte[waveBlobs][];
            for (int i = 0; i < waveBlobs; i++) keep[i] = MakeBlob((ulong)w * 10007UL + (ulong)i, blobBytes);
            foreach (var b in keep)
                if (b.Length > 0) h = FnvMix(h, (ulong)(b[0] ^ b[^1]) ^ (ulong)b.Length);
        }
        return h;
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 0;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int rounds = args.Length > 2 ? int.Parse(args[2]) : 12;
        int items = args.Length > 3 ? int.Parse(args[3]) : 256;
        int blobBytes = args.Length > 4 ? int.Parse(args[4]) : 65536;
        int remLen = args.Length > 5 ? int.Parse(args[5]) : 16384;
        int majorWaves = args.Length > 6 ? int.Parse(args[6]) : 4;
        int waveBlobs = args.Length > 7 ? int.Parse(args[7]) : 128;
        int waveBlobBytes = args.Length > 8 ? int.Parse(args[8]) : 131072;
        ulong last = 0;
        for (int w = 0; w < warmup; w++)
        {
            ulong h1 = SurvivalPhase(rounds, items, 1, blobBytes);
            ulong h2 = SurvivalPhase(rounds, items, 25, blobBytes);
            ulong h3 = SurvivalPhase(rounds, items, 75, blobBytes);
            ulong h4 = RemsetPhase(remLen, 40);
            ulong h5 = FatHandlePhase(200);
            ulong h6 = MajorGcWavePhase(majorWaves, waveBlobs, waveBlobBytes);
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(h1, h2), h3), h4), h5), h6);
        }
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp();
            ulong h1 = SurvivalPhase(rounds, items, 1, blobBytes);
            ulong h2 = SurvivalPhase(rounds, items, 25, blobBytes);
            ulong h3 = SurvivalPhase(rounds, items, 75, blobBytes);
            long t1 = Stopwatch.GetTimestamp();
            ulong h4 = RemsetPhase(remLen, 40);
            long t2 = Stopwatch.GetTimestamp();
            ulong h5 = FatHandlePhase(200);
            long t3 = Stopwatch.GetTimestamp();
            ulong h6 = MajorGcWavePhase(majorWaves, waveBlobs, waveBlobBytes);
            long t4 = Stopwatch.GetTimestamp();
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(h1, h2), h3), h4), h5), h6);
            Console.WriteLine($"PHASE_MS=survival={Stopwatch.GetElapsedTime(t0, t1).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=remset={Stopwatch.GetElapsedTime(t1, t2).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=fat_handle={Stopwatch.GetElapsedTime(t2, t3).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=major_waves={Stopwatch.GetElapsedTime(t3, t4).TotalMilliseconds:F6}");
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0, t4).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench13
{
    const ulong FnvOffset = 0xcbf29ce484222325UL;
    const ulong FnvPrime = 1099511628211UL;
    static ulong FnvMix(ulong h, ulong v) => (h ^ v) * FnvPrime;
    static ulong Sm64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    sealed class OrderedMap
    {
        public readonly LinkedList<(long K, long V)> List = new();
        readonly Dictionary<long, LinkedListNode<(long K, long V)>> _idx = new();
        public void Insert(long k, long v)
        {
            if (_idx.TryGetValue(k, out var node)) { node.Value = (k, v); return; }
            _idx[k] = List.AddLast((k, v));
        }
        public bool Remove(long k, out long val)
        {
            if (_idx.Remove(k, out var node)) { val = node.Value.V; List.Remove(node); return true; }
            val = 0; return false;
        }
        public bool TryGet(long k, out long val)
        {
            if (_idx.TryGetValue(k, out var node)) { val = node.Value.V; return true; }
            val = 0; return false;
        }
        public OrderedMap Clone()
        {
            var d = new OrderedMap();
            foreach (var kv in List) d.Insert(kv.K, kv.V);
            return d;
        }
        public int Count => _idx.Count;
    }

    static ulong ChurnPhase(long n, long ops)
    {
        var m = new OrderedMap();
        for (long i = 0; i < n; i++) m.Insert(i, unchecked((long)Sm64((ulong)i)));
        ulong h = FnvOffset;
        long nextKey = n;
        for (long step = 0; step < ops; step++)
        {
            long rmKey = (long)((Sm64((ulong)step) & 0x7FFFFFFFUL) % (ulong)nextKey);
            h = FnvMix(h, m.Remove(rmKey, out long old) ? (ulong)old : unchecked((ulong)-1L));
            m.Insert(nextKey, unchecked((long)Sm64((ulong)(nextKey ^ step))));
            nextKey++;
        }
        h = FnvMix(h, (ulong)m.Count);
        foreach (var kv in m.List) h = FnvMix(FnvMix(h, (ulong)kv.K), (ulong)kv.V);
        return h;
    }

    static ulong LookupMissPhase(long n, long queries)
    {
        var m = new Dictionary<string, long>((int)n * 2);
        for (long i = 0; i < n; i++) m[$"key_{i}"] = unchecked(i * 17L);
        ulong h = FnvOffset;
        for (long q = 0; q < queries; q++)
        {
            string k = (q & 1) == 0 ? $"key_{(Sm64((ulong)q) & 0x7FFFFFFFUL) % (ulong)n}" : $"miss_{q}";
            h = FnvMix(h, m.TryGetValue(k, out long v) ? (ulong)v : 0x55UL);
        }
        return h;
    }

    static ulong SnapshotCowPhase(long n, long mutCount)
    {
        var m = new OrderedMap();
        for (long i = 0; i < n; i++) m.Insert(i, unchecked(i * 31L));
        ulong h = FnvOffset;
        for (long k = 0; k < mutCount; k++)
        {
            var snap = m.Clone();
            long target = (k * 37L) % n;
            m.Insert(target, unchecked(k * 131L));
            h = FnvMix(h, snap.TryGet(target, out long v) ? (ulong)v : unchecked((ulong)-7L));
        }
        return m.TryGet(0, out long v0) ? FnvMix(h, (ulong)v0) : h;
    }

    readonly record struct NomKey(long Hi, long Lo);

    static ulong NominalAndTuplePhase(long n)
    {
        var tm = new Dictionary<(long, string), long>((int)n * 2);
        var nm = new Dictionary<NomKey, long>((int)n * 2);
        for (long i = 0; i < n; i++)
        {
            tm[(i & 63L, $"t_{i}")] = i;
            nm[new NomKey(i / 64L, i % 64L)] = unchecked(i * 7L);
        }
        ulong h = FnvOffset;
        for (long j = 0; j < n; j++)
        {
            if (tm.TryGetValue((j & 63L, $"t_{j}"), out long tv)) h = FnvMix(h, (ulong)tv);
            if (nm.TryGetValue(new NomKey(j / 64L, j % 64L), out long nv)) h = FnvMix(h, (ulong)nv);
        }
        return h;
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 0;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        long n = args.Length > 2 ? long.Parse(args[2]) : 1024;
        long ops = args.Length > 3 ? long.Parse(args[3]) : 2048;
        long cowIters = args.Length > 4 ? long.Parse(args[4]) : 8;
        long ntN = Math.Min(n, 1024L);
        ulong last = 0;
        for (int w = 0; w < warmup; w++)
        {
            ulong h1 = ChurnPhase(n, ops), h2 = LookupMissPhase(n, ops), h3 = SnapshotCowPhase(n, cowIters), h4 = NominalAndTuplePhase(ntN);
            last = FnvMix(FnvMix(FnvMix(h1, h2), h3), h4);
        }
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp(); ulong h1 = ChurnPhase(n, ops);
            long t1 = Stopwatch.GetTimestamp(); ulong h2 = LookupMissPhase(n, ops);
            long t2 = Stopwatch.GetTimestamp(); ulong h3 = SnapshotCowPhase(n, cowIters);
            long t3 = Stopwatch.GetTimestamp(); ulong h4 = NominalAndTuplePhase(ntN);
            long t4 = Stopwatch.GetTimestamp();
            last = FnvMix(FnvMix(FnvMix(h1, h2), h3), h4);
            Console.WriteLine($"PHASE_MS=churn={Stopwatch.GetElapsedTime(t0, t1).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=lookup_miss={Stopwatch.GetElapsedTime(t1, t2).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=snapshot_cow={Stopwatch.GetElapsedTime(t2, t3).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=nom_tuple={Stopwatch.GetElapsedTime(t3, t4).TotalMilliseconds:F6}");
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0, t4).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench14
{
    static ulong Sm64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    static async Task<ulong> PipelinePhaseAsync(int numProds, int numCons, int totalMsgs, int window, bool slowCons)
    {
        var ch = Channel.CreateUnbounded<ulong>(new UnboundedChannelOptions { AllowSynchronousContinuations = false });
        var credits = Channel.CreateUnbounded<byte>(new UnboundedChannelOptions { AllowSynchronousContinuations = false });
        for (int i = 0; i < window; i++) await credits.Writer.WriteAsync(1);
        int doneProds = 0;
        long recvCnt = 0;
        object sumMu = new();
        ulong recvSum = 0, recvSq = 0;

        var prods = new Task[numProds];
        for (int p = 0; p < numProds; p++)
        {
            int pid = p;
            prods[p] = Task.Run(async () =>
            {
                for (int idx = pid; idx < totalMsgs; idx += numProds)
                {
                    try { await credits.Reader.ReadAsync(); }
                    catch (ChannelClosedException) { break; }
                    await ch.Writer.WriteAsync(Sm64((ulong)idx * 17UL + 1UL));
                }
                if (Interlocked.Increment(ref doneProds) == numProds) ch.Writer.TryComplete();
            });
        }
        var cons = new Task[numCons];
        for (int c = 0; c < numCons; c++)
        {
            int cid = c;
            cons[c] = Task.Run(async () =>
            {
                long lc = 0; ulong ls = 0, lsq = 0;
                await foreach (ulong v in ch.Reader.ReadAllAsync())
                {
                    ulong w = v;
                    if (slowCons && cid == 0)
                        for (int s = 0; s < 16; s++) w = Sm64(w);
                    lc++; ls = unchecked(ls + v); lsq = unchecked(lsq + v * v);
                    if ((w & 1024UL) == ~0UL) throw new Exception("impossible");
                    await credits.Writer.WriteAsync(1);
                }
                Interlocked.Add(ref recvCnt, lc);
                lock (sumMu) { recvSum = unchecked(recvSum + ls); recvSq = unchecked(recvSq + lsq); }
            });
        }
        await Task.WhenAll(prods);
        await Task.WhenAll(cons);
        credits.Writer.TryComplete();
        if (recvCnt != totalMsgs) throw new Exception($"count mismatch: {recvCnt}");
        return unchecked(Sm64((ulong)recvCnt) + recvSum + recvSq * 3UL);
    }

    static async Task<ulong> CancelStormPhaseAsync(int waves, int tpw)
    {
        long defers = 0;
        for (int w = 0; w < waves; w++)
        {
            var gate = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var ts = new Task[tpw];
            for (int t = 0; t < tpw; t++)
            {
                ts[t] = Task.Run(async () =>
                {
                    try { await gate.Task; }
                    finally { Interlocked.Increment(ref defers); }
                });
            }
            gate.TrySetResult();
            await Task.WhenAll(ts);
        }
        if (defers != (long)waves * tpw) throw new Exception("defer mismatch");
        return Sm64((ulong)defers * 997UL + (ulong)waves);
    }

    public static async Task RunAsync(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 0;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int total = args.Length > 2 ? int.Parse(args[2]) : 4096;
        int window = args.Length > 3 ? int.Parse(args[3]) : 64;
        int waves = args.Length > 4 ? int.Parse(args[4]) : 50;
        ulong last = 0;
        for (int w = 0; w < warmup; w++)
        {
            ulong h1 = await PipelinePhaseAsync(8, 8, total, window, false);
            ulong h2 = await PipelinePhaseAsync(8, 8, total / 2, window, true);
            ulong h3 = await CancelStormPhaseAsync(waves, 8);
            last = unchecked(Sm64(h1) + Sm64(h2) * 3UL + h3);
        }
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp(); ulong h1 = await PipelinePhaseAsync(8, 8, total, window, false);
            long t1 = Stopwatch.GetTimestamp(); ulong h2 = await PipelinePhaseAsync(8, 8, total / 2, window, true);
            long t2 = Stopwatch.GetTimestamp(); ulong h3 = await CancelStormPhaseAsync(waves, 8);
            long t3 = Stopwatch.GetTimestamp();
            last = unchecked(Sm64(h1) + Sm64(h2) * 3UL + h3);
            Console.WriteLine($"PHASE_MS=balanced={Stopwatch.GetElapsedTime(t0, t1).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=slow_cons={Stopwatch.GetElapsedTime(t1, t2).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=cancel_storm={Stopwatch.GetElapsedTime(t2, t3).TotalMilliseconds:F6}");
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0, t3).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench15
{
    const ulong FnvOffset = 0xcbf29ce484222325UL;
    const ulong FnvPrime = 1099511628211UL;
    static ulong FnvMix(ulong h, ulong v) => (h ^ v) * FnvPrime;
    static ulong Sm64(ulong x)
    {
        ulong z = x + 0x9e3779b97f4a7c15UL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }
    static ulong KForward(long[] a, long[] b, int n) { ulong acc = 0; for (int i = 0; i < n; i++) acc = unchecked(acc + (ulong)(a[i] + b[i])); return acc; }
    static ulong KReverse(long[] a, long[] b, int n) { ulong acc = 0; for (int i = n - 1; i >= 0; i--) acc = unchecked(acc + (ulong)(a[i] + b[i])); return acc; }
    static ulong KStride2(long[] a, long[] b, int n) { ulong acc = 0; for (int i = 0; i < n; i += 2) acc = unchecked(acc + (ulong)(a[i] + b[i])); return acc; }
    static ulong KOffset(long[] a, long[] b, int n) { ulong acc = 0; for (int i = 0; i < n - 1; i++) acc = unchecked(acc + (ulong)(a[i + 1] - b[i])); return acc; }
    static ulong KConditional(long[] a, long[] b, int n) { ulong acc = 0; for (int i = 0; i < n; i++) acc = unchecked(acc + (ulong)(a[i] > b[i] ? a[i] - b[i] : b[i] - a[i])); return acc; }
    static ulong KFlat2D(long[] a, int rows, int cols)
    {
        ulong acc = 0;
        for (int r = 0; r < rows; r++)
        {
            int b = r * cols;
            for (int c = 0; c < cols; c++) acc = unchecked(acc + (ulong)a[b + c] * (ulong)(r + 1));
        }
        return acc;
    }
    static ulong KSimdStream(byte[] buf)
    {
        ulong acc = 0;
        int off = 0;
        if (System.Runtime.Intrinsics.X86.Sse2.IsSupported)
        {
            var bias = Vector128.Create((byte)3);
            var zero = Vector128<byte>.Zero;
            for (; off + 16 <= buf.Length; off += 16)
            {
                var v = System.Runtime.Intrinsics.X86.Sse2.AddSaturate(Vector128.LoadUnsafe(ref buf[off]), bias);
                var s = System.Runtime.Intrinsics.X86.Sse2.SumAbsoluteDifferences(v, zero).AsUInt64();
                acc += s.GetElement(0) + s.GetElement(1);
            }
            return acc;
        }
        for (; off + 16 <= buf.Length; off += 16)
        {
            for (int k = 0; k < 16; k++)
            {
                int x = buf[off + k] + 3;
                acc += (ulong)(x > 255 ? 255 : x);
            }
        }
        return acc;
    }

    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int n = args.Length > 2 ? int.Parse(args[2]) : 65536;
        int reps = args.Length > 3 ? int.Parse(args[3]) : 8;
        int cols = 64, rows = n / cols;
        var a = new long[n]; var b = new long[n]; var sb = new byte[n];
        for (int i = 0; i < n; i++) { a[i] = (long)(Sm64(101UL + (ulong)i) & 0xFFFFUL); b[i] = (long)(Sm64(202UL + (ulong)i) & 0xFFFFUL); sb[i] = (byte)(Sm64((ulong)i) & 255UL); }
        ulong last = 0;
        for (int w = 0; w < warmup; w++)
        {
            ulong s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
            for (int k = 0; k < reps; k++) { s1 += KForward(a, b, n); s2 += KReverse(a, b, n); s3 += KStride2(a, b, n); s4 += KOffset(a, b, n); s5 += KConditional(a, b, n); s6 += KFlat2D(a, rows, cols); s7 += KSimdStream(sb); }
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvOffset, s1), s2), s3), s4), s5), s6), s7);
        }
        for (int r = 0; r < runs; r++)
        {
            ulong s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
            long t0 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s1 += KForward(a, b, n);
            long t1 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s2 += KReverse(a, b, n);
            long t2 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s3 += KStride2(a, b, n);
            long t3 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s4 += KOffset(a, b, n);
            long t4 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s5 += KConditional(a, b, n);
            long t5 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s6 += KFlat2D(a, rows, cols);
            long t6 = Stopwatch.GetTimestamp(); for (int k = 0; k < reps; k++) s7 += KSimdStream(sb);
            long t7 = Stopwatch.GetTimestamp();
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvOffset, s1), s2), s3), s4), s5), s6), s7);
            Console.WriteLine($"PHASE_MS=forward={Stopwatch.GetElapsedTime(t0, t1).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=reverse={Stopwatch.GetElapsedTime(t1, t2).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=stride2={Stopwatch.GetElapsedTime(t2, t3).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=offset={Stopwatch.GetElapsedTime(t3, t4).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=conditional={Stopwatch.GetElapsedTime(t4, t5).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=flat2d={Stopwatch.GetElapsedTime(t5, t6).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=simd_stream={Stopwatch.GetElapsedTime(t6, t7).TotalMilliseconds:F6}");
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0, t7).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench16
{
    const ulong FnvOffset = 0xcbf29ce484222325UL;
    const ulong FnvPrime = 1099511628211UL;
    static ulong FnvMix(ulong h, ulong v) => (h ^ v) * FnvPrime;
    static ulong Burn(long seed, long iters)
    {
        ulong z = unchecked((ulong)seed + 0x9e3779b97f4a7c15UL);
        for (long i = 0; i < iters; i++)
        {
            z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
            z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
            z = z ^ (z >> 31);
        }
        return z;
    }
    static long[] BuildCosts(int n, long baseIters, int mode)
    {
        long total = n * baseIters;
        int heavyN = mode == 1 ? (n + 9) / 10 : (mode == 2 ? Math.Min(n, 4) : n);
        int lightN = n - heavyN;
        long heavyTotal = mode == 1 ? (total * 55L) / 100L : (mode == 2 ? (total * 75L) / 100L : total);
        long lightTotal = total - heavyTotal;
        long hEach = heavyN > 0 ? heavyTotal / heavyN : 1L;
        long lEach = lightN > 0 ? lightTotal / lightN : 1L;
        long rem = total - (hEach * heavyN + lEach * lightN);
        var outArr = new long[n];
        for (int i = 0; i < n; i++)
        {
            long raw = i < heavyN ? hEach : lEach;
            long c = i == 0 ? raw + rem : raw;
            outArr[i] = Math.Max(1L, c);
        }
        return outArr;
    }
    static ulong RunFlat(long[] costs)
    {
        var outArr = new ulong[costs.Length];
        Parallel.For(0, costs.Length, i => outArr[i] = Burn(i, costs[i]));
        ulong h = FnvOffset;
        foreach (ulong v in outArr) h = FnvMix(h, v);
        return h;
    }
    static ulong RunNested(int groups, int innerN, long baseIters)
    {
        var outArr = new ulong[groups];
        Parallel.For(0, groups, g =>
        {
            ulong sum = 0;
            for (int x = 0; x < innerN; x++) sum = unchecked(sum + Burn(g * 1000L + x, baseIters));
            outArr[g] = sum;
        });
        ulong h = FnvOffset;
        foreach (ulong v in outArr) h = FnvMix(h, v);
        return h;
    }
    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int n = args.Length > 2 ? int.Parse(args[2]) : 256;
        long baseIters = args.Length > 3 ? long.Parse(args[3]) : 64;
        var cUnif = BuildCosts(n, baseIters, 0);
        var cMod = BuildCosts(n, baseIters, 1);
        var cHeavy = BuildCosts(n, baseIters, 2);
        int groups = 16, innerN = Math.Max(16, n / 16);
        ulong last = 0;
        for (int w = 0; w < warmup; w++)
        {
            ulong h1 = RunFlat(cUnif), h2 = RunFlat(cMod), h3 = RunFlat(cHeavy), h4 = RunNested(groups, innerN, baseIters);
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvOffset, h1), h2), h3), h4);
        }
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp(); ulong h1 = RunFlat(cUnif);
            long t1 = Stopwatch.GetTimestamp(); ulong h2 = RunFlat(cMod);
            long t2 = Stopwatch.GetTimestamp(); ulong h3 = RunFlat(cHeavy);
            long t3 = Stopwatch.GetTimestamp(); ulong h4 = RunNested(groups, innerN, baseIters);
            long t4 = Stopwatch.GetTimestamp();
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvOffset, h1), h2), h3), h4);
            Console.WriteLine($"PHASE_MS=uniform={Stopwatch.GetElapsedTime(t0, t1).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=mod_skew={Stopwatch.GetElapsedTime(t1, t2).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=heavy_skew={Stopwatch.GetElapsedTime(t2, t3).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=nested={Stopwatch.GetElapsedTime(t3, t4).TotalMilliseconds:F6}");
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0, t4).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

static class Bench17
{
    const ulong FnvOffset = 0xcbf29ce484222325UL;
    const ulong FnvPrime = 1099511628211UL;
    static ulong FnvMix(ulong h, ulong v) => (h ^ v) * FnvPrime;
    static ulong DirectStep(ulong x, ulong k) => unchecked((x * (k + 3UL) + (x >> 2)) ^ (k * 17UL));
    static ulong PhaseDirect(int n) { ulong acc = 17; for (int i = 0; i < n; i++) acc = DirectStep(acc, (ulong)i); return acc; }
    static Func<ulong, ulong> MakeAdderClosure(ulong b) { ulong bias = unchecked(b * 7UL + 3UL); return x => unchecked((x * 3UL + bias) ^ (x >> 1)); }
    static ulong PhaseClosure(int n) { var f = MakeAdderClosure(11UL); ulong acc = 17; for (int i = 0; i < n; i++) acc = f(unchecked(acc + (ulong)(i & 255))); return acc; }
    static ulong PhaseMegamorphic(int n)
    {
        Func<ulong, ulong, ulong>[] tbl =
        [
            (a, b) => unchecked(a + b * 3UL),
            (a, b) => unchecked((a ^ b) * 5UL + 1UL),
            (a, b) => unchecked(a - b + (a >> 3)),
            (a, b) => unchecked((a * 7UL) ^ (b + 13UL)),
            (a, b) => unchecked((a + 19UL) ^ (b * 11UL)),
            (a, b) => unchecked((a + (b >> 1)) * 9UL),
            (a, b) => unchecked((a ^ (b << 2)) + 29UL),
            (a, b) => unchecked(a * 13UL - b * 2UL),
        ];
        ulong acc = 17; for (int i = 0; i < n; i++) acc = tbl[i & 7](acc, (ulong)i); return acc;
    }
    sealed class LowFreqErr : Exception { }
    static readonly LowFreqErr ErrInst = new();
    static ulong CleanupWork(ulong x, bool doPanic, ref long counter)
    {
        try { if (doPanic) throw ErrInst; return unchecked(x * 5UL + 1UL); }
        finally { Interlocked.Increment(ref counter); }
    }
    static ulong PhaseCleanup(int n, int errPeriod)
    {
        long c = 0, errs = 0; ulong acc = 17;
        for (int i = 0; i < n; i++)
        {
            if (errPeriod > 0 && (i % errPeriod) == 0)
            {
                try { acc = CleanupWork(acc, true, ref c); }
                catch (LowFreqErr) { errs++; acc = unchecked(acc + (ulong)i); }
            }
            else acc = CleanupWork(acc, false, ref c);
        }
        return FnvMix(FnvMix(acc, (ulong)c), (ulong)errs);
    }
    static ulong EvenF(int n, ulong k1, ulong k2) => n == 0 ? k1 : unchecked(OddF(n - 1, k1, k2) + (ulong)n);
    static ulong OddF(int n, ulong k1, ulong k2) => n == 0 ? k2 : (EvenF(n - 1, k1, k2) ^ (ulong)n);
    static ulong PhaseMutual(int iters)
    {
        ulong acc = 0;
        for (int i = 0; i < iters; i++) { ulong s = (ulong)(i & 63); acc = FnvMix(acc, unchecked(EvenF(120, s + 3UL, s * 5UL) + OddF(119, s + 3UL, s * 5UL))); }
        return acc;
    }
    public static void Run(string[] args)
    {
        int warmup = args.Length > 0 ? int.Parse(args[0]) : 1;
        int runs = args.Length > 1 ? int.Parse(args[1]) : 3;
        int n = args.Length > 2 ? int.Parse(args[2]) : 50000;
        int errN = n / 10, mutIters = n / 50;
        ulong last = 0;
        for (int w = 0; w < warmup; w++)
        {
            ulong h1 = PhaseDirect(n), h2 = PhaseClosure(n), h3 = PhaseMegamorphic(n), h4 = PhaseCleanup(errN, 100), h5 = PhaseMutual(mutIters);
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvOffset, h1), h2), h3), h4), h5);
        }
        for (int r = 0; r < runs; r++)
        {
            long t0 = Stopwatch.GetTimestamp(); ulong h1 = PhaseDirect(n);
            long t1 = Stopwatch.GetTimestamp(); ulong h2 = PhaseClosure(n);
            long t2 = Stopwatch.GetTimestamp(); ulong h3 = PhaseMegamorphic(n);
            long t3 = Stopwatch.GetTimestamp(); ulong h4 = PhaseCleanup(errN, 100);
            long t4 = Stopwatch.GetTimestamp(); ulong h5 = PhaseMutual(mutIters);
            long t5 = Stopwatch.GetTimestamp();
            last = FnvMix(FnvMix(FnvMix(FnvMix(FnvMix(FnvOffset, h1), h2), h3), h4), h5);
            Console.WriteLine($"PHASE_MS=direct={Stopwatch.GetElapsedTime(t0, t1).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=closure={Stopwatch.GetElapsedTime(t1, t2).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=megamorphic={Stopwatch.GetElapsedTime(t2, t3).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=cleanup={Stopwatch.GetElapsedTime(t3, t4).TotalMilliseconds:F6}");
            Console.WriteLine($"PHASE_MS=mutual={Stopwatch.GetElapsedTime(t4, t5).TotalMilliseconds:F6}");
            Console.WriteLine($"RUN_MS={Stopwatch.GetElapsedTime(t0, t5).TotalMilliseconds:F6}");
        }
        Console.WriteLine($"CHECKSUM={last:x16}");
    }
}

