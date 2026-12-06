package vn.edu.tdtu.payment;

import com.sun.net.httpserver.HttpServer;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import vn.edu.tdtu.payment.api.PaymentController;
import vn.edu.tdtu.payment.client.HttpClients;
import vn.edu.tdtu.payment.http.Log;
import vn.edu.tdtu.payment.http.RequestContext;
import vn.edu.tdtu.payment.repo.JdbcTransactionRepository;
import vn.edu.tdtu.payment.security.JwtVerifier;
import vn.edu.tdtu.payment.service.PaymentService;

import java.net.InetSocketAddress;
import java.time.OffsetDateTime;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/** PAYMENT SERVICE (port 8004) — sở hữu db_payment, điều phối Saga thanh toán học phí. */
public final class PaymentApplication {

    public static void main(String[] args) throws Exception {
        AppConfig cfg = AppConfig.fromEnv();

        HikariConfig hc = new HikariConfig();
        hc.setJdbcUrl(cfg.dbUrl());
        hc.setUsername(cfg.dbUser());
        hc.setPassword(cfg.dbPassword());
        hc.setMaximumPoolSize(20);
        hc.setPoolName("payment-db");
        hc.setInitializationFailTimeout(-1); // không chết nếu DB khởi động chậm hơn service (Docker)
        HikariDataSource ds = new HikariDataSource(hc);

        var repo = new JdbcTransactionRepository(ds);
        var service = new PaymentService(repo,
                new HttpClients.AuthHttpClient(cfg.authServiceUrl(), cfg.internalApiKey()),
                new HttpClients.FeeHttpClient(cfg.feeServiceUrl(), cfg.internalApiKey()),
                new HttpClients.OtpHttpClient(cfg.otpServiceUrl(), cfg.internalApiKey()),
                Executors.newFixedThreadPool(4),
                cfg.feeHoldSeconds());
        var controller = new PaymentController(service, repo, new JwtVerifier(cfg.jwtSecret()), ds);

        HttpServer server = HttpServer.create(new InetSocketAddress(cfg.port()), 200);
        server.createContext("/", controller.routes());
        server.setExecutor(Executors.newFixedThreadPool(32)); // xử lý request song song
        server.start();

        // Job nền: hết hạn giao dịch chờ OTP & đối soát giao dịch kẹt PROCESSING
        ScheduledExecutorService scheduler = Executors.newSingleThreadScheduledExecutor();
        scheduler.scheduleWithFixedDelay(() -> {
            RequestContext.set("job-" + RequestContext.newId().substring(0, 8));
            try {
                int expired = service.expirePending(OffsetDateTime.now().minusSeconds(10));
                int reconciled = service.reconcileStuck(OffsetDateTime.now().minusSeconds(cfg.processingStuckSeconds()));
                if (expired + reconciled > 0) Log.info("maintenance", "expired", expired, "reconciled", reconciled);
            } catch (Exception e) {
                Log.warn("maintenance_failed", "error", String.valueOf(e));
            } finally {
                RequestContext.clear();
            }
        }, cfg.maintenanceIntervalSeconds(), cfg.maintenanceIntervalSeconds(), TimeUnit.SECONDS);

        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            server.stop(1);
            scheduler.shutdownNow();
            ds.close();
        }));
        Log.info("started", "port", cfg.port());
    }

    private PaymentApplication() {}
}
