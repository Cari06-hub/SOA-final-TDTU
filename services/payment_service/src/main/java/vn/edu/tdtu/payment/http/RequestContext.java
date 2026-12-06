package vn.edu.tdtu.payment.http;

import java.util.UUID;

/** Lưu request-id của request hiện tại (ThreadLocal) để log & chuyển tiếp sang service khác. */
public final class RequestContext {
    private static final ThreadLocal<String> REQUEST_ID = new ThreadLocal<>();

    private RequestContext() {}

    public static void set(String id) { REQUEST_ID.set(id); }
    public static void clear() { REQUEST_ID.remove(); }

    public static String requestId() {
        String id = REQUEST_ID.get();
        return id != null ? id : "job-" + UUID.randomUUID().toString().substring(0, 8);
    }

    public static String newId() { return UUID.randomUUID().toString().replace("-", "").substring(0, 16); }
}
