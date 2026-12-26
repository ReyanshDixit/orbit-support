"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

export default function SignInPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const account = await api<{ role: string }>("/api/login", {
        method: "POST",
        body: JSON.stringify({
          workspace: String(form.get("workspace") || "").trim().toLowerCase(),
          username: String(form.get("username") || "").trim().toLowerCase(),
          password: String(form.get("password") || ""),
        }),
      });
      new BroadcastChannel("fieldbook-session").postMessage("signed-in");
      if (account.role === "support_agent") router.replace("/staff");
      else if (account.role === "reviewer") router.replace("/review");
      else if (account.role === "moderator") router.replace("/moderate");
      else router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign in failed.");
      setBusy(false);
    }
  }

  return (
    <section className="card mx-auto max-w-lg p-8">
      <p className="chip">Workspace access</p>
      <h1 className="mt-3 text-4xl">Sign in</h1>
      <p className="muted mt-2">Use the account your college workspace created.</p>
      <form className="mt-6 grid gap-3" onSubmit={onSubmit}>
        <label htmlFor="workspace">Workspace</label>
        <input id="workspace" name="workspace" className="field" required maxLength={48} placeholder="northridge" />
        <label htmlFor="username">Username</label>
        <input id="username" name="username" className="field" required maxLength={48} autoComplete="username" />
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          className="field"
          type="password"
          required
          minLength={12}
          maxLength={128}
          autoComplete="current-password"
        />
        <button className="btn" disabled={busy}>
          Sign in
        </button>
        <p id="error" role="alert" style={{ color: "var(--warn)" }}>
          {error}
        </p>
      </form>
    </section>
  );
}
