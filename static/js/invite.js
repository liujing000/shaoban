const form = document.getElementById("inviteForm");
const code = document.getElementById("inviteCode");
const submit = document.getElementById("inviteSubmit");
const message = document.getElementById("inviteMessage");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submit.disabled = true;
  message.textContent = "";
  try {
    const response = await fetch("/api/invite/login", {
      method: "POST",
      credentials: "same-origin",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({code: code.value.trim()}),
    });
    const result = await response.json();
    if (!response.ok) {
      message.textContent = typeof result.detail === "string"
        ? result.detail : result.detail?.message || "暂时无法登录，请稍后再试。";
      return;
    }
    try {
      localStorage.setItem("ja.session_uid", result.data.user_id);
    } catch {
      // Cookie authentication also works when local storage is unavailable.
    }
    code.value = "";
    location.replace("/");
  } catch {
    message.textContent = "网络连接失败，请稍后再试。";
  } finally {
    submit.disabled = false;
  }
});
