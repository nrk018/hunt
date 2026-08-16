"use client";

import { useEffect, useState } from "react";
import { ResumeDrop } from "@/components/ResumeDrop";
import { api, type Profile, type ResumeInfo } from "@/lib/api";

export default function ResumePage() {
  const [info, setInfo] = useState<ResumeInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    api.resume().then(setInfo);
  }, []);

  async function onFile(file: File) {
    setBusy(true);
    setMsg("Updating your profile…");
    try {
      const res = await api.uploadResume(file);
      setInfo(res);
      setMsg("Profile updated. New Hunts will use this version.");
    } catch (err: any) {
      setMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  const p = info?.profile;

  return (
    <div className="space-y-4">
      <div className="glass space-y-4 rounded-2xl p-6">
        <h1 className="text-xl font-semibold">Resume</h1>
        <p className="text-sm text-white/50">
          Replace the file anytime. Hunt only keeps jobs that match the latest profile.
        </p>
        <ResumeDrop disabled={busy} onFile={onFile} />
        {info?.filename && <p className="text-xs text-white/40">Current file · {info.filename}</p>}
        {msg && <p className="text-sm text-white/60">{msg}</p>}
      </div>
      {p && <ProfileCard profile={p} />}
    </div>
  );
}

function ProfileCard({ profile }: { profile: Profile }) {
  return (
    <div className="glass space-y-3 rounded-2xl p-6 text-sm">
      <Row label="Target roles" value={(profile.target_roles || []).join(" · ")} />
      <Row label="Skills" value={(profile.skills || []).join(", ")} />
      <Row
        label="Seniority"
        value={[profile.seniority, profile.years_experience && `${profile.years_experience} yrs`]
          .filter(Boolean)
          .join(" · ")}
      />
      <Row label="Search queries" value={(profile.search_queries || []).join(" · ")} />
      {profile.summary && <p className="text-white/70">{profile.summary}</p>}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div>
      <p className="text-xs uppercase tracking-wide text-white/35">{label}</p>
      <p className="text-white/80">{value}</p>
    </div>
  );
}
