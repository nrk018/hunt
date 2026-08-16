"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";

function VerifyInner() {
  const params = useSearchParams();
  const [msg, setMsg] = useState("Verifying…");
  useEffect(() => {
    const token = params.get("token");
    if (!token) {
      setMsg("Missing token");
      return;
    }
    api
      .verify(token)
      .then(() => setMsg("Email verified. You can close this tab."))
      .catch((e) => setMsg(e.message));
  }, [params]);
  return <p className="glass rounded-2xl px-6 py-4">{msg}</p>;
}

export default function VerifyPage() {
  return (
    <div className="grid min-h-screen place-items-center">
      <Suspense>
        <VerifyInner />
      </Suspense>
    </div>
  );
}
