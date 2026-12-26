"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Assistant } from "@/components/Assistant";
import { api, ApiError, ProjectCard } from "@/lib/api";

export default function ProjectPage() {
  const params = useParams<{ slug: string }>();
  const [project, setProject] = useState<ProjectCard | null>(null);
  const [error, setError] = useState("");
  const [score, setScore] = useState(4);
  const [ratingNote, setRatingNote] = useState("");
  const [report, setReport] = useState("");
  const [reportNote, setReportNote] = useState("");

  async function load() {
    setError("");
    try {
      setProject(await api<ProjectCard>(`/api/projects/${params.slug}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load this project.");
    }
  }

  useEffect(() => {
    load();
  }, [params.slug]);

  async function rate(event: FormEvent) {
    event.preventDefault();
    try {
      const result = await api<{ average_score: number; vote_count: number }>(
        `/api/projects/${params.slug}/rating`,
        { method: "PUT", body: JSON.stringify({ score }) },
      );
      setRatingNote(`Saved. Average ${result.average_score} from ${result.vote_count} votes.`);
      await load();
    } catch (err) {
      setRatingNote(err instanceof ApiError ? err.message : "Sign in to rate this project.");
    }
  }

  async function sendReport(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/reports", {
        method: "POST",
        body: JSON.stringify({
          kind: "broken_link",
          body: report,
          project_slug: params.slug,
        }),
      });
      setReport("");
      setReportNote("Report sent to a moderator.");
    } catch (err) {
      setReportNote(err instanceof ApiError ? err.message : "Could not send the report.");
    }
  }

  if (error) {
    return (
      <p role="alert">
        {error}{" "}
        <button className="btn btn-ghost" type="button" onClick={load}>
          Retry
        </button>
      </p>
    );
  }
  if (!project) return <p className="muted">Loading project…</p>;

  return (
    <div className="grid gap-8">
      <article className="card p-8">
        <p className="chip">Approved project</p>
        <h1 className="mt-3 text-5xl">{project.title}</h1>
        <p className="muted mt-3 text-lg">{project.summary}</p>
        {project.lesson ? (
          <p className="mt-3">
            Lesson: <Link href={`/lessons/${project.lesson.slug}`}>{project.lesson.title}</Link>
          </p>
        ) : null}
        <dl className="mt-6 grid gap-3 md:grid-cols-2">
          <div>
            <dt className="muted">Skills</dt>
            <dd>{project.required_skills.join(", ")}</dd>
          </div>
          <div>
            <dt className="muted">Memory</dt>
            <dd>{project.memory_mb} MB</dd>
          </div>
          <div>
            <dt className="muted">Estimated time</dt>
            <dd>{project.estimated_minutes} minutes</dd>
          </div>
          <div>
            <dt className="muted">Score</dt>
            <dd>
              {project.vote_count
                ? `${project.average_score} / 5 · ${project.vote_count} votes`
                : "No ratings yet"}
            </dd>
          </div>
          <div>
            <dt className="muted">Last review</dt>
            <dd>{project.last_reviewed_at ? project.last_reviewed_at.slice(0, 10) : "Pending"}</dd>
          </div>
          <div>
            <dt className="muted">License</dt>
            <dd>
              {project.license} · {project.commit_sha.slice(0, 12)}
            </dd>
          </div>
        </dl>
        <h2 className="mt-8 text-2xl">Setup</h2>
        <pre className="mt-3 whitespace-pre-wrap">{project.setup_steps}</pre>
        <h2 className="mt-8 text-2xl">Common problems</h2>
        <p className="mt-3">{project.common_problems}</p>
        <form className="mt-8 flex flex-wrap items-end gap-3" onSubmit={rate}>
          <label>
            Your rating
            <select
              className="field mt-2"
              value={score}
              onChange={(event) => setScore(Number(event.target.value))}
            >
              {[1, 2, 3, 4, 5].map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <button className="btn">Save rating</button>
        </form>
        {ratingNote ? <p className="mt-2">{ratingNote}</p> : null}
        <form className="mt-8" onSubmit={sendReport}>
          <label htmlFor="report">Report a broken link or unsafe content</label>
          <textarea
            id="report"
            className="field mt-2 min-h-24"
            minLength={3}
            required
            value={report}
            onChange={(event) => setReport(event.target.value)}
          />
          <button className="btn mt-3">Send to moderator</button>
        </form>
        {reportNote ? <p className="mt-2">{reportNote}</p> : null}
      </article>
      <Assistant project={project.slug} />
    </div>
  );
}
