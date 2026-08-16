const $ = (id) => document.getElementById(id);

function show(el, on) {
  el.classList.toggle("is-hidden", !on);
}

function setMsg(text, isError) {
  $("msg").textContent = text || "";
  $("msg").classList.toggle("is-error", Boolean(isError));
}

async function refresh() {
  const s = await chrome.runtime.sendMessage({ type: "STATUS" });
  show($("signed-out"), !s.signedIn);
  show($("signed-in"), s.signedIn);
  if (s.signedIn) {
    const email = s.email || "";
    $("who-name").textContent = email.split("@")[0] || "Signed in";
    $("who").textContent = email || "Ready to score the page you have open.";
    $("avatar").textContent = (email[0] || "H").toUpperCase();
  }
}

$("login").onclick = async () => {
  const btn = $("login");
  btn.classList.add("is-loading");
  $("login").querySelector(".spin").hidden = false;
  $("login").querySelector(".label").textContent = "Signing in…";
  setMsg("");
  const res = await chrome.runtime.sendMessage({
    type: "LOGIN",
    email: $("email").value.trim(),
    password: $("password").value,
    apiBase: $("api").value.trim(),
    webBase: "http://localhost:3000",
  });
  btn.classList.remove("is-loading");
  $("login").querySelector(".spin").hidden = true;
  $("login").querySelector(".label").textContent = "Sign in to Hunt";
  if (res.error) {
    setMsg(res.error, true);
    return;
  }
  setMsg("Signed in. Open a job page and click Score.");
  refresh();
};

$("logout").onclick = async () => {
  await chrome.runtime.sendMessage({ type: "LOGOUT" });
  setMsg("");
  refresh();
};

$("open").onclick = () => chrome.runtime.sendMessage({ type: "OPEN", path: "/feed" });

refresh();
