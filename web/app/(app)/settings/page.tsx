"use client";

import { useEffect, useState } from "react";
import { HuntFilterPanel } from "@/components/HuntFilters";
import { api, type User } from "@/lib/api";

export default function SettingsPage() {
  const [user, setUser] = useState<User | null>(null);
  const [country, setCountry] = useState("IN");
  const [city, setCity] = useState("");

  useEffect(() => {
    api.me().then((u) => {
      setUser(u);
      setCountry(u.home_country);
      setCity(u.home_city);
    });
  }, []);

  if (!user) return null;

  return (
    <div className="space-y-4">
      <div className="glass max-w-2xl space-y-4 rounded-2xl p-6">
        <h1 className="text-xl font-semibold">Settings</h1>
        <label className="block text-sm text-white/60">
          Home country
          <input
            value={country}
            onChange={(e) => setCountry(e.target.value)}
            className="mt-1 w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-white"
          />
        </label>
        <label className="block text-sm text-white/60">
          City
          <input
            value={city}
            onChange={(e) => setCity(e.target.value)}
            className="mt-1 w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-white"
          />
        </label>
        <button
          onClick={() => api.updateMe({ home_country: country, home_city: city })}
          className="rounded-full bg-accent px-4 py-2 text-sm"
        >
          Save
        </button>
        <button onClick={() => api.logout().then(() => (window.location.href = "/login"))} className="ml-2 text-sm text-white/50">
          Log out
        </button>
      </div>
      <div className="max-w-2xl">
        <HuntFilterPanel />
      </div>
    </div>
  );
}
