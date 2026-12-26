"use client";

import { FormEvent, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useTickets } from "@/lib/live";

export default function StaffPage() {
  const { tickets, live, refresh } = useTickets(true);
  const [filter, setFilter] = useState("all");
  const [selected, setSelected] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState("");
  const visible = useMemo(
    () => tickets.filter((ticket) => filter === "all" || ticket.status === filter),
    [tickets, filter],
  );
  const active = visible.find((ticket) => ticket.id === selected) ?? visible[0];

  async function act(action: "reply" | "close" | "assign") {
    if (!active) return;
    try {
      await api(`/api/staff/tickets/${active.id}/${action}`, {
        method: "POST",
        body: action === "reply" ? JSON.stringify({ text: message }) : undefined,
      });
      if (action === "reply") setMessage("");
      setStatus(action === "close" ? "Ticket closed." : "Saved.");
      await refresh();
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Unable to save.");
    }
  }

  function reply(event: FormEvent) {
    event.preventDefault();
    act("reply");
  }

  return (
    <div className="grid gap-6">
      <div className="flex items-center gap-3">
        <h1 className="text-4xl">Support inbox</h1>
        <small id="live" style={{ color: "var(--live)" }}>
          {live}
        </small>
      </div>
      <div className="flex flex-wrap gap-2">
        {["all", "open", "assigned", "answered", "solved", "closed"].map((key) => (
          <button
            key={key}
            className="btn btn-ghost"
            data-filter={key}
            aria-pressed={filter === key}
            type="button"
            onClick={() => setFilter(key)}
          >
            {key}
          </button>
        ))}
      </div>
      {status ? <p id="status">{status}</p> : <p id="status" />}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="card p-5">
          <h2 className="text-2xl">Queue</h2>
          <div id="list" className="mt-4 grid gap-2">
            {visible.length ? null : <p className="muted">No matching tickets.</p>}
            {visible.map((ticket) => (
              <button
                key={ticket.id}
                className="btn btn-ghost justify-start"
                type="button"
                aria-pressed={active?.id === ticket.id}
                onClick={() => setSelected(ticket.id)}
              >
                {ticket.body.slice(0, 90)}
              </button>
            ))}
          </div>
        </section>
        <section className="card p-5">
          <h2 className="text-2xl">Conversation</h2>
          <div id="conversation" className="mt-4">
            {active ? (
              <article className="thread">
                <p className={`chip ${active.status}`}>{active.status}</p>
                <p className="mt-3 whitespace-pre-wrap">{active.body}</p>
                {active.replies.map((replyItem, index) => (
                  <p key={index} className="muted mt-3 whitespace-pre-wrap">
                    {replyItem.body}
                  </p>
                ))}
              </article>
            ) : (
              <p className="muted">Select a ticket to view its history.</p>
            )}
          </div>
          {active && active.status !== "closed" && active.status !== "solved" ? (
            <form id="reply" className="mt-4" onSubmit={reply}>
              <label htmlFor="message">Staff reply</label>
              <textarea
                id="message"
                className="field mt-2 min-h-28"
                minLength={3}
                required
                value={message}
                onChange={(event) => setMessage(event.target.value)}
              />
              <div className="mt-3 flex flex-wrap gap-2">
                <button className="btn" type="button" onClick={() => act("assign")}>
                  Assign
                </button>
                <button className="btn">Send reply</button>
                <button className="btn btn-ghost" id="close" type="button" onClick={() => act("close")}>
                  Close ticket
                </button>
              </div>
            </form>
          ) : null}
        </section>
      </div>
    </div>
  );
}
