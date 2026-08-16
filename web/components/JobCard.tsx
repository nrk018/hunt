import Link from "next/link";
import type { Job } from "@/lib/api";

export function JobCard({ job }: { job: Job }) {
  const score = job.score != null ? Math.round(job.score) : "–";
  return (
    <Link
      href={`/jobs/${job.id}`}
      className="glass flex gap-4 rounded-2xl p-4 transition hover:border-white/20"
    >
      <div className="flex w-12 shrink-0 flex-col items-center justify-center text-accent">
        <span className="text-lg font-semibold">{score}</span>
        <span className="text-[10px] uppercase tracking-wide text-white/40">match</span>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2 text-xs text-white/45">
          <span>{job.company}</span>
          <span>·</span>
          <span>{job.location || job.lane}</span>
          <span className="rounded-full border border-white/10 px-2 py-0.5">{job.lane}</span>
          {job.pasted && (
            <span className="rounded-full border border-white/10 px-2 py-0.5">you pasted</span>
          )}
          {job.completeness === "search_snippet" && (
            <span className="rounded-full border border-white/10 px-2 py-0.5">from search</span>
          )}
        </div>
        <h3 className="mt-1 truncate text-base font-medium text-white">{job.title}</h3>
        <p className="mt-1 line-clamp-2 text-sm text-white/55">
          {job.explanation || "Run a Hunt to score this against your resume."}
        </p>
        {job.missing_skills?.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {job.missing_skills.slice(0, 4).map((s) => (
              <span key={s} className="rounded-full bg-white/5 px-2 py-0.5 text-[11px] text-white/50">
                missing {s}
              </span>
            ))}
          </div>
        )}
      </div>
    </Link>
  );
}
