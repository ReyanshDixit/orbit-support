const form = document.querySelector("form");
form.onsubmit = async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(form));
    data.tenant = data.tenant.trim().toLowerCase();
    data.username = data.username.trim().toLowerCase();
    const response = await fetch("/login", {
      method: "POST",
      headers: { "X-Orbit": "demo", "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (!response.ok)
      throw Error(
        response.status === 429
          ? "Too many attempts. Wait one minute."
          : "Check your workspace, username and password.",
      );
    const account = await response.json();
    new BroadcastChannel("orbit-session").postMessage("changed");
    location.replace(account.role === "staff" ? "/staff/" : "/");
  } catch (error) {
    document.getElementById("error").textContent = error.message;
    button.disabled = false;
  }
};
