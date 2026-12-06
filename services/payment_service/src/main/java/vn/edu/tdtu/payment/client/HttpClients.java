package vn.edu.tdtu.payment.client;

import com.fasterxml.jackson.databind.JsonNode;
import vn.edu.tdtu.payment.client.Clients.Account;
import vn.edu.tdtu.payment.client.Clients.DebitResult;
import vn.edu.tdtu.payment.client.Clients.Fee;
import vn.edu.tdtu.payment.client.Clients.OtpIssued;

import java.math.BigDecimal;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.Map;

/** Hiện thực các client bằng REST/HTTP. */
public final class HttpClients {
    private HttpClients() {}

    private static String enc(String s) {
        return URLEncoder.encode(s, StandardCharsets.UTF_8);
    }

    private static String textOrNull(JsonNode n, String field) {
        JsonNode v = n.get(field);
        return v == null || v.isNull() ? null : v.asText();
    }

    public static class AuthHttpClient implements Clients.AccountClient {
        private final HttpServiceClient http;

        public AuthHttpClient(String baseUrl, String key) {
            this.http = new HttpServiceClient("AUTH", baseUrl, key, Duration.ofSeconds(10));
        }

        @Override
        public Account get(int userId) {
            JsonNode d = http.get("/internal/accounts/" + userId);
            return new Account(d.path("id").asInt(), d.path("ho_ten").asText(), d.path("email").asText(),
                    d.path("sdt").asText(), d.path("so_du_kha_dung").decimalValue());
        }

        @Override
        public DebitResult debit(int userId, String maGd, BigDecimal amount) {
            JsonNode d = http.post("/internal/accounts/" + userId + "/debit",
                    Map.of("ma_gd", maGd, "amount", amount.toPlainString()));
            return new DebitResult(d.path("so_du_sau").decimalValue(), d.path("idempotent_replay").asBoolean());
        }

        @Override
        public void refund(int userId, String maGd) {
            http.post("/internal/accounts/" + userId + "/refund", Map.of("ma_gd", maGd));
        }
    }

    public static class FeeHttpClient implements Clients.FeeClient {
        private final HttpServiceClient http;

        public FeeHttpClient(String baseUrl, String key) {
            this.http = new HttpServiceClient("FEE", baseUrl, key, Duration.ofSeconds(10));
        }

        @Override
        public Fee get(String maHp) {
            JsonNode d = http.get("/internal/fees/" + enc(maHp));
            return new Fee(d.path("ma_hp").asText(), d.path("mssv").asText(), d.path("ho_ten_sv").asText(),
                    d.path("hoc_ky").asText(), d.path("so_tien").decimalValue(), d.path("trang_thai").asText(),
                    textOrNull(d, "ma_gd_thanh_toan"));
        }

        @Override
        public void hold(String maHp, String maGd, int ttlSeconds) {
            http.post("/internal/fees/" + enc(maHp) + "/hold", Map.of("ma_gd", maGd, "ttl_seconds", ttlSeconds));
        }

        @Override
        public void settle(String maHp, String maGd) {
            http.post("/internal/fees/" + enc(maHp) + "/settle", Map.of("ma_gd", maGd));
        }

        @Override
        public void release(String maHp, String maGd) {
            http.post("/internal/fees/" + enc(maHp) + "/release", Map.of("ma_gd", maGd));
        }
    }

    public static class OtpHttpClient implements Clients.OtpClient {
        private final HttpServiceClient http;

        public OtpHttpClient(String baseUrl, String key) {
            // gửi email có thể chậm (SMTP thật) -> timeout dài hơn
            this.http = new HttpServiceClient("OTP", baseUrl, key, Duration.ofSeconds(30));
        }

        @Override
        public OtpIssued issue(String maGd, String email, String hoTen, BigDecimal soTien, String mssv) {
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("ma_gd", maGd);
            body.put("email", email);
            body.put("ho_ten", hoTen);
            body.put("so_tien", soTien);
            body.put("mssv", mssv);
            JsonNode d = http.post("/internal/otp", body);
            return new OtpIssued(OffsetDateTime.parse(d.path("het_han_luc").asText()));
        }

        @Override
        public void verify(String maGd, String otp) {
            http.post("/internal/otp/verify", Map.of("ma_gd", maGd, "otp", otp));
        }

        @Override
        public void notifyPaymentSuccess(Map<String, Object> payload) {
            http.post("/internal/notifications/payment-success", payload);
        }
    }
}
