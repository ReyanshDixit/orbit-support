"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";
import { api, Session } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";

export function Shell({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({ signed_in: false });
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    api<Session>("/api/session")
      .then(setSession)
      .catch(() => setSession({ signed_in: false }));
    const channel = new BroadcastChannel("fieldbook-session");
    channel.onmessage = (event) => {
      if (event.data === "signed-out") {
        setSession({ signed_in: false });
        router.replace("/signin");
      } else {
        api<Session>("/api/session")
          .then(setSession)
          .catch(() => setSession({ signed_in: false }));
      }
    };
    return () => channel.close();
  }, [pathname, router]);

  async function signOut() {
    await api("/api/logout", { method: "POST" });
    new BroadcastChannel("fieldbook-session").postMessage("signed-out");
    setSession({ signed_in: false });
    router.replace("/signin");
  }

  return (
    <div className="min-h-screen">
      <header className="border-b" style={{ borderColor: "var(--line)" }}>
        <div className="shell flex flex-wrap items-center gap-3 py-4">
          <Link href="/" className="display text-2xl font-semibold">
            AI Fieldbook
          </Link>
          <nav className="flex flex-wrap items-center gap-3 text-sm muted">
            <Link href="/">Learn</Link>
            {session.role === "student" ? <Link href="/tickets">My tickets</Link> : null}
            {session.role === "support_agent" ? <Link href="/staff">Inbox</Link> : null}
            {session.role === "reviewer" || session.role === "moderator" ? (
              <Link href="/review">Review</Link>
            ) : null}
            {session.role === "moderator" ? <Link href="/moderate">Moderation</Link> : null}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle />
            {session.signed_in ? (
              <>
                <span className="chip">
                  {session.username} · {session.workspace}
                </span>
                <button className="btn btn-ghost" id="logout" type="button" onClick={signOut}>
                  Sign out
                </button>
              </>
            ) : (
              <Link className="btn" href="/signin">
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>
      <main className="shell py-10">{children}</main>
    </div>
  );
}
