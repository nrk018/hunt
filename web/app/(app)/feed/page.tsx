"use client";

import { useEffect, useState } from "react";
import { BoardLinks } from "@/components/BoardLinks";
import { HuntFilterPanel } from "@/components/HuntFilters";
import { JobCard } from "@/components/JobCard";
import { PasteJob } from "@/components/PasteJob";
import { api, emptyFilters, type HuntFilters, type Job } from "@/lib/api";

export default function FeedPage() {
  const [lane, setLane] = useState<"all" | "regional" | "global">("all");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [filters, setFilters] = useState<HuntFilters>(emptyFilters());

  function load(next = lane) {
    api.jobs(next === "all" ? undefined : next).then(setJobs).catch(() => setJobs([]));
  }

  useEffect(() => {
    load(lane);
  }, [lane]);

  async function hunt() {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const me = await api.me();
      await api.updateMe({ prefs: { ...(me.prefs || {}), filters } });
      const res = await api.hunt();
      if (res.reason === "no_profile") setError(res.hint || "Upload a resume first.");
      else if (res.hint) setNote(res.hint);
      load(lane);
    } catch (e: any) {
      if (e.status === 402) setError("Quota used up — subscribe or buy credits.");
      else setError(e.message || "Hunt failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <HuntFilterPanel onChange={setFilters} />
      <PasteJob
        onScored={(job) => {
          setNote(`Scored ${job.company} — ${job.title} at ${Math.round(job.score ?? 0)}.`);
          setJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]);
          load(lane);
        }}
      />
      <BoardLinks />
      <div className="flex items-center justify-between gap-3">
        <div className="glass inline-flex rounded-full p-1 text-sm">
          {(["all", "regional", "global"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setLane(tab)}
              className={`rounded-full px-4 py-1.5 capitalize ${
                lane === tab ? "bg-accent text-white" : "text-white/60"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
        <button
          onClick={hunt}
          disabled={busy}
          className="rounded-full bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Hunting…" : "Hunt now"}
        </button>
      </div>
      {error && <p className="text-sm text-accent">{error}</p>}
      {note && <p className="text-sm text-white/50">{note}</p>}
      <div className="space-y-3">
        {jobs.map((job) => (
          <JobCard key={job.id} job={job} />
        ))}
        {jobs.length === 0 && (
          <p className="glass rounded-2xl p-6 text-sm text-white/50">
            No live openings in this view yet. Hunt now pulls current postings from company job APIs.
          </p>
        )}
      </div>
    </div>
  );
}
