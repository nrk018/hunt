"use client";

import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, type Job } from "@/lib/api";

export default function JobPage() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<Job | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    api.job(id).then(setJob).catch((e) => setErr(e.message));
  }, [id]);

  const parsed = useMemo(() => (job ? parseJob(job) : null), [job]);

  if (err) return <p className="text-accent">{err}</p>;
  if (!job || !parsed) return <p className="text-white/40">Loading…</p>;

  const apply = job.apply_url || job.career_url;
  const company = parsed.company;
  const score = job.score != null ? Math.round(job.score) : null;

  return (
    <div className="space-y-4">
      <article className="glass overflow-hidden rounded-2xl">
        <div className="h-1 bg-gradient-to-r from-accent via-orange-400 to-transparent" />
        <div className="p-6">
          <div className="flex flex-wrap items-start justify-between gap-5">
            <div className="flex min-w-0 items-start gap-4">
              <Avatar name={company.name} />
              <div className="min-w-0">
                <p className="text-sm text-white/50">{company.name}</p>
                <h1 className="mt-1 text-2xl font-semibold leading-tight">{job.title}</h1>
                <div className="mt-3 flex flex-wrap gap-2">
                  {parsed.location && <Chip>{parsed.location}</Chip>}
                  {company.industry && <Chip>{company.industry}</Chip>}
                  {company.size && <Chip>{company.size}</Chip>}
                  {job.lane && <Chip>{job.lane}</Chip>}
                  {job.pasted && <Chip>from your browser</Chip>}
                </div>
              </div>
            </div>
            {score != null && (
              <div
                className="grid h-[4.5rem] w-[4.5rem] shrink-0 place-items-center rounded-full"
                style={{
                  background: `conic-gradient(#ff4500 ${score}%, rgba(255,255,255,0.08) 0)`,
                }}
              >
                <div className="grid h-14 w-14 place-items-center rounded-full bg-[#121214] text-center">
                  <span className="text-lg font-semibold text-accent">{score}</span>
                </div>
              </div>
            )}
          </div>
          {job.explanation && <p className="mt-5 text-sm leading-6 text-white/70">{job.explanation}</p>}
          {job.missing_skills?.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1">
              {job.missing_skills.map((s) => (
                <Chip key={s}>gap · {s}</Chip>
              ))}
            </div>
          )}
          <div className="mt-5 flex flex-wrap gap-2">
            {apply && (
              <a href={apply} target="_blank" rel="noreferrer" className="rounded-full bg-accent px-4 py-2 text-sm">
                Open this role
              </a>
            )}
            <button
              onClick={async () => {
                await api.setStage(job.id, "saved");
                setSaved("Saved to pipeline");
              }}
              className="rounded-full border border-white/15 px-4 py-2 text-sm"
            >
              Save to pipeline
            </button>
            {saved && <span className="self-center text-xs text-white/45">{saved}</span>}
          </div>
        </div>
      </article>

      <section className="glass rounded-2xl p-6">
        <h2 className="mb-4 font-medium">Company</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Fact label="Employer" value={company.name} />
          <Fact label="Industry" value={company.industry} />
          <Fact label="Size" value={company.size} />
          <Fact label="Location" value={parsed.location || company.headquarters} />
        </div>
        {company.about && <p className="mt-4 text-sm leading-6 text-white/65">{company.about}</p>}
        {!company.industry && !company.size && !company.about && (
          <p className="mt-1 text-sm text-white/40">
            Reload the Hunt extension and score this LinkedIn page again to pull industry and company size.
          </p>
        )}
      </section>

      {parsed.hasReqs && (
        <section className="glass rounded-2xl p-6">
          <h2 className="mb-4 font-medium">What they ask for</h2>
          {parsed.must.length > 0 && (
            <ReqGroup title="Must have" items={parsed.must} />
          )}
          {parsed.nice.length > 0 && (
            <ReqGroup title="Nice to have" items={parsed.nice} />
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {parsed.years != null && <Chip>{parsed.years}+ years</Chip>}
            {parsed.education && <Chip>{parsed.education}</Chip>}
          </div>
        </section>
      )}

      <section className="glass rounded-2xl p-6">
        <h2 className="mb-4 font-medium">About the role</h2>
        <JobBody sections={parsed.sections} fallback={job.description || ""} />
      </section>

      <section className="glass rounded-2xl p-6">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-medium">Interview intel</h2>
          <button
            disabled={refreshing}
            onClick={async () => {
              setRefreshing(true);
              try {
                const data: any = await api.refreshInterview(job.id);
                setJob({ ...job, interview: data.interview });
              } finally {
                setRefreshing(false);
              }
            }}
            className="text-xs text-accent disabled:opacity-50"
          >
            {refreshing ? "Refreshing…" : "Refresh (uses a search)"}
          </button>
        </div>
        <p className="text-sm leading-6 text-white/70">
          {job.interview?.brief || "Refresh to pull public interview notes for this company and role."}
        </p>
        {!!job.interview?.process?.length && (
          <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-white/55">
            {job.interview.process.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
        <div className="mt-4 space-y-2">
          {job.interview?.hits?.map((h) => (
            <a
              key={h.url}
              href={h.url}
              target="_blank"
              rel="noreferrer"
              className="block rounded-xl border border-white/10 px-3 py-2 text-sm text-white/70 hover:text-white"
            >
              <span className="text-white/40">{h.site}</span> · {h.title}
              {h.kind === "locked_link" ? " · open in your account" : ""}
            </a>
          ))}
        </div>
      </section>
    </div>
  );
}

function Avatar({ name }: { name: string }) {
  const letter = (name || "?").replace(/^unknown.*/i, "?").charAt(0).toUpperCase();
  return (
    <div className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-accent/15 text-lg font-semibold text-accent">
      {letter}
    </div>
  );
}

function Chip({ children }: { children: React.ReactNode }) {
  return <span className="rounded-full border border-white/10 px-2.5 py-1 text-xs text-white/60">{children}</span>;
}

function Fact({ label, value }: { label: string; value?: string }) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] px-3 py-2">
      <p className="text-[11px] uppercase tracking-wide text-white/35">{label}</p>
      <p className="mt-0.5 text-sm text-white/80">{value || "—"}</p>
    </div>
  );
}

