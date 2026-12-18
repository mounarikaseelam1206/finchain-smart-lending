const TOKEN_STORAGE_KEY = "finchain_demo_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, {
    ...options,
    headers,
  });

  const contentType = res.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const data = isJson ? await res.json() : await res.text();

  if (!res.ok) {
    const errMsg = (isJson && data && data.error) ? data.error : `Request failed (${res.status})`;
    const error = new Error(errMsg);
    error.status = res.status;
    error.payload = data;
    throw error;
  }
  return data;
}

export const api = {
  health: () => request("/api/health"),
  register: (body) => request("/api/auth/register", { method: "POST", body: JSON.stringify(body) }),
  login: (body) => request("/api/auth/login", { method: "POST", body: JSON.stringify(body) }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  me: () => request("/api/auth/me"),
  verifyIdentity: (body) => request("/api/identity/verify", { method: "POST", body: JSON.stringify(body) }),

  mlInfo: () => request("/api/ml/info"),
  mlPreview: (body) => request("/api/ml/preview", { method: "POST", body: JSON.stringify(body) }),

  listApplications: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.status) qs.set("status", params.status);
    if (params.risk) qs.set("risk", params.risk);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request(`/api/applications${suffix}`);
  },
  getApplication: (id) => request(`/api/applications/${id}`),
  submitApplication: (body) => request("/api/applications", { method: "POST", body: JSON.stringify(body) }),
  decideApplication: (id, body) =>
    request(`/api/applications/${id}/decision`, { method: "POST", body: JSON.stringify(body) }),
  disburseApplication: (id, body = {}) =>
    request(`/api/applications/${id}/disburse`, { method: "POST", body: JSON.stringify(body) }),
  repayApplication: (id, body = {}) =>
    request(`/api/applications/${id}/repay`, { method: "POST", body: JSON.stringify(body) }),

  uploadDocumentFile: (appId, file, docType) => {
    const form = new FormData();
    form.append("file", file);
    form.append("doc_type", docType || "supporting_document");
    return request(`/api/applications/${appId}/documents`, { method: "POST", body: form });
  },
  uploadDocumentText: (appId, filename, content, docType) =>
    request(`/api/applications/${appId}/documents`, {
      method: "POST",
      body: JSON.stringify({ filename, content, doc_type: docType || "loan_agreement" }),
    }),
  verifyDocument: (docId) => request(`/api/documents/${docId}/verify`),
  downloadDocument: async (docId, filename) => {
    const token = getStoredToken();
    const res = await fetch(`/api/documents/${docId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error(`Failed to download document (${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename || `document-${docId}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
  storageStatus: () => request("/api/storage/status"),

  ledgerBlocks: (appId) =>
    request(appId ? `/api/ledger/blocks?application_id=${appId}` : "/api/ledger/blocks"),
  verifyLedger: () => request("/api/ledger/verify"),
  simulateTamper: (blockIndex) =>
    request("/api/ledger/simulate-tamper", {
      method: "POST",
      body: JSON.stringify(blockIndex !== undefined ? { block_index: blockIndex } : {}),
    }),
  restoreTamper: () => request("/api/ledger/restore-tamper", { method: "POST", body: JSON.stringify({}) }),

  adminOverview: () => request("/api/admin/overview"),
  adminUsers: () => request("/api/admin/users"),
  adminToggleUser: (userId, isActive) =>
    request(`/api/admin/users/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: isActive }),
    }),
  adminAuditLogs: () => request("/api/admin/audit-logs"),
};
