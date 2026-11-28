package services.payment_service;

import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.sql.*;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.*;
import java.util.Base64;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;


import com.sun.net.httpserver.HttpServer;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpExchange;

public class payment_process {
    private static Connection conn;
    private static final String JWT_SECRET = "GK_KTHDV_JWT_SECRET_2024";

    // Xac thuc JWT token (HMAC-SHA256)
    public static boolean verifyJwt(String token) {
        try {
            String[] parts = token.split("\\.");
            if (parts.length != 3) return false;

            String signingInput = parts[0] + "." + parts[1];
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(JWT_SECRET.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            byte[] rawSig = mac.doFinal(signingInput.getBytes(StandardCharsets.UTF_8));
            String expectedSig = Base64.getUrlEncoder().withoutPadding().encodeToString(rawSig);
            if (!expectedSig.equals(parts[2])) return false;

            // Kiem tra expiry
            String payloadJson = new String(Base64.getUrlDecoder().decode(
                parts[1] + "==".substring(0, (4 - parts[1].length() % 4) % 4)), StandardCharsets.UTF_8);
            Pattern expPattern = Pattern.compile("\"exp\"\\s*:\\s*(\\d+)");
            Matcher m = expPattern.matcher(payloadJson);
            if (m.find()) {
                long exp = Long.parseLong(m.group(1));
                if (exp < System.currentTimeMillis() / 1000L) return false;
            }
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    // Lay email tu JWT payload
    public static String extractEmailFromJwt(String token) {
        try {
            String[] parts = token.split("\\.");
            if (parts.length != 3) return null;
            String payloadJson = new String(Base64.getUrlDecoder().decode(
                parts[1] + "==".substring(0, (4 - parts[1].length() % 4) % 4)), StandardCharsets.UTF_8);
            Pattern emailPattern = Pattern.compile("\"email\"\\s*:\\s*\"([^\"]+)\"");
            Matcher m = emailPattern.matcher(payloadJson);
            if (m.find()) return m.group(1);
            return null;
        } catch (Exception e) {
            return null;
        }
    }

    // Lay Bearer token tu Authorization header
    public static String extractBearerToken(HttpExchange exchange) {
        String authHeader = exchange.getRequestHeaders().getFirst("Authorization");
        if (authHeader != null && authHeader.toLowerCase().startsWith("bearer ")) {
            return authHeader.substring(7).trim();
        }
        return null;
    }

    public static void main(String[] args) {
        try {
            conn = db_payment.getConnection();
            HttpServer server = HttpServer.create(new InetSocketAddress(8004), 0);

            server.createContext("/createPayment", new CreatePaymentHandler());
            server.createContext("/payment", new ExecutePaymentHandler());
            server.createContext("/history", new HistoryHandler());

            server.setExecutor(null);
            server.start();
            System.out.println("Payment Service dang chay tai: http://localhost:8004");
        } catch (Exception e) {
            System.err.println("Loi khoi tao server: " + e.getMessage());
        }
    }

    public static String getJsonValue(String json, String key) {
        Pattern pattern = Pattern.compile("\"" + key + "\"\\s*:\\s*\"?([^,\"}]+)\"?");
        Matcher matcher = pattern.matcher(json);
        if (matcher.find()) {
            return matcher.group(1).trim();
        }
        return "";
    }

    private static void sendResponse(HttpExchange exchange, int statusCode, String responseJson) throws IOException {
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=UTF-8");
        exchange.getResponseHeaders().set("Access-Control-Allow-Origin", "*");
        exchange.getResponseHeaders().set("Access-Control-Allow-Methods", "POST, GET, OPTIONS");
        exchange.getResponseHeaders().set("Access-Control-Allow-Headers", "Content-Type, Authorization");

        byte[] bytes = responseJson.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(statusCode, bytes.length);
        OutputStream os = exchange.getResponseBody();
        os.write(bytes);
        os.close();
    }

    static class CreatePaymentHandler implements HttpHandler {
        @Override
        public void handle(HttpExchange exchange) throws IOException {
            exchange.getResponseHeaders().set("Access-Control-Allow-Origin", "*");
            exchange.getResponseHeaders().set("Access-Control-Allow-Methods", "POST, OPTIONS");
            exchange.getResponseHeaders().set("Access-Control-Allow-Headers", "Content-Type, Authorization");

            if ("OPTIONS".equalsIgnoreCase(exchange.getRequestMethod())) {
                exchange.sendResponseHeaders(200, -1);
                return;
            }

            // Xac thuc JWT
            String token = extractBearerToken(exchange);
            if (token == null || !verifyJwt(token)) {
                sendResponse(exchange, 401, "{\"status\":\"error\",\"message\":\"Token không hợp lệ hoặc thiếu Authorization header\"}");
                return;
            }

            if ("POST".equalsIgnoreCase(exchange.getRequestMethod())) {
                InputStream is = exchange.getRequestBody();
                String body = new String(is.readAllBytes(), StandardCharsets.UTF_8);

                try {
                    System.out.println("Nhan createPayment: " + body);
                    String userIdStr = getJsonValue(body, "userId");
                    String amountStr = getJsonValue(body, "amount");
                    String maHp = getJsonValue(body, "ma_hp");

                    if (userIdStr.isEmpty() || amountStr.isEmpty() || maHp.isEmpty()) {
                        sendResponse(exchange, 400,
                                "{\"status\":\"error\", \"message\":\"Thiếu thông tin userId, amount hoặc ma_hp\"}");
                        return;
                    }

                    int userId = (int) Math.round(Double.parseDouble(userIdStr));
                    long amount = Math.round(Double.parseDouble(amountStr));

                    String maGd = createPayment(generateMaGd(), userId, amount, maHp, token);
                    if (maGd != null) {
                        String res = String.format("{\"status\":\"success\", \"maGd\":\"%s\"}", maGd);
                        sendResponse(exchange, 200, res);
                    } else {
                        sendResponse(exchange, 400,
                                "{\"status\":\"error\", \"message\":\"Học phí đang được xử lý hoặc đã thanh toán\"}");
                    }
                } catch (Exception e) {
                    System.err.println("Loi tao giao dich: " + e.getMessage());
                    sendResponse(exchange, 400,
                            "{\"status\":\"error\", \"message\":\"Dữ liệu không hợp lệ: " + e.getMessage() + "\"}");
                }
            } else {
                exchange.sendResponseHeaders(405, -1);
            }
        }
    }

    static class ExecutePaymentHandler implements HttpHandler {
        @Override
        public void handle(HttpExchange exchange) throws IOException {
            exchange.getResponseHeaders().set("Access-Control-Allow-Origin", "*");
            exchange.getResponseHeaders().set("Access-Control-Allow-Methods", "POST, OPTIONS");
            exchange.getResponseHeaders().set("Access-Control-Allow-Headers", "Content-Type, Authorization");

            if ("OPTIONS".equalsIgnoreCase(exchange.getRequestMethod())) {
                exchange.sendResponseHeaders(200, -1);
                return;
            }

            // Xac thuc JWT
            String token = extractBearerToken(exchange);
            if (token == null || !verifyJwt(token)) {
                sendResponse(exchange, 401, "{\"status\":\"error\",\"message\":\"Token không hợp lệ hoặc thiếu Authorization header\"}");
                return;
            }

            if ("POST".equalsIgnoreCase(exchange.getRequestMethod())) {
                InputStream is = exchange.getRequestBody();
                String body = new String(is.readAllBytes(), StandardCharsets.UTF_8);

                String maGd = getJsonValue(body, "ma_gd");
                String otpInput = getJsonValue(body, "otp_input");
                if (otpInput.isEmpty()) {
                    otpInput = getJsonValue(body, "otp");
                }
                if (maGd.isEmpty()) {
                    maGd = getJsonValue(body, "maGd");
                }

                if (maGd.isEmpty()) {
                    sendResponse(exchange, 400, "{\"status\":\"error\", \"message\":\"Thiếu mã giao dịch\"}");
                    return;
                }
                if (!verifyOtpService(maGd, otpInput, token)) {
                    sendResponse(exchange, 400,
                            "{\"status\":\"error\",\"message\":\"OTP khong hop le hoac da het han\"}");
                    return;
                }

                boolean transaction = executePaymentTransaction(maGd, token);
                if (transaction) {
                    // Lấy thông tin giao dịch để gửi email xác nhận
                    sendConfirmationEmail(maGd, token);
                    String res = String.format("{\"status\":\"success\", \"ma_gd\":\"%s\"}", maGd);
                    sendResponse(exchange, 200, res);
                } else {
                    sendResponse(exchange, 400,
                            "{\"status\":\"error\", \"message\":\"Giao dịch thất bại hoặc đã hoàn tất\"}");
                }
            } else {
                exchange.sendResponseHeaders(405, -1);
            }
        }
    }

    static class HistoryHandler implements HttpHandler {
        @Override
        public void handle(HttpExchange exchange) throws IOException {
            exchange.getResponseHeaders().set("Access-Control-Allow-Origin", "*");
            exchange.getResponseHeaders().set("Access-Control-Allow-Methods", "GET, OPTIONS");
            exchange.getResponseHeaders().set("Access-Control-Allow-Headers", "Content-Type, Authorization");

            if ("OPTIONS".equalsIgnoreCase(exchange.getRequestMethod())) {
                exchange.sendResponseHeaders(200, -1);
                return;
            }

            String token = extractBearerToken(exchange);
            if (token == null || !verifyJwt(token)) {
                sendResponse(exchange, 401, "{\"status\":\"error\",\"message\":\"Token không hợp lệ\"}");
                return;
            }

            if (!"GET".equalsIgnoreCase(exchange.getRequestMethod())) {
                exchange.sendResponseHeaders(405, -1);
                return;
            }

            // Lấy user_id từ query string
            String query = exchange.getRequestURI().getQuery();
            String userId = null;
            if (query != null) {
                for (String param : query.split("&")) {
                    String[] kv = param.split("=", 2);
                    if (kv.length == 2 && kv[0].equals("user_id")) {
                        userId = kv[1];
                    }
                }
            }

            if (userId == null) {
                sendResponse(exchange, 400, "{\"status\":\"error\",\"message\":\"Thiếu user_id\"}");
                return;
            }

            try {
                String sql = "SELECT ma_gd, user_id, ma_hp, so_tien, trang_thai, thoi_gian_tao FROM GiaoDich WHERE user_id = ? ORDER BY thoi_gian_tao DESC";
                StringBuilder sb = new StringBuilder("[");
                try (PreparedStatement ps = conn.prepareStatement(sql)) {
                    ps.setInt(1, Integer.parseInt(userId));
                    ResultSet rs = ps.executeQuery();
                    boolean first = true;
                    while (rs.next()) {
                        if (!first) sb.append(",");
                        first = false;
                        sb.append(String.format(
                            "{\"ma_gd\":\"%s\",\"user_id\":%d,\"ma_hp\":\"%s\",\"so_tien\":%d,\"trang_thai\":\"%s\",\"thoi_gian_tao\":\"%s\"}",
                            rs.getString("ma_gd"),
                            rs.getInt("user_id"),
                            rs.getString("ma_hp"),
                            rs.getLong("so_tien"),
                            rs.getString("trang_thai"),
                            rs.getString("thoi_gian_tao")
                        ));
                    }
                }
                sb.append("]");
                sendResponse(exchange, 200, "{\"status\":\"success\",\"data\":" + sb.toString() + "}");
            } catch (Exception e) {
                sendResponse(exchange, 500, "{\"status\":\"error\",\"message\":\"Lỗi truy vấn lịch sử\"}");
            }
        }
    }

    // Sinh ma giao dich dung SEQUENCE de tranh race condition
    public static synchronized String generateMaGd() {
        try {
            // Dung SEQUENCE cua PostgreSQL thay vi MAX()
            String sql = "SELECT nextval('giaodich_id_seq')";
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                ResultSet rs = ps.executeQuery();
                if (rs.next()) {
                    long nextVal = rs.getLong(1);
                    return "GD" + nextVal;
                }
            }
        } catch (Exception e) {
            System.err.println("Loi khi sinh ma giao dich: " + e.getMessage());
        }
        return "GD" + System.currentTimeMillis();
    }

    public static boolean isPaymentProcessing(String ma_hp, int user_id) {
        try {
            String sql = "SELECT id FROM GiaoDich WHERE ma_hp = ? AND user_id != ? AND trang_thai='PROCESSING'";
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                ps.setString(1, ma_hp);
                ps.setInt(2, user_id);
                ResultSet rs = ps.executeQuery();
                return rs.next();
            }

        } catch (Exception e) {
            System.err.println("Loi khi kiem tra trang thai giao dich: " + e.getMessage());
            return false;
        }
    }

    public static String createPayment(String maGd, int userId, long amount, String ma_hp, String token) {
        try {
            if (isFeePaid(ma_hp, token)) {
                return null;
            }
            if (isPaymentProcessing(ma_hp, userId)) {
                return null;
            }
            String cancelSql = "UPDATE GiaoDich SET trang_thai = 'FAILED' WHERE ma_hp = ? AND user_id = ? AND trang_thai='PROCESSING'";
            try (PreparedStatement ps = conn.prepareStatement(cancelSql)) {
                ps.setString(1, ma_hp);
                ps.setInt(2, userId);
                ps.executeUpdate();
            }
            String sql = "INSERT INTO GiaoDich (ma_gd, user_id, so_tien, ma_hp, trang_thai) VALUES (?, ?, ?, ?, 'PROCESSING')";
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                ps.setString(1, maGd);
                ps.setInt(2, userId);
                ps.setLong(3, amount);
                ps.setString(4, ma_hp);
                ps.executeUpdate();
            }
            return maGd;
        } catch (Exception e) {
            System.err.println("Loi khi tao giao dich: " + e.getMessage());
            return null;
        }
    }

