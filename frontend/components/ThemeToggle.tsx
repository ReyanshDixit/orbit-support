"use client";

import { useEffect, useState } from "react";

export function ThemeToggle() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const stored = localStorage.getItem("fieldbook-theme");
    const next = stored ? stored === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
  }, []);

  function toggle() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("fieldbook-theme", next ? "dark" : "light");
  }

  return (
    <button className="btn btn-ghost" type="button" onClick={toggle} aria-label="Toggle color theme">
      {dark ? "Light" : "Dark"}
    </button>
  );
}
