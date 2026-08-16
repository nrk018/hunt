"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { api } from "@/lib/api";

function ResetInner() {
  const params = useSearchParams();
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState("");
  return (
    <form
      className="glass w-full max-w-md space-y-3 rounded-3xl p-8"
      onSubmit={async (e) => {
        e.preventDefault();
        const token = params.get("token") || "";
        try {
          await api.reset(token, password);
          setMsg("Password updated. Sign in.");
        } catch (err: any) {
          setMsg(err.message);
        }
      }}
    >
      <h1 className="text-xl font-semibold">Reset password</h1>
      <input
        type="password"
        required
        minLength={8}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className="w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2"
      />
      <button className="rounded-full bg-accent px-4 py-2 text-sm">Update</button>
      {msg && <p className="text-sm text-white/60">{msg}</p>}
    </form>
  );
}

export default function ResetPage() {
  return (
    <div className="grid min-h-screen place-items-center px-4">
      <Suspense>
        <ResetInner />
      </Suspense>
    </div>
  );
}
