package vn.edu.tdtu.payment.security;

import com.fasterxml.jackson.databind.JsonNode;
import vn.edu.tdtu.payment.http.ApiException;
import vn.edu.tdtu.payment.http.Json;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;

/** Xác thực JWT HS256 do Auth Service phát hành (dùng chung secret). */
public class JwtVerifier {

    public record Principal(int userId, String username, String name, String role) {
        public boolean isAdmin() { return "ADMIN".equals(role); }
    }

    private final byte[] secret;

    public JwtVerifier(String secret) {
        this.secret = secret.getBytes(StandardCharsets.UTF_8);
    }

    public Principal authenticate(String authorizationHeader) {
        if (authorizationHeader == null || !authorizationHeader.regionMatches(true, 0, "Bearer ", 0, 7)) {
            throw new ApiException(401, "UNAUTHORIZED", "Thiếu access token (Authorization: Bearer ...)");
        }
        return verify(authorizationHeader.substring(7).trim());
    }

    public Principal verify(String token) {
        String[] parts = token.split("\\.");
        if (parts.length != 3) throw invalid();
        try {
            JsonNode header = Json.MAPPER.readTree(Base64.getUrlDecoder().decode(parts[0]));
            if (!"HS256".equals(header.path("alg").asText())) throw invalid();
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret, "HmacSHA256"));
            byte[] expected = mac.doFinal((parts[0] + "." + parts[1]).getBytes(StandardCharsets.US_ASCII));
            byte[] actual = Base64.getUrlDecoder().decode(parts[2]);
            if (!MessageDigest.isEqual(expected, actual)) throw invalid();
            JsonNode claims = Json.MAPPER.readTree(Base64.getUrlDecoder().decode(parts[1]));
            if (claims.path("exp").asLong(0) < System.currentTimeMillis() / 1000) throw invalid();
            return new Principal(claims.path("sub").asInt(), claims.path("username").asText(),
                    claims.path("name").asText(), claims.path("role").asText("USER"));
        } catch (ApiException e) {
            throw e;
        } catch (Exception e) {
            throw invalid();
        }
    }

    private static ApiException invalid() {
        return new ApiException(401, "TOKEN_INVALID", "Token không hợp lệ hoặc đã hết hạn");
    }
}
