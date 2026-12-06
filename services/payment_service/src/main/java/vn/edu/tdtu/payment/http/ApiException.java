package vn.edu.tdtu.payment.http;

import java.util.Map;

/**
 * Lỗi nghiệp vụ được trả về client dưới dạng {status:error, error:{code,message,details}}.
 * transport = true nghĩa là lỗi mạng/timeout khi gọi service khác (kết quả phía bên kia KHÔNG xác định).
 */
public class ApiException extends RuntimeException {
    private final int status;
    private final String code;
    private final Map<String, Object> details;
    private final boolean transport;

    public ApiException(int status, String code, String message) {
        this(status, code, message, Map.of(), false);
    }

    public ApiException(int status, String code, String message, Map<String, Object> details) {
        this(status, code, message, details, false);
    }

    public ApiException(int status, String code, String message, Map<String, Object> details, boolean transport) {
        super(message);
        this.status = status;
        this.code = code;
        this.details = details == null ? Map.of() : details;
        this.transport = transport;
    }

    public static ApiException transport(String service, Throwable cause) {
        return new ApiException(502, service + "_UNAVAILABLE",
                "Không kết nối được " + service.toLowerCase() + " service: " + cause.getMessage(), Map.of(), true);
    }

    public int status() { return status; }
    public String code() { return code; }
    public Map<String, Object> details() { return details; }
    public boolean isTransport() { return transport; }
}
