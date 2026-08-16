"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, homeFor } from "@/lib/api";

export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      const user = await api.signup({ email, password });
      router.replace(homeFor(user));
    } catch (e: any) {
      setErr(typeof e.payload?.detail === "string" ? e.payload.detail : e.message);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <form onSubmit={submit} className="glass w-full max-w-md space-y-4 rounded-3xl p-8">
        <h1 className="text-2xl font-semibold">Join Hunt</h1>
        <p className="text-sm text-white/50">Create an account. Next you only upload a resume.</p>
        <input className="w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2" type="email" required placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <input className="w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2" type="password" required minLength={8} placeholder="Password (8+)" value={password} onChange={(e) => setPassword(e.target.value)} />
        {err && <p className="text-sm text-accent">{err}</p>}
        <button className="w-full rounded-full bg-accent py-2 font-medium">Continue</button>
        <p className="text-center text-sm text-white/45">
          Have an account? <Link href="/login" className="text-white">Sign in</Link>
        </p>
      </form>
    </div>
  );
}
