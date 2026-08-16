"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function CompaniesPage() {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => {
    api.companies().then(setRows);
  }, []);

  async function toggle(id: string) {
    await api.watch(id);
    api.companies().then(setRows);
  }

  return (
    <div className="space-y-3">
      {rows.map((c) => (
        <div key={c.id} className="glass flex items-center justify-between rounded-2xl px-4 py-3">
          <div>
            <p className="font-medium">{c.name}</p>
            <p className="text-xs text-white/40">
              {c.ats_kind} · {c.region} · {c.career_url}
            </p>
          </div>
          <button
            onClick={() => toggle(c.id)}
            className={`rounded-full px-3 py-1 text-sm ${c.watched ? "bg-accent" : "border border-white/15"}`}
          >
            {c.watched ? "Watching" : "Watch"}
          </button>
        </div>
      ))}
    </div>
  );
}
