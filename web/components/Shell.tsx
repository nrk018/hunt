"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type Quota, type User } from "@/lib/api";

const NAV = [
  { href: "/feed", label: "Feed" },
  { href: "/pipeline", label: "Pipeline" },
  { href: "/companies", label: "Companies" },
  { href: "/resume", label: "Resume" },
  { href: "/billing", label: "Billing" },
  { href: "/settings", label: "Settings" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    api
      .me()
      .then((next) => {
        if (!next.profile_ready) {
          router.replace("/onboarding");
          return;
        }
        setUser(next);
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  if (!user) {
    return <div className="grid min-h-screen place-items-center text-white/50">Loading Hunt…</div>;
  }

  return (
    <div className="min-h-screen">
      <header className="glass-strong sticky top-0 z-20 mx-auto flex max-w-6xl items-center gap-4 rounded-b-2xl px-4 py-3">
        <Link href="/feed" className="text-lg font-semibold tracking-tight">
          Hunt
        </Link>
        <div className="hidden flex-1 md:block">
          <input
            placeholder="Search roles, companies…"
            className="w-full rounded-full border border-white/10 bg-white/5 px-4 py-2 text-sm outline-none placeholder:text-white/35"
          />
        </div>
        <QuotaPill quota={user.quota} />
        <span className="hidden text-sm text-white/60 sm:inline">{user.email}</span>
      </header>
      <div className="mx-auto grid max-w-6xl grid-cols-1 gap-5 px-4 py-6 lg:grid-cols-[200px_minmax(0,1fr)_260px]">
        <nav className="h-fit space-y-1 lg:sticky lg:top-24">
          {NAV.map((item) => {
            const active = path.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`block rounded-full px-4 py-2 text-sm ${
                  active ? "glass text-white" : "text-white/60 hover:text-white"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
        <main>{children}</main>
        <aside className="hidden h-fit space-y-4 lg:sticky lg:top-24 lg:block">
          <div className="glass rounded-2xl p-4 text-sm text-white/70">
            <p className="mb-2 font-medium text-white">How Hunt works</p>
            Regional jobs for {user.home_country}
            {user.home_city ? ` · ${user.home_city}` : ""}. Global only if the listing allows other-country applicants.
          </div>
          <div className="glass rounded-2xl p-4 text-sm text-white/70">
            <p className="mb-2 font-medium text-white">Quota</p>
            <QuotaLines quota={user.quota} />
          </div>
        </aside>
      </div>
    </div>
  );
}

function QuotaPill({ quota }: { quota: Quota }) {
  const left = quota.sub_remaining || quota.free_remaining || quota.credits;
  return (
    <Link
      href="/billing"
      className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-white/80"
    >
      {left} left
    </Link>
  );
}

export function QuotaLines({ quota }: { quota: Quota }) {
  return (
    <ul className="space-y-1 text-white/65">
      <li>Plan · {quota.plan_name}</li>
      {quota.plan === "free" ? (
        <li>
          Free · {quota.free_remaining}/{quota.free_limit}
        </li>
      ) : (
        <li>
          Sub · {quota.sub_remaining}/{quota.sub_limit}
        </li>
      )}
      <li>Credits · {quota.credits}</li>
    </ul>
  );
}
