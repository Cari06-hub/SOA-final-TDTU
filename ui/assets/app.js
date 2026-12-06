/* iBanking TDTU — tiện ích dùng chung cho mọi trang: gọi API qua Gateway, phiên đăng nhập, định dạng, header. */
const App = (() => {
  const TOKEN_KEY = "ibk.token";
  const USER_KEY = "ibk.user";

  class ApiError extends Error {
    constructor(status, code, message, details, requestId) {
      super(message);
      Object.assign(this, { status, code, details: details || {}, requestId });
    }
  }

  const session = {
    get token() { return localStorage.getItem(TOKEN_KEY); },
    get user() { try { return JSON.parse(localStorage.getItem(USER_KEY)); } catch { return null; } },
    save(token, user) { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(user)); },
    setUser(user) { localStorage.setItem(USER_KEY, JSON.stringify(user)); },
    clear() { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY); },
  };

  async function api(path, { method = "GET", body, headers = {} } = {}) {
    const h = { Accept: "application/json", ...headers };
    if (body !== undefined) h["Content-Type"] = "application/json";
    if (session.token) h.Authorization = `Bearer ${session.token}`;
    let res;
    try {
      res = await fetch(path, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) });
    } catch {
      throw new ApiError(0, "NETWORK_ERROR", "Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.");
    }
    let json = null;
    try { json = await res.json(); } catch { /* body rỗng */ }
    if (res.ok) return json;
    const err = json?.error || {};
    if (res.status === 401 && !path.endsWith("/auth/login")) {
      session.clear();
      location.replace(`login.html?expired=1&next=${encodeURIComponent(location.pathname.slice(1) + location.search)}`);
    }
    throw new ApiError(res.status, err.code || `HTTP_${res.status}`, err.message || "Có lỗi xảy ra", err.details, json?.request_id);
  }

  /* --------------------------------------------------------------- format */
  const vnd = (n) => (n == null || isNaN(n) ? "—" : `${Math.round(Number(n)).toLocaleString("vi-VN")} ₫`);
  const parseTime = (s) => {
    if (!s) return null;
    // PostgreSQL trả "2026-12-06 17:35:53.76+00" -> chuẩn ISO
    const iso = String(s).replace(" ", "T").replace(/([+-]\d\d)$/, "$1:00");
    const d = new Date(iso);
    return isNaN(d) ? null : d;
  };
  const dateTime = (s) => {
    const d = parseTime(s);
    return d ? d.toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", second: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" }) : "—";
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const TX_STATUS = {
    PENDING_OTP: ["Chờ xác thực OTP", "wait"],
    PROCESSING: ["Đang xử lý", "info"],
    SUCCESS: ["Thành công", "ok"],
    FAILED: ["Thất bại", "bad"],
    EXPIRED: ["Hết hạn", "mute"],
    CANCELLED: ["Đã hủy", "mute"],
  };
  const FEE_STATUS = {
    CHUA_THANH_TOAN: ["Chưa thanh toán", "wait"],
    DANG_XU_LY: ["Đang được thanh toán", "info"],
    DA_THANH_TOAN: ["Đã thanh toán", "ok"],
  };
  const badge = (map, key) => {
    const [label, tone] = map[key] || [key, "mute"];
    return `<span class="badge ${tone}">${esc(label)}</span>`;
  };

  /* --------------------------------------------------------------- UI helpers */
  function toast(message, tone = "") {
    let host = document.querySelector(".toast-host");
    if (!host) { host = document.createElement("div"); host.className = "toast-host"; host.setAttribute("role", "status"); document.body.append(host); }
    const el = document.createElement("div");
    el.className = `toast ${tone}`;
    el.textContent = message;
    host.append(el);
    setTimeout(() => el.remove(), 4200);
  }

  function setBusy(button, busy, label) {
    if (busy) {
      button.dataset.label = button.innerHTML;
      button.disabled = true;
      button.innerHTML = `<span class="spinner" aria-hidden="true"></span>${esc(label || "Đang xử lý…")}`;
    } else {
      button.innerHTML = button.dataset.label || button.innerHTML;
    }
  }

  /** Bắt buộc đăng nhập; vẽ thanh trên cùng. */
  function requireLogin({ admin = false } = {}) {
    if (!session.token) {
      location.replace(`login.html?next=${encodeURIComponent(location.pathname.slice(1) + location.search)}`);
      throw new Error("redirect");
    }
    if (admin && session.user?.vai_tro !== "ADMIN") { location.replace("payment.html"); throw new Error("redirect"); }
    renderTopbar();
    refreshMe();
  }

  function renderTopbar() {
    const u = session.user || {};
    const here = location.pathname.split("/").pop() || "payment.html";
    const links = [["payment.html", "Thanh toán học phí"], ["history.html", "Lịch sử giao dịch"]];
    if (u.vai_tro === "ADMIN") links.push(["admin.html", "Quản trị"]);
    links.push(["docs.html", "API docs"]);
    const header = document.createElement("header");
    header.className = "topbar";
    header.innerHTML = `
      <div class="topbar-inner">
        <a class="brand" href="payment.html"><span class="brand-mark">TĐT</span>iBanking học phí</a>
        <nav class="nav" aria-label="Điều hướng chính">
          ${links.map(([href, label]) => `<a href="${href}" ${here === href ? 'aria-current="page"' : ""}>${label}</a>`).join("")}
        </nav>
        <div class="who">
          <div class="who-balance"><small>${esc(u.ho_ten || "")}</small><strong data-balance>${vnd(u.so_du_kha_dung)}</strong></div>
          <button class="btn-link-light" type="button" data-logout>Đăng xuất</button>
        </div>
      </div>`;
    document.body.prepend(header);
    header.querySelector("[data-logout]").addEventListener("click", () => { session.clear(); location.replace("login.html"); });
  }

  async function refreshMe() {
    try {
      const { data } = await api("/api/v1/users/me");
      session.setUser(data);
      document.querySelectorAll("[data-balance]").forEach((el) => (el.textContent = vnd(data.so_du_kha_dung)));
      document.dispatchEvent(new CustomEvent("me", { detail: data }));
      return data;
    } catch (e) {
      if (e.status !== 401) toast(e.message, "bad");
      return null;
    }
  }

  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

  return { api, ApiError, session, vnd, dateTime, parseTime, esc, badge, TX_STATUS, FEE_STATUS, toast, setBusy, requireLogin, refreshMe, uuid };
})();
