const DEFAULTS = {
  apiBase: "http://127.0.0.1:8000",
  webBase: "http://localhost:3000",
};

async function settings() {
  const stored = await chrome.storage.local.get(["apiBase", "webBase", "token", "email"]);
  return { ...DEFAULTS, ...stored };
}

async function api(path, init = {}) {
  const s = await settings();
  const headers = {
    "Content-Type": "application/json",
    "X-Hunt-Client": "extension",
    ...(init.headers || {}),
  };
  if (s.token) headers.Authorization = `Bearer ${s.token}`;
  const res = await fetch(`${s.apiBase}${path}`, { ...init, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = (data.detail && data.detail.message) || data.detail || res.statusText;
    const err = new Error(typeof msg === "string" ? msg : "Request failed");
    err.status = res.status;
    throw err;
  }
  return data;
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  handle(msg)
    .then(sendResponse)
    .catch((e) => sendResponse({ error: e.message, status: e.status || 500 }));
  return true;
});

async function handle(msg) {
  if (msg.type === "STATUS") {
    const s = await settings();
    return { email: s.email || "", signedIn: Boolean(s.token), webBase: s.webBase };
  }
  if (msg.type === "LOGIN") {
    await chrome.storage.local.set({
      apiBase: msg.apiBase || DEFAULTS.apiBase,
      webBase: msg.webBase || DEFAULTS.webBase,
    });
    const data = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: msg.email, password: msg.password }),
    });
    if (!data.access_token) throw new Error("Hunt did not return an extension token. Restart the API.");
    await chrome.storage.local.set({ token: data.access_token, email: data.email });
    return { ok: true, email: data.email };
  }
  if (msg.type === "LOGOUT") {
    await chrome.storage.local.remove(["token", "email"]);
    return { ok: true };
  }
  if (msg.type === "SCORE") {
    const text = [msg.job.title, msg.job.company, msg.job.location, msg.job.description]
      .filter(Boolean)
      .join("\n\n");
    const data = await api("/api/jobs/paste", {
      method: "POST",
      body: JSON.stringify({
        url: msg.job.url,
        text,
        title: msg.job.title || "",
        company_name: msg.job.company || "",
        location: msg.job.location || "",
        company_info: msg.job.company_info || {},
      }),
    });
    return { job: data.job };
  }
  if (msg.type === "SAVE") {
    await api("/api/pipeline", {
      method: "POST",
      body: JSON.stringify({ job_id: msg.jobId, stage: "saved" }),
    });
    return { ok: true };
  }
  if (msg.type === "OPEN") {
    const s = await settings();
    await chrome.tabs.create({ url: `${s.webBase}${msg.path}` });
    return { ok: true };
  }
  throw new Error("Unknown message");
}