function ReqGroup({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="mb-4">
      <p className="mb-2 text-xs uppercase tracking-wide text-white/40">{title}</p>
      <div className="flex flex-wrap gap-1.5">
        {items.map((s) => (
          <Chip key={s}>{s}</Chip>
        ))}
      </div>
    </div>
  );
}

function JobBody({ sections, fallback }: { sections: { title: string; body: string }[]; fallback: string }) {
  if (!sections.length && !fallback.trim()) {
    return <p className="text-sm text-white/40">No description was captured from that page.</p>;
  }
  const blocks = sections.length ? sections : [{ title: "", body: fallback }];
  return (
    <div className="max-h-[32rem] space-y-5 overflow-auto pr-1">
      {blocks.map((section) => (
        <div key={section.title + section.body.slice(0, 24)}>
          {section.title && <h3 className="mb-2 text-sm font-medium text-white">{section.title}</h3>}
          <SectionText text={section.body} />
        </div>
      ))}
    </div>
  );
}

function SectionText({ text }: { text: string }) {
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  const bullets = lines.filter((l) => /^[-•*●]/.test(l) || /^\d+[.)]/.test(l));
  if (bullets.length >= 2 && bullets.length >= lines.length - 1) {
    return (
      <ul className="list-disc space-y-1.5 pl-5 text-sm leading-6 text-white/70">
        {lines.map((l) => (
          <li key={l}>{l.replace(/^[-•*●]\s*/, "").replace(/^\d+[.)]\s*/, "")}</li>
        ))}
      </ul>
    );
  }
  return (
    <div className="space-y-3 text-sm leading-6 text-white/70">
      {text
        .split(/\n{2,}/)
        .map((p) => p.trim())
        .filter(Boolean)
        .map((p) => (
          <p key={p.slice(0, 40)}>{p}</p>
        ))}
    </div>
  );
}

const HEADINGS = [
  "roles and responsibilities",
  "roles & responsibilities",
  "must-have skills",
  "must have skills",
  "must have",
  "nice to have",
  "professional & technical skills",
  "professional and technical skills",
  "additional information",
  "about the job",
  "about the role",
  "about the company",
  "qualifications",
  "requirements",
  "what you'll do",
  "what you will do",
  "preferred skills",
  "required skills",
];

