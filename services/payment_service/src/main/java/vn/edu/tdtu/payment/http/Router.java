package vn.edu.tdtu.payment.http;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Router REST tối giản trên com.sun.net.httpserver: khớp method + path pattern {param}. */
public class Router implements HttpHandler {

    @FunctionalInterface
    public interface Handler {
        Response handle(Request req) throws Exception;
    }

    public record Response(int status, Object body) {
        public static Response ok(Object data) { return of(200, null, data); }
        public static Response of(int status, String message, Object data) {
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("status", "success");
            if (message != null) body.put("message", message);
            body.put("data", data);
            return new Response(status, body);
        }
    }

    public static final class Request {
        private final HttpExchange ex;
        private final Map<String, String> params;
        private final Map<String, String> query;
        private JsonNode body;

        Request(HttpExchange ex, Map<String, String> params) {
            this.ex = ex;
            this.params = params;
            this.query = parseQuery(ex.getRequestURI().getRawQuery());
        }

        public String param(String name) { return params.get(name); }
        public String query(String name) { return query.get(name); }
        public String header(String name) { return ex.getRequestHeaders().getFirst(name); }

        public JsonNode json() {
            if (body != null) return body;
            try (InputStream in = ex.getRequestBody()) {
                byte[] bytes = in.readAllBytes();
                body = bytes.length == 0 ? Json.MAPPER.createObjectNode() : Json.MAPPER.readTree(bytes);
            } catch (IOException e) {
                throw new ApiException(400, "INVALID_JSON", "Body phải là JSON hợp lệ");
            }
            if (!(body instanceof ObjectNode)) throw new ApiException(400, "INVALID_JSON", "Body phải là JSON object");
            return body;
        }

        private static Map<String, String> parseQuery(String raw) {
            Map<String, String> q = new HashMap<>();
            if (raw == null || raw.isEmpty()) return q;
            for (String part : raw.split("&")) {
                String[] kv = part.split("=", 2);
                q.put(URLDecoder.decode(kv[0], StandardCharsets.UTF_8),
                        kv.length > 1 ? URLDecoder.decode(kv[1], StandardCharsets.UTF_8) : "");
            }
            return q;
        }
    }

    private record Route(String method, Pattern pattern, List<String> names, Handler handler) {}

    private final List<Route> routes = new ArrayList<>();

    public Router add(String method, String path, Handler handler) {
        List<String> names = new ArrayList<>();
        Matcher m = Pattern.compile("\\{(\\w+)}").matcher(path);
        StringBuilder regex = new StringBuilder("^");
        int last = 0;
        while (m.find()) {
            regex.append(Pattern.quote(path.substring(last, m.start()))).append("([^/]+)");
            names.add(m.group(1));
            last = m.end();
        }
        regex.append(Pattern.quote(path.substring(last))).append("/?$");
        routes.add(new Route(method, Pattern.compile(regex.toString()), names, handler));
        return this;
    }

    @Override
    public void handle(HttpExchange ex) throws IOException {
        long started = System.nanoTime();
        String incoming = ex.getRequestHeaders().getFirst("X-Request-ID");
        RequestContext.set(incoming != null && incoming.matches("[A-Za-z0-9\\-_.]{8,64}") ? incoming : RequestContext.newId());
        String method = ex.getRequestMethod();
        String path = ex.getRequestURI().getPath();
        int status;
        try {
            if ("OPTIONS".equals(method)) {
                status = send(ex, 204, null);
                return;
            }
            Response res = dispatch(method, path, ex);
            status = send(ex, res.status(), res.body());
        } catch (ApiException e) {
            status = send(ex, e.status(), errorBody(e.code(), e.getMessage(), e.details()));
        } catch (Exception e) {
            Log.error("unhandled", "error", String.valueOf(e), "type", e.getClass().getName());
            status = send(ex, 500, errorBody("INTERNAL_ERROR", "Lỗi hệ thống", Map.of()));
        } finally {
            ex.close();
        }
        Log.info("request", "method", method, "path", path, "status", status,
                "duration_ms", Math.round((System.nanoTime() - started) / 100_000.0) / 10.0);
        RequestContext.clear();
    }

    private Response dispatch(String method, String path, HttpExchange ex) throws Exception {
        boolean pathMatched = false;
        for (Route r : routes) {
            Matcher m = r.pattern().matcher(path);
            if (!m.matches()) continue;
            pathMatched = true;
            if (!r.method().equals(method)) continue;
            Map<String, String> params = new HashMap<>();
            for (int i = 0; i < r.names().size(); i++) {
                params.put(r.names().get(i), URLDecoder.decode(m.group(i + 1), StandardCharsets.UTF_8));
            }
            return r.handler().handle(new Request(ex, params));
        }
        if (pathMatched) throw new ApiException(405, "METHOD_NOT_ALLOWED", "Phương thức không được hỗ trợ");
        throw new ApiException(404, "NOT_FOUND", "Không tìm thấy endpoint");
    }

    private static Map<String, Object> errorBody(String code, String message, Map<String, Object> details) {
        Map<String, Object> err = new LinkedHashMap<>();
        err.put("code", code);
        err.put("message", message);
        if (!details.isEmpty()) err.put("details", details);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("status", "error");
        body.put("error", err);
        body.put("request_id", RequestContext.requestId());
        return body;
    }

    private static int send(HttpExchange ex, int status, Object body) throws IOException {
        var h = ex.getResponseHeaders();
        h.set("Access-Control-Allow-Origin", "*");
        h.set("Access-Control-Allow-Headers", "Content-Type, Authorization, Idempotency-Key, X-Request-ID");
        h.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
        h.set("X-Request-ID", RequestContext.requestId());
        if (body == null) {
            ex.sendResponseHeaders(status, -1);
            return status;
        }
        byte[] bytes = Json.MAPPER.writeValueAsBytes(body);
        h.set("Content-Type", "application/json; charset=UTF-8");
        ex.sendResponseHeaders(status, bytes.length);
        try (OutputStream os = ex.getResponseBody()) {
            os.write(bytes);
        }
        return status;
    }
}
