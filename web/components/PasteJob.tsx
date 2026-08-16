"use client";

import { useState } from "react";
import { api, type Job } from "@/lib/api";

export function PasteJob({ onScored }: { onScored: (job: Job) => void }) {
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [showText, setShowText] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [last, setLast] = useState<Job | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const res = await api.pasteJob(url, text);
      setUrl("");
      setText("");
      setLast(res.job);
      onScored(res.job);
    } catch (e: any) {
      if (e.status === 402) setError("Quota used up — subscribe or buy credits.");
      else if (e.status === 422) {
        setShowText(true);
        setError(e.message || "This page is behind a login. Paste the job text.");
      } else setError(e.message || "Could not score that posting.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="glass space-y-3 rounded-2xl p-4">
      <div>
        <p className="text-sm font-medium">Score a job you found</p>
        <p className="text-xs text-white/40">
          Greenhouse, Lever, and public career pages work from a URL. For LinkedIn, load the Hunt Chrome extension and score the page you already opened — or paste the job text here.
        </p>
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://boards.greenhouse.io/… or a career page"
          className={inputClass}
        />
        <button
          onClick={submit}
          disabled={busy || !url.trim()}
          className="rounded-full bg-white/10 px-4 py-2 text-sm disabled:opacity-50"
        >
          {busy ? "Scoring…" : "Score"}
        </button>
      </div>
      <button onClick={() => setShowText((v) => !v)} className="text-xs text-accent">
        {showText ? "Hide pasted text" : "LinkedIn / Naukri? Paste the job text"}
      </button>
      {showText && (
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={5}
          placeholder="Title, company, and the description you can see while logged in."
          className={inputClass}
        />
      )}
      {error && <p className="text-sm text-accent">{error}</p>}
      {last && (
        <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-2">
          <div className="text-center">
            <p className="text-2xl font-semibold text-accent">{Math.round(last.score ?? 0)}</p>
            <p className="text-[10px] uppercase text-white/40">match</p>
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm text-white">
              {last.company} — {last.title}
            </p>
            <p className="line-clamp-2 text-xs text-white/50">{last.explanation}</p>
          </div>
        </div>
      )}
    </div>
  );
}

const inputClass =
  "w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-white outline-none placeholder:text-white/30";
