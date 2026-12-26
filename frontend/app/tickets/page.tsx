"use client";

import { FormEvent, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useTickets } from "@/lib/live";

export default function TicketsPage() {
  const { tickets, live, refresh } = useTickets(false);
  const [body, setBody] = useState("");
  const [status, setStatus] = useState("");

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/tickets", {
        method: "POST",
        body: JSON.stringify({ text: body, idempotency_key: crypto.randomUUID() }),
      });
      setBody("");
      setStatus("Ticket saved.");
      await refresh();
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not save the ticket.");
    }
  }

  async function mark(id: string, action: "solve" | "reopen") {
    await api(`/api/tickets/${id}/${action}`, { method: "POST" });
    await refresh();
  }

  return (
    <div className="grid gap-6">
      <div className="flex items-center gap-3">
        <h1 className="text-4xl">My tickets</h1>
        <small id="live" style={{ color: "var(--live)" }}>
          {live}
        </small>
      </div>
      <form className="card p-6" onSubmit={create}>
        <label htmlFor="body">Describe the issue</label>
        <textarea
          id="body"
          className="field mt-2 min-h-28"
          minLength={3}
          maxLength={800}
          required
          value={body}
          onChange={(event) => setBody(event.target.value)}
        />
        <button className="btn mt-3">Save ticket</button>
        {status ? <p className="mt-2">{status}</p> : null}
      </form>
      <section id="list" className="grid gap-4">
        {tickets.length ? null : <p className="muted">No tickets yet.</p>}
        {tickets.map((ticket) => (
          <article key={ticket.id} className="card thread p-5">
            <p className={`chip ${ticket.status}`}>{ticket.status}</p>
            <p className="mt-3 whitespace-pre-wrap">{ticket.body}</p>
            {ticket.replies.map((reply, index) => (
              <p key={index} className="muted mt-3 whitespace-pre-wrap">
                Support · {reply.body}
              </p>
            ))}
            <div className="mt-4 flex gap-2">
              {ticket.status === "solved" || ticket.status === "closed" ? (
                <button className="btn btn-ghost" type="button" onClick={() => mark(ticket.id, "reopen")}>
                  Reopen
                </button>
              ) : (
                <button className="btn btn-ghost" type="button" onClick={() => mark(ticket.id, "solve")}>
                  Mark solved
                </button>
              )}
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
