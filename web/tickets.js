function thread(ticket) {
  const card = document.createElement("div");
  card.className = "thread";
  const badge = document.createElement("b");
  badge.className = ticket.status;
  badge.textContent = ticket.status;
  card.append(badge);
  for (const entry of [ticket, ...ticket.replies]) {
    const info = document.createElement("small");
    info.textContent =
      (entry === ticket ? "#" + ticket.id : "Support") +
      " · " +
      new Date(entry.created).toISOString().slice(0, 19).replace("T", " ") +
      " UTC";
    const body = document.createElement("p");
    body.textContent = entry.body;
    card.append(info, body);
  }
  return card;
}
function subscribe(prefix, render) {
  const label = document.getElementById("live");
  let revision = 0;
  async function refresh() {
    const current = ++revision;
    const response = await fetch(prefix + "/tickets");
    if (response.status === 401 || response.status === 403) {
      leave();
      return;
    }
    if (!response.ok) throw Error("Could not load tickets.");
    const tickets = await response.json();
    if (current === revision) render(tickets);
  }
  const source = new EventSource(prefix + "/events");
  const leave = () => {
    source.close();
    document.body.replaceChildren();
    location.replace("/login");
  };
  const channel = new BroadcastChannel("orbit-session");
  channel.onmessage = leave;
  source.addEventListener("revoked", leave);
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) leave();
  });
  document.getElementById("logout").onclick = async () => {
    try {
      const result = await fetch("/logout", {
        method: "POST",
        headers: { "X-Orbit": "demo" },
      });
      if (!result.ok) throw Error();
      channel.postMessage("changed");
      leave();
    } catch {
      label.textContent = "Sign out failed. Retry.";
    }
  };
  source.onmessage = async () => {
    try {
      await refresh();
      label.textContent = "Live";
    } catch {
      label.textContent = "Sync failed · reload";
    }
  };
  source.onerror = () => {
    label.textContent = "Reconnecting…";
  };
  refresh().catch(() => {
    label.textContent = "Sync failed · reload";
  });
  return refresh;
}
