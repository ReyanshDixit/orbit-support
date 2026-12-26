"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Assistant } from "@/components/Assistant";
import { api, ApiError, ProjectCard } from "@/lib/api";

type Lesson = {
  slug: string;
  title: string;
  body: string;
  version: number;
  projects: ProjectCard[];
};

function sections(body: string) {
  return body
    .trim()
    .split(/\n(?=## )/)
    .map((part) => {
      const lines = part.trim().split("\n");
      if (lines[0]?.startsWith("## ")) {
        return { heading: lines[0].slice(3), text: lines.slice(1).join("\n").trim() };
      }
      return { heading: "", text: part.trim() };
    });
}

export default function LessonPage() {
  const params = useParams<{ slug: string }>();
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");

  async function load() {
    setError("");
    try {
      setLesson(await api<Lesson>(`/api/lessons/${params.slug}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load this lesson.");
    }
  }

  useEffect(() => {
    load();
  }, [params.slug]);

  async function save() {
    try {
      await api(`/api/lessons/${params.slug}/save`, { method: "POST" });
      setSaved("Lesson saved.");
    } catch (err) {
      setSaved(err instanceof ApiError ? err.message : "Sign in to save this lesson.");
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
  if (!lesson) return <p className="muted">Loading lesson…</p>;

  return (
    <div className="grid gap-8">
      <article className="card p-8">
        <p className="chip">Published · v{lesson.version}</p>
        <h1 className="mt-3 text-5xl">{lesson.title}</h1>
        <div className="mt-6 grid gap-6 text-lg leading-8">
          {sections(lesson.body).map((section, index) => (
            <section key={index} id={`section-${index + 1}`}>
              {section.heading ? <h2 className="text-3xl">{section.heading}</h2> : null}
              <p className="mt-2 whitespace-pre-wrap">{section.text}</p>
            </section>
          ))}
        </div>
        <button className="btn mt-6" type="button" onClick={save}>
          Save lesson
        </button>
        {saved ? <p className="mt-2">{saved}</p> : null}
      </article>
      {lesson.projects.map((project) => (
        <Link key={project.slug} href={`/projects/${project.slug}`} className="card block p-6">
          <p className="chip">Practice project</p>
          <h2 className="mt-3 text-3xl">{project.title}</h2>
          <p className="muted mt-2">
            {project.required_skills.join(", ")} · {project.memory_mb} MB · {project.estimated_minutes} minutes
          </p>
        </Link>
      ))}
      <Assistant project={lesson.projects[0]?.slug} />
    </div>
  );
}