    public static boolean failedTransaction(String maGd) {
        try {
            String sql = "UPDATE GiaoDich SET trang_thai = 'FAILED' WHERE ma_gd = ?";
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                ps.setString(1, maGd);
                ps.executeUpdate();
            }
            return true;
        } catch (Exception e) {
            System.err.println("Loi khi cap nhat trang thai giao dich: " + e.getMessage());
            return false;
        }
    }

    public static boolean executePaymentTransaction(String maGd, String token) {
        try {
            conn.setAutoCommit(false);
            String sql = "SELECT * FROM GiaoDich WHERE ma_gd = ?";
            int user_id = 0;
            long amount = 0;
            String ma_hp = "";
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                ps.setString(1, maGd);
                ResultSet rs = ps.executeQuery();
                if (rs.next()) {
                    user_id = rs.getInt("user_id");
                    amount = rs.getLong("so_tien");
                    ma_hp = rs.getString("ma_hp");
                } else {
                    conn.rollback();
                    System.err.println("DEBUG: không tìm thấy mã giao dịch");
                    return false;
                }
            }

            if (isFeePaid(ma_hp, token)) {
                conn.rollback();
                failedTransaction(maGd);
                System.err.println("DEBUG: học phí đã được thanh toán");
                return false;
            }

            if (!deductBalance(user_id, amount, token)) {
                conn.rollback();
                failedTransaction(maGd);
                System.err.println("DEBUG: không trừ được tiền");
                return false;
            }

            if (!updateFeeStatus(ma_hp, token)) {
                refundBalance(user_id, amount, token);
                conn.rollback();
                failedTransaction(maGd);
                System.err.println("DEBUG: không cập nhật được trạng thái học phí");
                return false;
            }

            String updateSql = "UPDATE GiaoDich SET trang_thai='SUCCESS' WHERE ma_gd = ?";
            try (PreparedStatement ps = conn.prepareStatement(updateSql)) {
                ps.setString(1, maGd);
                ps.executeUpdate();
            }
            conn.commit();
            return true;
        } catch (Exception e) {
            System.err.println("Loi khi thuc hien giao dich thanh toan: " + e.getMessage());
            try {
                conn.rollback();
            } catch (SQLException ignored) {
            }
            return false;
        } finally {
            try {
                conn.setAutoCommit(true);
            } catch (SQLException ignored) {
            }
        }
    }

    // Gui email xac nhan sau khi giao dich thanh cong
    public static void sendConfirmationEmail(String maGd, String token) {
        try {
            // Lay thong tin giao dich
            String sql = "SELECT user_id, ma_hp, so_tien FROM GiaoDich WHERE ma_gd = ?";
            long soTien = 0;
            String maHp = "";
            int userId = 0;
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                ps.setString(1, maGd);
                ResultSet rs = ps.executeQuery();
                if (rs.next()) {
                    userId = rs.getInt("user_id");
                    maHp = rs.getString("ma_hp");
                    soTien = rs.getLong("so_tien");
                }
            }

            // Lay email tu JWT
            String email = extractEmailFromJwt(token);
            if (email == null || email.isEmpty()) return;

            // Goi OTP service de gui email xac nhan
            String payload = String.format(
                "{\"email\":\"%s\",\"ma_gd\":\"%s\",\"so_tien\":%d,\"ma_hp\":\"%s\"}",
                email, maGd, soTien, maHp
            );
            String[] urls = {
                "http://localhost:8003/send-confirmation",
                "http://127.0.0.1:8003/send-confirmation"
            };
            HttpClient client = HttpClient.newHttpClient();
            for (String url : urls) {
                try {
                    HttpRequest request = HttpRequest.newBuilder()
                        .uri(URI.create(url))
                        .header("Content-Type", "application/json")
                        .header("Authorization", "Bearer " + token)
                        .POST(HttpRequest.BodyPublishers.ofString(payload))
                        .build();
                    HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
                    System.out.println("Email xac nhan: " + response.body());
                    return;
                } catch (Exception ignored) {}
            }
        } catch (Exception e) {
            System.err.println("Loi gui email xac nhan: " + e.getMessage());
        }
    }

    public static void refundBalance(int user_id, long amount, String token) {
        String payload = String.format("{\"user_id\":%d,\"amount\":%d}", user_id, amount);
        String[] urls = {
                "http://[::1]:8001/refund_balance.php",
                "http://127.0.0.1:8001/refund_balance.php"
        };
        HttpClient client = HttpClient.newHttpClient();
        for (String url : urls) {
            try {
                HttpRequest request = HttpRequest.newBuilder().uri(URI.create(url))
                        .header("Content-Type", "application/json")
                        .header("Authorization", "Bearer " + token)
                        .POST(HttpRequest.BodyPublishers.ofString(payload))
                        .build();
                HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
                System.out.println("Refund result: " + response.body());
                return;
            } catch (Exception ignored) {
            }
        }
        System.err.println("Error while refunding balance");
    }

    public static boolean isFeePaid(String ma_hp, String token) {
        String[] urls = {
                "http://[::1]:8002/check_fee_status.php?ma_hp=" + ma_hp,
                "http://127.0.0.1:8002/check_fee_status.php?ma_hp=" + ma_hp
        };
        HttpClient client = HttpClient.newHttpClient();
        for (String url : urls) {
            try {
                HttpRequest request = HttpRequest.newBuilder().uri(URI.create(url))
                        .header("Authorization", "Bearer " + token)
                        .build();
                HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
                System.out.println("[DEBUG isFeePaid | Nhận từ Fee Service: " + response.body() + "]");
                return response.body().contains("\"isPaid\":true");
            } catch (Exception ignored) {
            }
        }
        System.err.println("Loi khi kiem tra trang thai hoc phi tren ca IPv6 va IPv4");
        return false;
    }

    public static boolean updateFeeStatus(String ma_hp, String token) {
        String[] urls = {
                "http://[::1]:8002/updateFee.php?ma_hp=" + ma_hp,
                "http://127.0.0.1:8002/updateFee.php?ma_hp=" + ma_hp
        };
        HttpClient client = HttpClient.newHttpClient();
        for (String url : urls) {
            try {
                HttpRequest request = HttpRequest.newBuilder()
                        .uri(URI.create(url))
                        .header("Content-Type", "application/json")
                        .header("Authorization", "Bearer " + token)
                        .GET()
                        .build();
                HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
                System.out.println("[DEBUG updateFeeStatus: " + response.body() + "]");
                // Trả false nếu conflict (409) - học phí đã được thanh toán bởi GD khác
                if (response.statusCode() == 409) return false;
                return response.body().contains("success");
            } catch (Exception ignored) {
            }
        }
        System.err.println("Loi khi cap nhat trang thai hoc phi tren ca IPv6 va IPv4");
        return false;
    }

    public static boolean verifyOtpService(String ma_gd, String otp, String token) {
        String payload = String.format("{\"ma_gd\":\"%s\",\"otp_input\":\"%s\"}", ma_gd, otp);
        String[] urls = {
                "http://localhost:8003/verify-otp",
                "http://127.0.0.1:8003/verify-otp"
        };
        HttpClient client = HttpClient.newHttpClient();
        for (String url : urls) {
            try {
                HttpRequest request = HttpRequest.newBuilder()
                        .uri(URI.create(url))
                        .header("Content-Type", "application/json")
                        .header("Authorization", "Bearer " + token)
                        .POST(HttpRequest.BodyPublishers.ofString(payload))
                        .build();
                HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
                return response.body().contains("\"status\":\"success\"");
            } catch (Exception ignored) {
            }
        }
        return false;
    }

    public static boolean deductBalance(int userId, long amount, String token) {
        String[] urls = {
                "http://[::1]:8001/deduct_balance.php",
                "http://127.0.0.1:8001/deduct_balance.php"
        };
        String payLoad = String.format("{\"user_id\":%d, \"amount\":%d}", userId, amount);
        HttpClient client = HttpClient.newHttpClient();
        for (String url : urls) {
            try {
                HttpRequest request = HttpRequest.newBuilder()
                        .uri(URI.create(url))
                        .header("Content-Type", "application/json")
                        .header("Authorization", "Bearer " + token)
                        .POST(HttpRequest.BodyPublishers.ofString(payLoad)).build();
                HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
                boolean success = response.statusCode() == 200
                        && response.body().contains("\"status\":\"success\"");
                if (!success) {
                    System.err.println("Auth service deduct balance failed (HTTP "
                            + response.statusCode() + "): " + response.body());
                }
                return success;
            } catch (Exception e) {
                System.err.println("Auth service request failed for " + url + ": " + e.getMessage());
            }
        }
        System.err.println("Loi goi API tru tien tren ca IPv6 va IPv4");
        return false;
    }
}
