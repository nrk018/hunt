"use client";

import { useEffect, useState } from "react";
import { api, type HuntFilters, emptyFilters } from "@/lib/api";

export function HuntFilterPanel({ onChange }: { onChange?: (f: HuntFilters) => void }) {
  const [filters, setFilters] = useState<HuntFilters>(emptyFilters());
  const [saved, setSaved] = useState("");

  useEffect(() => {
    api.me().then((u) => {
      const next = { ...emptyFilters(), ...((u.prefs as { filters?: HuntFilters }).filters || {}) };
      setFilters(next);
      onChange?.(next);
    });
  }, []);

  function patch(part: Partial<HuntFilters>) {
    const next = { ...filters, ...part };
    setFilters(next);
    onChange?.(next);
  }

  async function save() {
    const user = await api.me();
    await api.updateMe({ prefs: { ...(user.prefs || {}), filters } });
    setSaved("Saved — Hunt now uses these filters.");
    setTimeout(() => setSaved(""), 2500);
  }

  return (
    <div className="glass space-y-3 rounded-2xl p-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium">Your filters</p>
        <p className="text-xs text-white/40">On top of the resume</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Locations">
          <input
            value={(filters.locations || []).join(", ")}
            onChange={(e) => patch({ locations: split(e.target.value) })}
            placeholder="Bengaluru, India, Remote"
            className={inputClass}
          />
        </Field>
        <Field label="Experience">
          <select
            value={filters.seniority || "any"}
            onChange={(e) => patch({ seniority: e.target.value })}
            className={inputClass}
          >
            <option value="any">Any</option>
            <option value="intern">Intern / new grad</option>
            <option value="junior">Junior</option>
            <option value="mid">Mid</option>
            <option value="senior">Senior</option>
            <option value="lead">Lead / staff</option>
          </select>
        </Field>
        <Field label="Workplace">
          <select
            value={filters.remote || "any"}
            onChange={(e) => patch({ remote: e.target.value as HuntFilters["remote"] })}
            className={inputClass}
          >
            <option value="any">Any</option>
            <option value="remote">Remote</option>
            <option value="onsite">On-site</option>
          </select>
        </Field>
        <Field label="Years (min – max)">
          <div className="flex gap-2">
            <input
              type="number"
              min={0}
              placeholder="Min"
              value={filters.min_years ?? ""}
              onChange={(e) => patch({ min_years: e.target.value === "" ? null : Number(e.target.value) })}
              className={inputClass}
            />
            <input
              type="number"
              min={0}
              placeholder="Max"
              value={filters.max_years ?? ""}
              onChange={(e) => patch({ max_years: e.target.value === "" ? null : Number(e.target.value) })}
              className={inputClass}
            />
          </div>
        </Field>
        <Field label="Extra roles">
          <input
            value={(filters.roles || []).join(", ")}
            onChange={(e) => patch({ roles: split(e.target.value) })}
            placeholder="Frontend intern, SDE intern"
            className={inputClass}
          />
        </Field>
        <Field label="Must include">
          <input
            value={(filters.keywords || []).join(", ")}
            onChange={(e) => patch({ keywords: split(e.target.value) })}
            placeholder="react, python"
            className={inputClass}
          />
        </Field>
        <Field label="Exclude">
          <input
            value={(filters.exclude || []).join(", ")}
            onChange={(e) => patch({ exclude: split(e.target.value) })}
            placeholder="staff, principal, sales"
            className={inputClass}
          />
        </Field>
      </div>
      <div className="flex items-center gap-3">
        <button onClick={save} className="rounded-full bg-white/10 px-4 py-1.5 text-sm">
          Save filters
        </button>
        {saved && <p className="text-xs text-white/50">{saved}</p>}
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-white/45">
      {label}
      <div className="mt-1">{children}</div>
    </label>
  );
}

const inputClass =
  "w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-white outline-none placeholder:text-white/30";

function split(value: string) {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}
