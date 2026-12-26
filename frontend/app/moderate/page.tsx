"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Report = {
  id: number;
  kind: string;
  body: string;
  status: string;
  username: string;
};

export default function ModeratePage() {
  const [reports, setReports] = useState<Report[]>([]);
  const [status, setStatus] = useState("");

  async function load() {
    try {
      setReports(await api<Report[]>("/api/moderation/reports"));
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not load reports.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function resolve(id: number, next: "resolved" | "dismissed") {
    try {
      await api(`/api/moderation/reports/${id}`, {
        method: "POST",
        body: JSON.stringify({ status: next, resolution: "Reviewed by the workspace moderator." }),
      });
      await load();
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not update the report.");
    }
  }

  return (
    <div className="grid gap-6">
      <h1 className="text-4xl">Moderation queue</h1>
      {status ? <p>{status}</p> : null}
      {reports.map((report) => (
        <article key={report.id} className="card p-5">
          <p className="chip">
            {report.kind} · {report.status}
          </p>
          <p className="mt-3">{report.body}</p>
          <p className="muted mt-2">Reported by {report.username}</p>
          {report.status === "open" ? (
            <div className="mt-4 flex gap-2">
              <button className="btn" type="button" onClick={() => resolve(report.id, "resolved")}>
                Resolve
              </button>
              <button className="btn btn-ghost" type="button" onClick={() => resolve(report.id, "dismissed")}>
                Dismiss
              </button>
            </div>
          ) : null}
        </article>
      ))}
      {!reports.length ? <p className="muted">No reports in this workspace.</p> : null}
    </div>
  );
}
