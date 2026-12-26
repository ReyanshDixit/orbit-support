"use client";

import { FormEvent, useState } from "react";
import { api, ApiError, AskResult } from "@/lib/api";
import { safeSourceHref } from "@/lib/safe";

export function Assistant({ project }: { project?: string }) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");

  async function ask(event?: FormEvent) {
    event?.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = await api<AskResult>("/api/ask", {
        method: "POST",
        body: JSON.stringify({ text: question, project }),
      });
      setResult(payload);
      if (payload.draft) setDraft(payload.draft.body);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the assistant.");
    } finally {
      setBusy(false);
    }
  }

  async function sendDraft() {
    if (!result?.draft) return;
    setBusy(true);
    setError("");
    try {
      const created = await api<{ id: string }>("/api/tickets", {
        method: "POST",
        body: JSON.stringify({
          text: draft,
          idempotency_key: result.draft.idempotency_key,
        }),
      });
      setStatus(`Ticket ${created.id} saved.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save the ticket.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card p-6">
      <p className="chip">Grounded assistant</p>
      <h2 className="mt-3 text-3xl">Ask with sources</h2>
      <p className="muted mt-2">
        Answers use approved guides only. If a fact cannot be checked, the assistant says so.
      </p>
      <form className="mt-5" onSubmit={ask}>
        <label htmlFor="question">Your question</label>
        <textarea
          id="question"
          className="field mt-2 min-h-28"
          minLength={3}
          maxLength={800}
          required
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Can I run this chatbot without a graphics card?"
        />
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="btn" disabled={busy}>
            Ask
          </button>
          {error ? (
            <button className="btn btn-ghost" type="button" onClick={() => ask()}>
              Retry
            </button>
          ) : null}
        </div>
      </form>
      {error ? (
        <p className="mt-3" role="alert" style={{ color: "var(--warn)" }}>
          {error}
        </p>
      ) : null}
      {result ? (
        <article className="mt-6 border-t pt-5" style={{ borderColor: "var(--line)" }} aria-live="polite">
          <p className="chip">{result.mode}</p>
          <p className="mt-3 whitespace-pre-wrap">{result.answer}</p>
          <div className="mt-4 grid gap-3">
            {result.sources.map((source) => (
              <details key={source.id} className="rounded-2xl border p-3" style={{ borderColor: "var(--line)" }}>
                <summary>
                  {source.title} · {source.version}
                </summary>
                <p className="muted mt-2 whitespace-pre-wrap">{source.body}</p>
                <a className="mt-2 inline-block" href={safeSourceHref(source.source)}>
                  Open source
                </a>
              </details>
            ))}
          </div>
          {result.draft ? (
            <div className="mt-5">
              <p className="muted">
                Draft for {result.draft.target_team}
                {result.draft.project ? ` · ${result.draft.project}` : ""}
              </p>
              <textarea
                className="field mt-2 min-h-28"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
              />
              <button className="btn mt-3" type="button" disabled={busy} onClick={sendDraft}>
                Send ticket
              </button>
            </div>
          ) : null}
          {status ? <p className="mt-3">{status}</p> : null}
        </article>
      ) : null}
    </section>
  );
}
