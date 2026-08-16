"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, homeFor } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      const user = await api.login({ email, password });
      router.replace(homeFor(user));
    } catch (e: any) {
      setErr(e.message || "Login failed");
    }
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <form onSubmit={submit} className="glass w-full max-w-md space-y-4 rounded-3xl p-8">
        <h1 className="text-2xl font-semibold">Hunt</h1>
        <p className="text-sm text-white/50">Sign in to your career research agent.</p>
        <input
          type="email"
          required
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2"
        />
        <input
          type="password"
          required
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2"
        />
        {err && <p className="text-sm text-accent">{err}</p>}
        <button className="w-full rounded-full bg-accent py-2 font-medium">Sign in</button>
        <p className="text-center text-sm text-white/45">
          New here? <Link href="/signup" className="text-white">Create an account</Link>
        </p>
      </form>
    </div>
  );
}
