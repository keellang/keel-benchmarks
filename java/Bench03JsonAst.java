import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.*;

public final class Bench03JsonAst {
    sealed interface Json permits JNull, JBool, JInt, JStr, JArr, JObj {}
    record JNull() implements Json {}
    record JBool(boolean v) implements Json {}
    record JInt(long v) implements Json {}
    record JStr(String v) implements Json {}
    record JArr(List<Json> items) implements Json {}
    record JObj(LinkedHashMap<String, Json> fields) implements Json {}

    private static final JNull NULL = new JNull();

    private static final class Parser {
        final byte[] src;
        int pos = 0;
        Parser(byte[] src) { this.src = src; }

        void skipWs() {
            while (pos < src.length) {
                byte c = src[pos];
                if (c == ' ' || c == '\t' || c == '\n' || c == '\r') pos++;
                else break;
            }
        }

        String parseStr() {
            pos++;
            ByteArrayOutputStream out = new ByteArrayOutputStream(32);
            while (pos < src.length) {
                byte c = src[pos];
                if (c == '"') { pos++; break; }
                if (c == '\\') {
                    pos++;
                    byte e = src[pos++];
                    if (e == 'n') out.write('\n');
                    else if (e == 't') out.write('\t');
                    else if (e == 'r') out.write('\r');
                    else out.write(e);
                } else {
                    out.write(c);
                    pos++;
                }
            }
            return out.toString(StandardCharsets.UTF_8);
        }

        long parseInt() {
            boolean neg = false;
            if (pos < src.length && src[pos] == '-') { neg = true; pos++; }
            long n = 0L;
            while (pos < src.length) {
                byte c = src[pos];
                if (c >= '0' && c <= '9') { n = n * 10L + (c - '0'); pos++; }
                else break;
            }
            return neg ? -n : n;
        }

        Json parseValue() {
            skipWs();
            byte c = src[pos];
            if (c == '"') return new JStr(parseStr());
            if (c == '[') {
                pos++;
                skipWs();
                if (pos < src.length && src[pos] == ']') { pos++; return new JArr(List.of()); }
                ArrayList<Json> items = new ArrayList<>();
                while (true) {
                    items.add(parseValue());
                    skipWs();
                    if (src[pos] == ',') pos++;
                    else { pos++; break; }
                }
                return new JArr(items);
            }
            if (c == '{') {
                pos++;
                skipWs();
                if (pos < src.length && src[pos] == '}') { pos++; return new JObj(new LinkedHashMap<>()); }
                LinkedHashMap<String, Json> m = new LinkedHashMap<>();
                while (true) {
                    skipWs();
                    String k = parseStr();
                    skipWs();
                    pos++; // ':'
                    m.put(k, parseValue());
                    skipWs();
                    if (src[pos] == ',') pos++;
                    else { pos++; break; }
                }
                return new JObj(m);
            }
            if (c == 't') { pos += 4; return new JBool(true); }
            if (c == 'f') { pos += 5; return new JBool(false); }
            if (c == 'n') { pos += 4; return NULL; }
            return new JInt(parseInt());
        }
    }

    private static Json transform(Json j, long depth) {
        return switch (j) {
            case JNull n -> NULL;
            case JBool(boolean b) -> new JBool(!b);
            case JInt(long n) -> new JInt(n * 3L + depth);
            case JStr s -> s;
            case JArr(List<Json> items) -> {
                ArrayList<Json> out = new ArrayList<>(items.size());
                for (Json item : items) out.add(transform(item, depth + 1));
                yield new JArr(out);
            }
            case JObj(LinkedHashMap<String, Json> fields) -> {
                LinkedHashMap<String, Json> out = new LinkedHashMap<>(fields.size() * 2);
                for (var e : fields.entrySet()) out.put(e.getKey(), transform(e.getValue(), depth + 1));
                yield new JObj(out);
            }
        };
    }