function parseJob(job: Job) {
  const info = job.company_info || {};
  const reqs = job.requirements || {};
  const sections = splitDescription(job.description || "");
  const fromText = inferReqs(job.description || "");
  const must = listOf(reqs.must_haves).length ? listOf(reqs.must_haves) : fromText.must;
  const nice = listOf(reqs.nice_to_haves).length ? listOf(reqs.nice_to_haves) : fromText.nice;
  const years = typeof reqs.years === "number" ? reqs.years : fromText.years;
  const education = typeof reqs.education === "string" && reqs.education ? reqs.education : fromText.education;
  const location =
    job.location ||
    (typeof reqs.location === "string" ? reqs.location : "") ||
    fromText.location ||
    info.headquarters ||
    "";
  const companyName =
    (info.name && !/^unknown/i.test(info.name) ? info.name : "") ||
    (job.company && !/^unknown/i.test(job.company) ? job.company : "") ||
    "Company not listed";
  return {
    company: {
      name: companyName,
      industry: info.industry || "",
      size: info.size || "",
      headquarters: info.headquarters || "",
      about: info.about || "",
    },
    location,
    must,
    nice,
    years,
    education,
    hasReqs: must.length + nice.length > 0 || years != null || Boolean(education),
    sections,
  };
}

function listOf(value: unknown): string[] {
  return Array.isArray(value) ? value.map((v) => String(v).trim()).filter(Boolean) : [];
}

function splitDescription(text: string): { title: string; body: string }[] {
  const raw = text.replace(/\r\n/g, "\n").trim();
  if (!raw) return [];
  const pattern = new RegExp(`(?:^|\\n)\\s*(${HEADINGS.map(escapeRe).join("|")})\\s*:?\\s*(?=\\n|$)`, "gi");
  const matches = [...raw.matchAll(pattern)];
  if (!matches.length) {
    const inline = new RegExp(`(${HEADINGS.map(escapeRe).join("|")})\\s*:`, "gi");
    const found = [...raw.matchAll(inline)];
    if (!found.length) return [{ title: "", body: raw }];
    const out: { title: string; body: string }[] = [];
    if (found[0].index && found[0].index > 0) {
      out.push({ title: "", body: raw.slice(0, found[0].index).trim() });
    }
    found.forEach((m, i) => {
      const start = (m.index || 0) + m[0].length;
      const end = i + 1 < found.length ? found[i + 1].index || raw.length : raw.length;
      out.push({ title: titleCase(m[1]), body: raw.slice(start, end).trim() });
    });
    return out.filter((s) => s.body);
  }
  const out: { title: string; body: string }[] = [];
  if ((matches[0].index || 0) > 0) {
    out.push({ title: "", body: raw.slice(0, matches[0].index).trim() });
  }
  matches.forEach((m, i) => {
    const start = (m.index || 0) + m[0].length;
    const end = i + 1 < matches.length ? matches[i + 1].index || raw.length : raw.length;
    out.push({ title: titleCase(m[1]), body: raw.slice(start, end).trim() });
  });
  return out.filter((s) => s.body);
}

function inferReqs(text: string) {
  const sections = splitDescription(text);
  const find = (...keys: string[]) =>
    sections.find((s) => keys.some((k) => s.title.toLowerCase().includes(k)))?.body || "";
  const must = bullets(find("must have", "required", "technical skills", "qualifications"));
  const nice = bullets(find("nice to have", "preferred"));
  const extra = find("additional");
  const blob = `${text}\n${extra}`;
  const ym = blob.match(/(?:at least|minimum)?\s*(\d+)\+?\s*(?:years?|yrs)\b/i);
  const education = /b\.?\s*tech|bachelor|b\.e\./i.test(blob) ? "Bachelor's (B.Tech or equivalent)" : "";
  const loc = blob.match(/location\s*[:\-]\s*([^\n.]{3,80})/i);
  return {
    must: must.slice(0, 12),
    nice: nice.slice(0, 8),
    years: ym ? Number(ym[1]) : null,
    education,
    location: loc?.[1]?.trim() || "",
  };
}

function bullets(block: string): string[] {
  if (!block) return [];
  const lines = block
    .split("\n")
    .map((l) => l.replace(/^[-•*●]\s*/, "").replace(/^\d+[.)]\s*/, "").trim())
    .filter((l) => l.length > 2 && l.length < 160);
  if (lines.length) return lines;
  return block
    .split(/[•●;]/)
    .map((b) => b.trim())
    .filter((b) => b.length > 2 && b.length < 80);
}

function titleCase(value: string) {
  return value
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .replace(/\bAnd\b/g, "and");
}

function escapeRe(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
