"use client";

import { useEffect, useState } from "react";
import { api, ApiError, ProjectCard } from "@/lib/api";

type Queue = {
  lessons: { slug: string; id: number; title: string; version: number; status: string; body: string }[];
  projects: ProjectCard[];
};

export default function ReviewPage() {
  const [queue, setQueue] = useState<Queue>({ lessons: [], projects: [] });
  const [reason, setReason] = useState("Checked facts, examples, and license.");
  const [status, setStatus] = useState("");

  async function load() {
    try {
      setQueue(await api<Queue>("/api/review/queue"));
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not load the review queue.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function decideLesson(id: number, decision: string) {
    try {
      await api(`/api/review/lessons/${id}`, {
        method: "POST",
        body: JSON.stringify({ decision, reason }),
      });
      setStatus("Lesson decision saved.");
      await load();
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Review failed.");
    }
  }

  async function decideProject(slug: string, decision: string) {
    try {
      await api(`/api/review/projects/${slug}`, {
        method: "POST",
        body: JSON.stringify({ decision, reason }),
      });
      setStatus("Project decision saved.");
      await load();
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Review failed.");
    }
  }

  return (
    <div className="grid gap-6">
      <h1 className="text-4xl">Editorial review</h1>
      <label>
        Decision reason
        <input className="field mt-2" value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      {status ? <p>{status}</p> : null}
      <section className="grid gap-4">
        {queue.lessons.map((lesson) => (
          <article key={lesson.id} className="card p-5">
            <p className="chip">
              {lesson.status} · v{lesson.version}
            </p>
            <h2 className="mt-2 text-2xl">{lesson.title}</h2>
            <p className="muted mt-2 whitespace-pre-wrap">{lesson.body}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button className="btn" type="button" onClick={() => decideLesson(lesson.id, "approved")}>
                Publish
              </button>
              <button className="btn btn-ghost" type="button" onClick={() => decideLesson(lesson.id, "changes_requested")}>
                Request changes
              </button>
              <button className="btn btn-ghost" type="button" onClick={() => decideLesson(lesson.id, "withdrawn")}>
                Withdraw
              </button>
            </div>
          </article>
        ))}
        {queue.projects.map((project) => (
          <article key={project.slug} className="card p-5">
            <p className="chip">{project.review_status}</p>
            <h2 className="mt-2 text-2xl">{project.title}</h2>
            <p className="muted mt-2">{project.license}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button className="btn" type="button" onClick={() => decideProject(project.slug, "approved")}>
                Approve
              </button>
              <button className="btn btn-ghost" type="button" onClick={() => decideProject(project.slug, "rejected")}>
                Reject
              </button>
            </div>
          </article>
        ))}
        {!queue.lessons.length && !queue.projects.length ? (
          <p className="muted">No items waiting for review.</p>
        ) : null}
      </section>
    </div>
  );
}
