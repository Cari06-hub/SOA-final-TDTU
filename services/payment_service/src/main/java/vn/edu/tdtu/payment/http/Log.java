package vn.edu.tdtu.payment.http;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/** Log JSON 1 dòng/sự kiện, luôn kèm request_id để truy vết xuyên service. */
public final class Log {
    private Log() {}

    public static void info(String msg, Object... kv) { write("info", msg, kv); }
    public static void warn(String msg, Object... kv) { write("warning", msg, kv); }
    public static void error(String msg, Object... kv) { write("error", msg, kv); }

    private static void write(String level, String msg, Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ts", Instant.now().toString());
        m.put("level", level);
        m.put("service", "payment-service");
        m.put("request_id", RequestContext.requestId());
        m.put("msg", msg);
        for (int i = 0; i + 1 < kv.length; i += 2) m.put(String.valueOf(kv[i]), kv[i + 1]);
        try {
            System.out.println(Json.MAPPER.writeValueAsString(m));
        } catch (Exception e) {
            System.out.println(m);
        }
    }
}
