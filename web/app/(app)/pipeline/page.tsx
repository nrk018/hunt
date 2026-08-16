"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const STAGES = ["saved", "applied", "interview", "offer", "rejected", "withdrawn"];

export default function PipelinePage() {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => {
    api.pipeline().then(setRows);
  }, []);
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {STAGES.map((stage) => (
        <section key={stage} className="glass rounded-2xl p-3">
          <h2 className="mb-2 px-1 text-xs uppercase tracking-wide text-white/40">{stage}</h2>
          <div className="space-y-2">
            {rows
              .filter((r) => r.stage === stage)
              .map((r) => (
                <div key={r.id} className="rounded-xl bg-white/5 px-3 py-2 text-sm">
                  <p className="font-medium">{r.title}</p>
                  <p className="text-white/45">{r.company}</p>
                </div>
              ))}
          </div>
        </section>
      ))}
    </div>
  );
}
