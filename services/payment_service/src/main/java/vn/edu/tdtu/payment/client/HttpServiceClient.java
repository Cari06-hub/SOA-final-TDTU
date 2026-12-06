package vn.edu.tdtu.payment.client;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import vn.edu.tdtu.payment.http.ApiException;
import vn.edu.tdtu.payment.http.Json;
import vn.edu.tdtu.payment.http.Log;
import vn.edu.tdtu.payment.http.RequestContext;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Map;

/** Gọi REST nội bộ sang service khác: gắn X-Internal-Key, chuyển tiếp X-Request-ID, chuẩn hóa lỗi. */
public class HttpServiceClient {
    private static final HttpClient HTTP = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(3))
            .version(HttpClient.Version.HTTP_1_1)
            .build();

    private final String serviceName;
    private final String baseUrl;
    private final String internalKey;
    private final Duration timeout;

    public HttpServiceClient(String serviceName, String baseUrl, String internalKey, Duration timeout) {
        this.serviceName = serviceName;
        this.baseUrl = baseUrl.replaceAll("/+$", "");
        this.internalKey = internalKey;
        this.timeout = timeout;
    }

    public JsonNode get(String path) {
        return send("GET", path, null);
    }

    public JsonNode post(String path, Object body) {
        return send("POST", path, body);
    }

    private JsonNode send(String method, String path, Object body) {
        long started = System.nanoTime();
        try {
            HttpRequest.Builder b = HttpRequest.newBuilder(URI.create(baseUrl + path))
                    .timeout(timeout)
                    .header("X-Internal-Key", internalKey)
                    .header("X-Request-ID", RequestContext.requestId())
                    .header("Content-Type", "application/json");
            b = body == null ? b.method(method, HttpRequest.BodyPublishers.noBody())
                    : b.method(method, HttpRequest.BodyPublishers.ofByteArray(Json.MAPPER.writeValueAsBytes(body)));
            HttpResponse<byte[]> res = HTTP.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
            Log.info("downstream_call", "target", serviceName, "method", method, "path", path, "status", res.statusCode(),
                    "duration_ms", (System.nanoTime() - started) / 1_000_000);
            JsonNode json = res.body().length == 0 ? Json.MAPPER.createObjectNode() : Json.MAPPER.readTree(res.body());
            if (res.statusCode() >= 200 && res.statusCode() < 300) return json.path("data");
            JsonNode err = json.path("error");
            Map<String, Object> details = err.has("details")
                    ? Json.MAPPER.convertValue(err.get("details"), new TypeReference<Map<String, Object>>() {})
                    : Map.of();
            throw new ApiException(res.statusCode(), err.path("code").asText(serviceName + "_ERROR"),
                    err.path("message").asText("Lỗi từ " + serviceName), details);
        } catch (ApiException e) {
            throw e;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw ApiException.transport(serviceName, e);
        } catch (IOException | RuntimeException e) {
            Log.warn("downstream_unavailable", "target", serviceName, "path", path, "error", String.valueOf(e));
            throw ApiException.transport(serviceName, e);
        }
    }
}
