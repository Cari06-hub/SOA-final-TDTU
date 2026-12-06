package vn.edu.tdtu.payment.domain;

/**
 * Vòng đời giao dịch:
 * PENDING_OTP -> PROCESSING -> SUCCESS | FAILED ; PENDING_OTP -> EXPIRED | CANCELLED | FAILED
 */
public enum TransactionStatus {
    PENDING_OTP, PROCESSING, SUCCESS, FAILED, EXPIRED, CANCELLED;

    public boolean isFinal() {
        return this == SUCCESS || this == FAILED || this == EXPIRED || this == CANCELLED;
    }
}
