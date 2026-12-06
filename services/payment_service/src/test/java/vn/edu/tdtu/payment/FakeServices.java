package vn.edu.tdtu.payment;

import vn.edu.tdtu.payment.client.Clients;
import vn.edu.tdtu.payment.http.ApiException;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;

/** Mô phỏng Auth / Fee / OTP service với hành vi giống bản thật (khóa, idempotent, giữ chỗ). */
public final class FakeServices {
    private FakeServices() {}

    public static class Accounts implements Clients.AccountClient {
        public final Map<Integer, BigDecimal> balances = new HashMap<>();
        public final Map<String, BigDecimal> debits = new HashMap<>();
        public final Set<String> refunds = new HashSet<>();
        public final AtomicInteger debitCalls = new AtomicInteger();
        public RuntimeException failDebit;
        public RuntimeException failRefund;

        @Override
        public synchronized Clients.Account get(int userId) {
            return new Clients.Account(userId, "User " + userId, "u" + userId + "@test.local", "0900000000", balances.get(userId));
        }

        @Override
        public synchronized Clients.DebitResult debit(int userId, String maGd, BigDecimal amount) {
            debitCalls.incrementAndGet();
            if (failDebit != null) throw failDebit;
            if (debits.containsKey(maGd)) return new Clients.DebitResult(balances.get(userId), true);
            BigDecimal bal = balances.get(userId);
            if (bal.compareTo(amount) < 0) throw new ApiException(422, "INSUFFICIENT_BALANCE", "Số dư không đủ");
            balances.put(userId, bal.subtract(amount));
            debits.put(maGd, amount);
            return new Clients.DebitResult(balances.get(userId), false);
        }

        @Override
        public synchronized void refund(int userId, String maGd) {
            if (failRefund != null) throw failRefund;
            if (debits.containsKey(maGd) && refunds.add(maGd)) {
                balances.put(userId, balances.get(userId).add(debits.get(maGd)));
            }
        }
    }

    public static class Fees implements Clients.FeeClient {
        public final Map<String, BigDecimal> amounts = new HashMap<>();
        public final Map<String, String> status = new HashMap<>();
        public final Map<String, String> holder = new HashMap<>();
        public final Map<String, String> paidBy = new HashMap<>();
        public final AtomicInteger releases = new AtomicInteger();
        public RuntimeException failSettle;

        public void add(String maHp, long amount) {
            amounts.put(maHp, BigDecimal.valueOf(amount));
            status.put(maHp, "CHUA_THANH_TOAN");
        }

        @Override
        public synchronized Clients.Fee get(String maHp) {
            if (!amounts.containsKey(maHp)) throw new ApiException(404, "FEE_NOT_FOUND", "Không tìm thấy");
            return new Clients.Fee(maHp, "52400001", "Sinh viên", "HK1", amounts.get(maHp), status.get(maHp), paidBy.get(maHp));
        }

        @Override
        public synchronized void hold(String maHp, String maGd, int ttl) {
            String st = status.get(maHp);
            if ("DA_THANH_TOAN".equals(st)) throw new ApiException(409, "FEE_ALREADY_PAID", "Đã thanh toán");
            if ("DANG_XU_LY".equals(st) && !maGd.equals(holder.get(maHp))) throw new ApiException(409, "FEE_LOCKED", "Đang xử lý");
            status.put(maHp, "DANG_XU_LY");
            holder.put(maHp, maGd);
        }

        @Override
        public synchronized void settle(String maHp, String maGd) {
            if (failSettle != null) throw failSettle;
            if (!"DANG_XU_LY".equals(status.get(maHp)) || !maGd.equals(holder.get(maHp))) {
                throw new ApiException(409, "FEE_HOLD_LOST", "Mất giữ chỗ");
            }
            status.put(maHp, "DA_THANH_TOAN");
            paidBy.put(maHp, maGd);
            holder.remove(maHp);
        }

        @Override
        public synchronized void release(String maHp, String maGd) {
            if ("DANG_XU_LY".equals(status.get(maHp)) && maGd.equals(holder.get(maHp))) {
                status.put(maHp, "CHUA_THANH_TOAN");
                holder.remove(maHp);
                releases.incrementAndGet();
            }
        }
    }

    public static class Otp implements Clients.OtpClient {
        public static final String CODE = "123456";
        public final Map<String, Integer> wrong = new HashMap<>();
        public final Set<String> used = new HashSet<>();
        public final AtomicInteger notifications = new AtomicInteger();
        public int maxAttempts = 3;

        @Override
        public Clients.OtpIssued issue(String maGd, String email, String hoTen, BigDecimal soTien, String mssv) {
            return new Clients.OtpIssued(OffsetDateTime.now().plusMinutes(5));
        }

        @Override
        public synchronized void verify(String maGd, String otp) {
            if (used.contains(maGd)) throw new ApiException(409, "OTP_ALREADY_USED", "Đã dùng");
            if (!CODE.equals(otp)) {
                int n = wrong.merge(maGd, 1, Integer::sum);
                if (n >= maxAttempts) throw new ApiException(423, "OTP_LOCKED", "Khóa");
                throw new ApiException(400, "OTP_INVALID", "Sai OTP");
            }
            used.add(maGd);
        }

        @Override
        public void notifyPaymentSuccess(Map<String, Object> payload) {
            notifications.incrementAndGet();
        }
    }
}
