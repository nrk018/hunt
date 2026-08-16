(function () {
  const HOST_ID = "hunt-root";
  let panel;
  let lastUrl = "";
  let countTimer;

  function siteChip() {
    const host = location.hostname.replace(/^www\./, "");
    if (host.includes("linkedin")) return "LinkedIn";
    if (host.includes("naukri")) return "Naukri";
    if (host.includes("internshala")) return "Internshala";
    if (host.includes("greenhouse")) return "Greenhouse";
    if (host.includes("lever")) return "Lever";
    if (host.includes("ashby")) return "Ashby";
    if (host.includes("workatastartup")) return "YC";
    return host.split(".")[0] || "Job";
  }

  function hostParent() {
    return document.body || document.documentElement;
  }

  function ensurePanel() {
    let host = document.getElementById(HOST_ID);
    if (host && panel && host.contains(panel) === false && host.shadowRoot && host.shadowRoot.contains(panel)) {
      return panel;
    }
    if (host && panel && host.shadowRoot && host.shadowRoot.getElementById("hunt-score-panel")) {
      return panel;
    }
    if (host) host.remove();
    host = document.createElement("div");
    host.id = HOST_ID;
    host.style.all = "initial";
    host.style.position = "fixed";
    host.style.right = "16px";
    host.style.bottom = "16px";
    host.style.zIndex = "2147483646";
    hostParent().appendChild(host);
    const shadow = host.attachShadow({ mode: "open" });
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = chrome.runtime.getURL("content.css");
    shadow.appendChild(link);
    panel = document.createElement("aside");
    panel.id = "hunt-score-panel";
    panel.innerHTML = `
      <div class="hunt-hd">
        <span class="hunt-mark">H</span>
        <div class="hunt-brand">
          <strong>Hunt</strong>
          <span class="hunt-chip"></span>
        </div>
        <button type="button" class="hunt-toggle" data-act="toggle" aria-label="Collapse">▾</button>
      </div>
      <div class="hunt-body">
        <p class="hunt-co"></p>
        <p class="hunt-role"></p>
        <p class="hunt-msg">Open a job posting, then score it against your resume.</p>
        <div class="hunt-score-wrap">
          <div class="hunt-ring"><em>0</em></div>
          <div class="hunt-score-meta"><small>match</small></div>
        </div>
      </div>
      <div class="hunt-actions">
        <button type="button" class="hunt-btn hunt-primary" data-act="score">
          <span class="hunt-spin"></span><span class="hunt-score-label">Score</span>
        </button>
        <button type="button" class="hunt-btn hunt-late" data-act="save">Save</button>
        <button type="button" class="hunt-btn hunt-late" data-act="intel">Interview help</button>
      </div>
    `;
    shadow.appendChild(panel);
    panel.addEventListener("click", onClick);
    requestAnimationFrame(() => panel.classList.add("is-open"));
    return panel;
  }

  function setState(name, on) {
    if (!panel) return;
    panel.classList.toggle(name, Boolean(on));
  }

  function setMsg(text, isError) {
    const el = panel.querySelector(".hunt-msg");
    if (!el) return;
    el.textContent = text;
    setState("is-error", isError);
  }

  function countUp(target) {
    cancelAnimationFrame(countTimer);
    const em = panel.querySelector(".hunt-ring em");
    const ring = panel.querySelector(".hunt-ring");
    const end = Math.max(0, Math.min(100, Math.round(target)));
    const start = performance.now();
    const dur = 700;
    function frame(now) {
      const t = Math.min(1, (now - start) / dur);
      const eased = 1 - Math.pow(1 - t, 3);
      const n = Math.round(end * eased);
      em.textContent = String(n);
      ring.style.setProperty("--hunt-p", String(n));
      if (t < 1) countTimer = requestAnimationFrame(frame);
    }
    countTimer = requestAnimationFrame(frame);
  }

  function readJob() {
    if (typeof huntExtractJob === "function") return huntExtractJob();
    return { url: location.href, title: "", company: "", location: "", description: "", host: location.hostname };
  }

  function renderJob() {
    ensurePanel();
    const job = readJob();
    panel.querySelector(".hunt-chip").textContent = siteChip();
    const companyLine = [job.company, job.location].filter(Boolean).join(" · ");
    panel.querySelector(".hunt-co").textContent = companyLine || "Company not found on this page yet";
    panel.querySelector(".hunt-role").textContent = job.title || "No job title on this page yet.";
    return job;
  }

  function resetScoreUi() {
    setState("is-scoring", false);
    setState("is-scored", false);
    setState("is-saved", false);
    setState("is-error", false);
    const label = panel.querySelector(".hunt-score-label");
    const scoreBtn = panel.querySelector('[data-act="score"]');
    if (label) label.textContent = "Score";
    if (scoreBtn) scoreBtn.disabled = false;
    delete panel.dataset.jobId;
    setMsg("Open a job posting, then score it against your resume.");
  }

  async function onClick(e) {
    const act = e.target.closest("[data-act]")?.getAttribute("data-act");
    if (!act) return;
    if (act === "toggle") {
      setState("is-collapsed", !panel.classList.contains("is-collapsed"));
      return;
    }
    const job = renderJob();
    if (act === "score") {
      if (typeof huntLooksLikeLogin === "function" && huntLooksLikeLogin(job)) {
        setMsg("This looks like a login or feed page. Open a specific job first.", true);
        return;
      }
      setState("is-scoring", true);
      setState("is-scored", false);
      setState("is-saved", false);
      panel.querySelector(".hunt-score-label").textContent = "Scoring…";
      panel.querySelector('[data-act="score"]').disabled = true;
      setMsg("Scoring against your Hunt resume…");
      const res = await chrome.runtime.sendMessage({ type: "SCORE", job });
      setState("is-scoring", false);
      panel.querySelector('[data-act="score"]').disabled = false;
      panel.querySelector(".hunt-score-label").textContent = "Score again";
      if (res.error) {
        setMsg(res.status === 401 ? "Sign in to Hunt from the extension icon first." : res.error, true);
        return;
      }
      panel.dataset.jobId = res.job.id;
      setState("is-scored", true);
      countUp(res.job.score ?? 0);
      setMsg(res.job.explanation || "Scored.");
      return;
    }
    if (act === "save") {
      const id = panel.dataset.jobId;
      if (!id) return;
      const res = await chrome.runtime.sendMessage({ type: "SAVE", jobId: id });
      if (res.error) {
        setMsg(res.error, true);
        return;
      }
      setState("is-saved", true);
      panel.querySelector('[data-act="save"]').textContent = "Saved";
      setMsg("Saved to your Hunt pipeline.");
      return;
    }
    if (act === "intel") {
      const id = panel.dataset.jobId;
      if (!id) return;
      await chrome.runtime.sendMessage({ type: "OPEN", path: `/jobs/${id}` });
    }
  }

  function tick() {
    if (!document.getElementById(HOST_ID)) {
      panel = null;
      lastUrl = "";
    }
    ensurePanel();
    if (location.href === lastUrl) return;
    lastUrl = location.href;
    renderJob();
    const save = panel.querySelector('[data-act="save"]');
    if (save) save.textContent = "Save";
    resetScoreUi();
  }

  function start() {
    ensurePanel();
    tick();
    setInterval(tick, 1000);
  }

  if (document.body) start();
  else document.addEventListener("DOMContentLoaded", start);
})();