    private static void writeEscaped(StringBuilder sb, String s) {
        sb.append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"') sb.append("\\\"");
            else if (c == '\\') sb.append("\\\\");
            else if (c == '\n') sb.append("\\n");
            else sb.append(c);
        }
        sb.append('"');
    }

    private static void writeJson(StringBuilder sb, Json j) {
        switch (j) {
            case JNull _ -> sb.append("null");
            case JBool(boolean b) -> sb.append(b ? "true" : "false");
            case JInt(long n) -> sb.append(n);
            case JStr(String s) -> writeEscaped(sb, s);
            case JArr(List<Json> items) -> {
                sb.append('[');
                for (int i = 0; i < items.size(); i++) {
                    if (i > 0) sb.append(',');
                    writeJson(sb, items.get(i));
                }
                sb.append(']');
            }
            case JObj(LinkedHashMap<String, Json> fields) -> {
                sb.append('{');
                boolean first = true;
                for (var e : fields.entrySet()) {
                    if (!first) sb.append(',');
                    first = false;
                    writeEscaped(sb, e.getKey());
                    sb.append(':');
                    writeJson(sb, e.getValue());
                }
                sb.append('}');
            }
        }
    }

    private static long countRunesAndTags(Json j, HashSet<String> tags) {
        return switch (j) {
            case JNull _ -> 1L;
            case JBool(boolean b) -> b ? 2L : 3L;
            case JInt(long n) -> n & 255L;
            case JStr(String s) -> {
                tags.add(s);
                yield s.codePointCount(0, s.length());
            }
            case JArr(List<Json> items) -> {
                long sum = 0L;
                for (Json v : items) sum += countRunesAndTags(v, tags);
                yield sum;
            }
            case JObj(LinkedHashMap<String, Json> fields) -> {
                long sum = 0L;
                for (var e : fields.entrySet()) {
                    String k = e.getKey();
                    sum += k.codePointCount(0, k.length());
                    sum += countRunesAndTags(e.getValue(), tags);
                }
                yield sum;
            }
        };
    }

    private static long fnv1a(byte[] b) {
        long h = 0xcbf29ce484222325L;
        for (byte c : b) h = (h ^ (c & 0xFFL)) * 1099511628211L;
        return h;
    }

    private sealed interface Bounce permits Done, More {}
    private record Done(long v) implements Bounce {}
    private record More(java.util.function.Supplier<Bounce> next) implements Bounce {}
    private static Bounce mutualA(long n, long acc) { return n == 0 ? new Done(acc) : new More(() -> mutualB(n - 1, acc + n * 7L)); }
    private static Bounce mutualB(long n, long acc) { return n == 0 ? new Done(acc) : new More(() -> mutualA(n - 1, acc ^ (n * 13L))); }
    private static long trampoline(Bounce bounce) {
        while (bounce instanceof More more) bounce = more.next().get();
        return ((Done) bounce).v();
    }
    private static long mutualIter(long n, long acc) { return trampoline(mutualA(n, acc)); }

    private static byte[] buildFixture(int nItems) {
        StringBuilder sb = new StringBuilder(nItems * 140);
        sb.append("{\"records\":[");
        for (int i = 0; i < nItems; i++) {
            if (i > 0) sb.append(',');
            String tag = switch (i % 4) {
                case 0 -> "alpha_\u96ea_" + (i % 16);
                case 1 -> "beta_\uD83D\uDE80_" + (i % 16);
                case 2 -> "gamma_\u03b1\u03b2_" + (i % 16);
                default -> "delta\\nquote\\\"_" + (i % 16);
            };
            sb.append("{\"id\":").append(i)
              .append(",\"name\":\"").append(tag)
              .append("\",\"active\":").append((i % 2 == 0) ? "true" : "false")
              .append(",\"meta\":{\"score\":").append(i * 17 - 500)
              .append(",\"nil\":null,\"nums\":[").append(i).append(',').append(i + 1).append(',').append(i * 2).append("]}}");
        }
        sb.append("]}");
        return sb.toString().getBytes(StandardCharsets.UTF_8);
    }

    private static long runOnce(byte[] src, int reps, long trampSteps) {
        long acc = 0L;
        StringBuilder sb = new StringBuilder(src.length);
        for (int i = 0; i < reps; i++) {
            Json ast = new Parser(src).parseValue();
            Json ast2 = transform(ast, 1L);
            HashSet<String> tags = new HashSet<>(128);
            long rcount = countRunesAndTags(ast2, tags);
            sb.setLength(0);
            writeJson(sb, ast2);
            long h = fnv1a(sb.toString().getBytes(StandardCharsets.UTF_8));
            acc = acc * 31L + h + rcount + tags.size();
        }
        return acc ^ mutualIter(trampSteps, 17L);
    }

    public static void main(String[] args) {
        int warmup = args.length > 0 ? Integer.parseInt(args[0]) : 3;
        int runs = args.length > 1 ? Integer.parseInt(args[1]) : 3;
        int reps = args.length > 2 ? Integer.parseInt(args[2]) : 10;
        byte[] src = buildFixture(250);
        long last = 0L;
        for (int w = 0; w < warmup; w++) last = runOnce(src, reps, 10000L);
        for (int r = 0; r < runs; r++) {
            long t0 = System.nanoTime();
            last = runOnce(src, reps, 10000L);
            double ms = (System.nanoTime() - t0) / 1e6;
            System.out.printf("RUN_MS=%.6f%n", ms);
        }
        System.out.printf("CHECKSUM=%016x%n", last);
    }
}
