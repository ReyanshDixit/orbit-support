const get = (id) => document.getElementById(id);
const statusLine = get("status");
async function api(path, method = "GET", text) {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-Orbit": "demo" },
    body: text === undefined ? undefined : JSON.stringify({ text }),
  });
  if (!response.ok)
    throw Error(
      response.status === 422
        ? "Enter at least three non-space characters."
        : "Request failed. Reload and try again.",
    );
  return response.json();
}
function submit(id, action) {
  get(id).onsubmit = async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector("button:not([type])");
    button.disabled = true;
    statusLine.textContent = "Working…";
    try {
      statusLine.textContent = await action();
    } catch (error) {
      statusLine.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
}
get("topics").onclick = (event) => {
  if (event.target.tagName !== "BUTTON") return;
  get("question").value = event.target.textContent;
  get("question").focus();
};
submit("ask", async () => {
  const question = get("question").value;
  document.querySelector("article").hidden = true;
  const data = await api("/ask", "POST", question);
  get("mode").textContent = data.mode;
  get("answer").textContent = data.answer;
  get("sources").replaceChildren();
  for (const source of data.sources) {
    const details = document.createElement("details");
    const title = document.createElement("summary");
    title.textContent = "Source · " + source.title;
    details.append(title, document.createTextNode(source.body));
    get("sources").append(details);
  }
  get("transfer").onclick = () => {
    get("body").value = question;
    get("body").focus();
  };
  document.querySelector("article").hidden = false;
  return "";
});
async function refresh() {
  const tickets = await api("/tickets");
  get("clear").hidden = !tickets.length;
  get("list").textContent = tickets.length ? "" : "No tickets yet.";
  for (const ticket of tickets) {
    const row = document.createElement("p");
    row.textContent =
      "#" + ticket.id + " · " + ticket.created + " UTC\n" + ticket.body;
    get("list").append(row);
  }
}
submit("ticket", async () => {
  await api("/tickets", "POST", get("body").value);
  get("body").value = "";
  await refresh();
  return "Ticket saved.";
});
get("clear").onclick = async () => {
  if (!confirm("Delete all tickets for this browser?")) return;
  try {
    await api("/tickets", "DELETE");
    await refresh();
    statusLine.textContent = "Tickets cleared.";
  } catch (error) {
    statusLine.textContent = error.message;
  }
};
refresh().catch((error) => {
  statusLine.textContent = error.message;
});
