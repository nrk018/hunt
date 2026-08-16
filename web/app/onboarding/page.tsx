"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ResumeDrop } from "@/components/ResumeDrop";
import { api, type Profile } from "@/lib/api";

type Phase = "check" | "resume" | "reading" | "hunting" | "ready";

export default function OnboardingPage() {
  const router = useRouter();
  const [phase, setPhase] = useState<Phase>("check");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api
      .me()
      .then((user) => {
        if (user.profile_ready) router.replace("/feed");
        else setPhase("resume");
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  async function onFile(file: File) {
    setErr("");
    setPhase("reading");
    try {
      const res = await api.uploadResume(file);
      setProfile(res.profile);
      setPhase("hunting");
      try {
        await api.hunt();
      } catch {
        // Quota or hunt errors still open the app — feed shows the state.
      }
      setPhase("ready");
      router.replace("/feed");
    } catch (e: any) {
      setErr(e.message || "Could not read that resume");
      setPhase("resume");
    }
  }

  if (phase === "check") {
    return <Screen>Loading…</Screen>;
  }

  return (
    <div className="grid min-h-screen place-items-center px-4 py-10">
      <div className="glass w-full max-w-lg space-y-6 rounded-3xl p-8">
        <div>
          <p className="text-xs uppercase tracking-[0.2em] text-white/35">Step 1</p>
          <h1 className="mt-2 text-2xl font-semibold">Your resume</h1>
          <p className="mt-2 text-sm text-white/50">
            Hunt builds your profile from this file, then shows roles that fit. Nothing else yet.
          </p>
        </div>

        {phase === "resume" && <ResumeDrop onFile={onFile} />}

        {phase === "reading" && <Status title="Reading your resume" detail="Extracting roles, skills, and seniority." />}

        {phase === "hunting" && (
          <div className="space-y-4">
            {profile && <ProfilePreview profile={profile} />}
            <Status title="Finding roles that fit" detail="Matching against your titles and skills." />
          </div>
        )}

        {phase === "ready" && <Status title="Opening Hunt" detail="Your matches are ready." />}

        {err && <p className="text-sm text-accent">{err}</p>}
      </div>
    </div>
  );
}

function Screen({ children }: { children: string }) {
  return <div className="grid min-h-screen place-items-center text-white/50">{children}</div>;
}

function Status({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.03] px-5 py-6">
      <p className="font-medium">{title}</p>
      <p className="mt-1 text-sm text-white/45">{detail}</p>
    </div>
  );
}

function ProfilePreview({ profile }: { profile: Profile }) {
  const roles = (profile.target_roles || []).slice(0, 4).join(" · ");
  const skills = (profile.skills || []).slice(0, 8).join(", ");
  if (!roles && !skills) return null;
  return (
    <div className="space-y-3 rounded-2xl border border-white/10 bg-white/[0.03] px-5 py-5 text-sm">
      {roles && (
        <div>
          <p className="text-xs uppercase tracking-wide text-white/35">Target roles</p>
          <p className="mt-1 text-white/80">{roles}</p>
        </div>
      )}
      {skills && (
        <div>
          <p className="text-xs uppercase tracking-wide text-white/35">Skills</p>
          <p className="mt-1 text-white/80">{skills}</p>
        </div>
      )}
    </div>
  );
}
