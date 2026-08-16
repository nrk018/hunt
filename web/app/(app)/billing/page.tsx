"use client";

import { useEffect, useState } from "react";
import { QuotaLines } from "@/components/Shell";
import { api, type Quota } from "@/lib/api";

export default function BillingPage() {
  const [data, setData] = useState<any>(null);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    api.catalog().then(setData);
  }, []);

  if (!data) return <p className="text-white/40">Loading billing…</p>;
  const quota: Quota = data.quota;

  async function sub(code: string) {
    const res: any = await api.subscribe(code);
    setMsg(res.activated ? "Pro activated (dev mode — add Razorpay keys for live checkout)." : "Checkout created.");
    api.catalog().then(setData);
  }
  async function pack(code: string) {
    const res: any = await api.pack(code);
    setMsg(res.granted ? "Credits added (dev mode)." : "Order created.");
    api.catalog().then(setData);
  }

  return (
    <div className="space-y-4">
      <section className="glass rounded-2xl p-5">
        <h1 className="text-xl font-semibold">Billing</h1>
        <div className="mt-3">
          <QuotaLines quota={quota} />
        </div>
        {msg && <p className="mt-3 text-sm text-accent">{msg}</p>}
      </section>
      <section className="grid gap-3 md:grid-cols-2">
        {data.plans
          .filter((p: any) => p.code !== "free")
          .map((p: any) => (
            <div key={p.code} className="glass rounded-2xl p-5">
              <h2 className="text-lg font-medium">{p.name}</h2>
              <p className="text-sm text-white/50">
                ₹{(p.price_paise / 100).toFixed(0)} / month · {p.monthly_allowance} searches
              </p>
              <button
                onClick={() => sub(p.code)}
                className="mt-4 rounded-full bg-accent px-4 py-2 text-sm"
              >
                Subscribe
              </button>
            </div>
          ))}
      </section>
      <section className="glass rounded-2xl p-5">
        <h2 className="mb-3 font-medium">Credit packs</h2>
        <div className="flex flex-wrap gap-2">
          {data.packs.map((p: any) => (
            <button
              key={p.code}
              onClick={() => pack(p.code)}
              className="rounded-full border border-white/15 px-4 py-2 text-sm"
            >
              {p.searches} searches · ₹{(p.price_paise / 100).toFixed(0)}
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
