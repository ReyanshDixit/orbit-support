const get = (id) => document.getElementById(id);
const drafts = new Map();
let tickets = [],
  selected = null,
  filter = "all",
  busy = false;
const filters = document.querySelectorAll("[data-filter]");
function render() {
  const visible = tickets.filter(
    (t) => filter === "all" || t.status === filter,
  );
  for (const button of filters) {
    const key = button.dataset.filter;
    const count =
      key === "all"
        ? tickets.length
        : tickets.filter((t) => t.status === key).length;
    button.textContent =
      key[0].toUpperCase() + key.slice(1) + " (" + count + ")";
    button.setAttribute("aria-pressed", String(filter === key));
  }
  const active = visible.find((t) => t.id === selected) ?? visible[0];
  if (selected !== active?.id) {
    selected = active?.id;
    get("message").value = drafts.get(selected) ?? "";
  }
  get("list").textContent = active ? "" : "No matching tickets.";
  for (const ticket of visible) {
    const button = document.createElement("button");
    button.textContent = ticket.body.slice(0, 90);
    const info = document.createElement("small");
    info.textContent = ticket.status + " · #" + ticket.id;
    button.append(info);
    button.setAttribute("aria-pressed", String(selected === ticket.id));
    button.onclick = () => {
      selected = ticket.id;
      get("message").value = drafts.get(selected) ?? "";
      render();
    };
    get("list").append(button);
  }
  get("conversation").replaceChildren(
    active ? thread(active) : "Select a ticket to view its history.",
  );
  get("reply").hidden = !active || active.status === "closed";
  document
    .querySelectorAll("button,textarea")
    .forEach((el) => (el.disabled = busy));
}
filters.forEach(
  (button) =>
    (button.onclick = () => {
      filter = button.dataset.filter;
      render();
    }),
);
get("message").oninput = (event) => drafts.set(selected, event.target.value);
const refresh = subscribe("/staff", (data) => {
  tickets = data;
  for (const id of drafts.keys())
    if (!data.some((t) => t.id === id && t.status !== "closed"))
      drafts.delete(id);
  render();
});
async function act(action) {
  const id = selected;
  if (!id || busy) return;
  const closing = action === "close";
  if (
    closing &&
    !confirm(
      "Close this ticket permanently? Any unsent draft will be discarded.",
    )
  )
    return;
  busy = true;
  render();
  get("status").textContent = "Saving…";
  try {
    const result = await fetch("/staff/tickets/" + id + "/" + action, {
      method: "POST",
      headers: { "X-Orbit": "demo", "Content-Type": "application/json" },
      body: closing
        ? undefined
        : JSON.stringify({ text: get("message").value }),
    });
    if (!result.ok)
      throw Error(
        result.status === 422
          ? "Enter at least three non-space characters."
          : "Unable to save. Check the latest ticket state.",
      );
    drafts.delete(id);
    if (!closing && filter === "open") {
      filter = "answered";
      selected = id;
    }
    if (selected === id) get("message").value = "";
    get("status").textContent = closing ? "Ticket closed." : "Reply sent.";
    await refresh();
  } catch (error) {
    get("status").textContent = error.message;
  } finally {
    busy = false;
    render();
  }
}
get("reply").onsubmit = (event) => {
  event.preventDefault();
  act("reply");
};
get("close").onclick = () => act("close");
