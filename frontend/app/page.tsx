"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { Assistant } from "@/components/Assistant";
import { api, LessonCard, ProjectCard } from "@/lib/api";

export default function HomePage() {
  const [query, setQuery] = useState("");
  const [lessons, setLessons] = useState<LessonCard[]>([]);
  const [projects, setProjects] = useState<ProjectCard[]>([]);
  const [error, setError] = useState("");

  async function load(search = "") {
    setError("");
    try {
      if (search.trim().length >= 2) {
        const found = await api<{ lessons: LessonCard[]; projects: ProjectCard[] }>(
          `/api/search?q=${encodeURIComponent(search)}`,
        );
        setLessons(found.lessons);
        setProjects(found.projects);
        return;
      }
      const [lessonRows, projectRows] = await Promise.all([
        api<LessonCard[]>("/api/lessons"),
        api<ProjectCard[]>("/api/projects"),
      ]);
      setLessons(lessonRows);
      setProjects(projectRows);
    } catch {
      setError("Could not load the library. Try again.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  function onSearch(event: FormEvent) {
    event.preventDefault();
    load(query);
  }

  return (
    <div className="grid gap-8">
      <section className="grid gap-4">
        <p className="chip">College learning workspace</p>
        <h1 className="text-5xl md:text-6xl">What would you like to learn?</h1>
        <p className="muted max-w-2xl text-lg">
          Read a public lesson, try the linked project, and ask for help without leaving the page.
        </p>
        <form className="card flex flex-col gap-3 p-4 md:flex-row" onSubmit={onSearch}>
          <input
            id="search"
            className="field"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search lessons and projects"
          />
          <button className="btn">Search</button>
        </form>
        {error ? (
          <p role="alert">
            {error}{" "}
            <button className="btn btn-ghost" type="button" onClick={() => load(query)}>
              Retry
            </button>
          </p>
        ) : null}
      </section>
      <section className="grid gap-5 md:grid-cols-2">
        {lessons.map((lesson) => (
          <Link key={lesson.slug} href={`/lessons/${lesson.slug}`} className="card block p-6">
            <p className="chip">Lesson · v{lesson.version}</p>
            <h2 className="mt-3 text-3xl">{lesson.title}</h2>
            <p className="muted mt-2">Open the published guide and the project that follows it.</p>
          </Link>
        ))}
        {projects.map((project) => (
          <Link key={project.slug} href={`/projects/${project.slug}`} className="card block p-6">
            <p className="chip">Project</p>
            <h2 className="mt-3 text-3xl">{project.title}</h2>
            <p className="muted mt-2">{project.summary}</p>
            <p className="mt-4 text-sm">
              {project.memory_mb} MB · {project.estimated_minutes} min ·{" "}
              {project.vote_count
                ? `${project.average_score} / 5 from ${project.vote_count} votes`
                : "No ratings yet"}
            </p>
          </Link>
        ))}
      </section>
      <Assistant />
    </div>
  );
}
