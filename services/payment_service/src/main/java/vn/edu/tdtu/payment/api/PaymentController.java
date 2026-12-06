package vn.edu.tdtu.payment.api;

import com.fasterxml.jackson.databind.JsonNode;
import vn.edu.tdtu.payment.domain.Transaction;
import vn.edu.tdtu.payment.domain.TransactionEvent;
import vn.edu.tdtu.payment.domain.TransactionStatus;
import vn.edu.tdtu.payment.http.ApiException;
import vn.edu.tdtu.payment.http.Router;
import vn.edu.tdtu.payment.http.Router.Request;
import vn.edu.tdtu.payment.http.Router.Response;
import vn.edu.tdtu.payment.repo.TransactionRepository;
import vn.edu.tdtu.payment.security.JwtVerifier;
import vn.edu.tdtu.payment.security.JwtVerifier.Principal;
import vn.edu.tdtu.payment.service.PaymentService;

import javax.sql.DataSource;
import java.sql.Connection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Public API (qua API Gateway):
 *   POST /api/v1/payments                         Khởi tạo giao dịch + gửi OTP         201 | 200 (idempotent replay)
 *   GET  /api/v1/payments?trang_thai=&limit=      Lịch sử giao dịch của người đang đăng nhập
 *   GET  /api/v1/payments/{ma_gd}                 Chi tiết + nhật ký các bước Saga
 *   POST /api/v1/payments/{ma_gd}/otp/resend      Gửi lại OTP
 *   POST /api/v1/payments/{ma_gd}/confirm         Xác nhận OTP & thực hiện thanh toán
 *   POST /api/v1/payments/{ma_gd}/cancel          Hủy giao dịch đang chờ OTP
 */
public class PaymentController {
    private final PaymentService service;
    private final TransactionRepository repo;
    private final JwtVerifier jwt;
    private final DataSource ds;

    public PaymentController(PaymentService service, TransactionRepository repo, JwtVerifier jwt, DataSource ds) {
        this.service = service;
        this.repo = repo;
        this.jwt = jwt;
        this.ds = ds;
    }

    public Router routes() {
        return new Router()
                .add("GET", "/health", this::health)
                .add("POST", "/api/v1/payments", this::create)
                .add("GET", "/api/v1/payments", this::history)
                .add("GET", "/api/v1/payments/{ma_gd}", this::get)
                .add("POST", "/api/v1/payments/{ma_gd}/otp/resend", this::resend)
                .add("POST", "/api/v1/payments/{ma_gd}/confirm", this::confirm)
                .add("POST", "/api/v1/payments/{ma_gd}/cancel", this::cancel);
    }

    private Principal user(Request r) {
        return jwt.authenticate(r.header("Authorization"));
    }

    private Response health(Request r) throws Exception {
        try (Connection c = ds.getConnection()) {
            c.createStatement().execute("SELECT 1");
        }
        return Response.ok(Map.of("service", "payment-service", "status", "UP"));
    }

    private Response create(Request r) {
        Principal u = user(r);
        JsonNode body = r.json();
        String maHp = body.path("ma_hp").asText("").trim();
        if (!maHp.matches("[A-Za-z0-9\\-_]{3,40}")) {
            throw new ApiException(422, "VALIDATION_ERROR", "Dữ liệu không hợp lệ", Map.of("ma_hp", "Mã học phí không hợp lệ"));
        }
        String key = r.header("Idempotency-Key");
        if (key != null && !key.matches("[A-Za-z0-9\\-_]{8,64}")) {
            throw new ApiException(400, "INVALID_IDEMPOTENCY_KEY", "Idempotency-Key phải gồm 8-64 ký tự chữ/số/-/_");
        }
        PaymentService.CreateResult res = service.create(u, maHp, key);
        return Response.of(res.replayed() ? 200 : 201,
                res.replayed() ? "Giao dịch đã được tạo trước đó (Idempotency-Key)" : "Đã khởi tạo giao dịch, OTP đã được gửi tới email",
                view(res.transaction(), false));
    }

    private Response history(Request r) {
        Principal u = user(r);
        TransactionStatus status = null;
        if (r.query("trang_thai") != null && !r.query("trang_thai").isBlank()) {
            try {
                status = TransactionStatus.valueOf(r.query("trang_thai"));
            } catch (IllegalArgumentException e) {
                throw new ApiException(400, "INVALID_STATUS", "trang_thai không hợp lệ");
            }
        }
        Integer userFilter = null;
        if (r.query("user_id") != null && r.query("user_id").matches("\\d+")) userFilter = Integer.parseInt(r.query("user_id"));
        int limit = r.query("limit") != null && r.query("limit").matches("\\d{1,3}") ? Integer.parseInt(r.query("limit")) : 50;
        List<Map<String, Object>> items = service.history(u, userFilter, status, limit).stream().map(t -> view(t, false)).toList();
        return Response.ok(items);
    }

    private Response get(Request r) {
        return Response.ok(view(service.get(user(r), r.param("ma_gd")), true));
    }

    private Response resend(Request r) {
        return Response.of(200, "Đã gửi lại OTP", view(service.resendOtp(user(r), r.param("ma_gd")), false));
    }

    private Response confirm(Request r) {
        Principal u = user(r);
        String otp = r.json().path("otp").asText("");
        if (!otp.matches("\\d{6}")) {
            throw new ApiException(422, "VALIDATION_ERROR", "Dữ liệu không hợp lệ", Map.of("otp", "OTP gồm 6 chữ số"));
        }
        try {
            return Response.of(200, "Thanh toán học phí thành công", view(service.confirm(u, r.param("ma_gd"), otp), true));
        } catch (PaymentService.AlreadyCompleted done) {
            return Response.of(200, "Giao dịch đã hoàn tất trước đó", view(done.transaction, true));
        }
    }

    private Response cancel(Request r) {
        return Response.of(200, "Đã hủy giao dịch", view(service.cancel(user(r), r.param("ma_gd")), false));
    }

    private Map<String, Object> view(Transaction t, boolean withEvents) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ma_gd", t.maGd());
        m.put("trang_thai", t.trangThai().name());
        m.put("so_tien", t.soTien());
        m.put("ma_hp", t.maHp());
        m.put("mssv", t.mssv());
        m.put("ho_ten_sv", t.hoTenSv());
        m.put("hoc_ky", t.hocKy());
        m.put("nguoi_nop", Map.of("id", t.nguoiNopId(), "ho_ten", t.nguoiNopHoTen(), "email", t.nguoiNopEmail(), "sdt", t.nguoiNopSdt()));
        m.put("ma_loi", t.maLoi());
        m.put("ly_do", t.lyDo());
        m.put("so_du_sau", t.soDuSau());
        m.put("otp_het_han_luc", t.otpHetHanLuc());
        m.put("email_xac_nhan_da_gui", t.emailXacNhanDaGui());
        m.put("ngay_tao", t.ngayTao());
        m.put("ngay_hoan_tat", t.ngayHoanTat());
        if (withEvents) {
            List<Map<String, Object>> ev = repo.events(t.maGd()).stream().map(PaymentController::eventView).toList();
            m.put("su_kien", ev);
        }
        return m;
    }

    private static Map<String, Object> eventView(TransactionEvent e) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("buoc", e.buoc());
        m.put("ket_qua", e.ketQua());
        m.put("chi_tiet", e.chiTiet());
        m.put("request_id", e.requestId());
        m.put("thoi_gian", e.ngayTao());
        return m;
    }
}
