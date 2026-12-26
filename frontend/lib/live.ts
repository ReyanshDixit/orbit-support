"use client";

import { useEffect, useState } from "react";
import { api, Ticket } from "@/lib/api";

export function useTickets(staff: boolean) {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [live, setLive] = useState("Connecting");
  const path = staff ? "/api/staff/tickets" : "/api/tickets";
  const events = staff ? "/api/staff/events" : "/api/events";

  async function refresh() {
    const rows = await api<Ticket[]>(path);
    setTickets(rows);
    setLive("Live");
  }

  useEffect(() => {
    refresh().catch(() => setLive("Sync failed · reload"));
    const source = new EventSource(events);
    source.onmessage = () => {
      refresh().catch(() => setLive("Sync failed · reload"));
    };
    source.addEventListener("revoked", () => {
      source.close();
      window.location.replace("/signin");
    });
    source.onerror = () => setLive("Reconnecting…");
    return () => source.close();
  }, [staff]);

  return { tickets, live, refresh, setLive };
}
