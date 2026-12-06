package vn.edu.tdtu.payment;

/** Cấu hình đọc từ biến môi trường, có giá trị mặc định cho môi trường dev chạy local. */
public record AppConfig(
        int port,
        String dbUrl, String dbUser, String dbPassword,
        String jwtSecret, String internalApiKey,
        String authServiceUrl, String feeServiceUrl, String otpServiceUrl,
        int feeHoldSeconds, int otpTtlSeconds,
        int maintenanceIntervalSeconds, int processingStuckSeconds) {

    static String env(String key, String def) {
        String v = System.getenv(key);
        return v == null || v.isBlank() ? def : v;
    }

    public static AppConfig fromEnv() {
        String dbHost = env("DB_HOST", "localhost");
        return new AppConfig(
                Integer.parseInt(env("PORT", "8004")),
                "jdbc:postgresql://" + dbHost + ":" + env("DB_PORT", "5432") + "/" + env("DB_NAME", "db_payment"),
                env("DB_USER", "postgres"), env("DB_PASSWORD", "123456"),
                env("JWT_SECRET", "dev-only-change-me-jwt-secret"),
                env("INTERNAL_API_KEY", "dev-only-internal-key"),
                env("AUTH_SERVICE_URL", "http://localhost:8001"),
                env("FEE_SERVICE_URL", "http://localhost:8002"),
                env("OTP_SERVICE_URL", "http://localhost:8003"),
                Integer.parseInt(env("FEE_HOLD_SECONDS", "360")),
                Integer.parseInt(env("OTP_TTL_SECONDS", "300")),
                Integer.parseInt(env("MAINTENANCE_INTERVAL_SECONDS", "15")),
                Integer.parseInt(env("PROCESSING_STUCK_SECONDS", "60")));
    }
}
