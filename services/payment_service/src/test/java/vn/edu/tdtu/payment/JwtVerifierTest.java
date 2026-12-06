package vn.edu.tdtu.payment;

import org.junit.jupiter.api.Test;
import vn.edu.tdtu.payment.http.ApiException;
import vn.edu.tdtu.payment.security.JwtVerifier;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.util.Base64;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class JwtVerifierTest {
    static final String SECRET = "test-secret";

    static String token(String payload, String secret) throws Exception {
        Base64.Encoder enc = Base64.getUrlEncoder().withoutPadding();
        String h = enc.encodeToString("{\"alg\":\"HS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
        String p = enc.encodeToString(payload.getBytes(StandardCharsets.UTF_8));
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        return h + "." + p + "." + enc.encodeToString(mac.doFinal((h + "." + p).getBytes(StandardCharsets.US_ASCII)));
    }

    long future() { return System.currentTimeMillis() / 1000 + 3600; }

    @Test
    void acceptsValidToken() throws Exception {
        var p = new JwtVerifier(SECRET).authenticate("Bearer " + token(
                "{\"sub\":7,\"username\":\"a\",\"name\":\"A\",\"role\":\"ADMIN\",\"exp\":" + future() + "}", SECRET));
        assertEquals(7, p.userId());
        assertTrue(p.isAdmin());
    }

    @Test
    void rejectsWrongSignature() throws Exception {
        String t = token("{\"sub\":7,\"exp\":" + future() + "}", "other-secret");
        assertEquals("TOKEN_INVALID", assertThrows(ApiException.class, () -> new JwtVerifier(SECRET).verify(t)).code());
    }

    @Test
    void rejectsExpiredToken() throws Exception {
        String t = token("{\"sub\":7,\"exp\":1000}", SECRET);
        assertEquals("TOKEN_INVALID", assertThrows(ApiException.class, () -> new JwtVerifier(SECRET).verify(t)).code());
    }

    @Test
    void rejectsMissingHeader() {
        assertEquals(401, assertThrows(ApiException.class, () -> new JwtVerifier(SECRET).authenticate(null)).status());
    }
}
