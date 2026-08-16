"use client";

import { useEffect, useState } from "react";
import { api, type BoardLink } from "@/lib/api";

export function BoardLinks() {
  const [query, setQuery] = useState("");
  const [boards, setBoards] = useState<BoardLink[]>([]);

  useEffect(() => {
    api.openBoards().then((res) => {
      setQuery(res.query);
      setBoards(res.boards);
    });
  }, []);

  if (!boards.length) return null;

  return (
    <div className="glass space-y-2 rounded-2xl p-4">
      <p className="text-sm font-medium">Open in your account</p>
      <p className="text-xs text-white/40">
        Hunt does not log into these boards. Search opens in your session: {query || "your roles"}
      </p>
      <div className="flex flex-wrap gap-2">
        {boards.map((b) => (
          <a
            key={b.host}
            href={b.url}
            target="_blank"
            rel="noreferrer"
            className="rounded-full border border-white/10 px-3 py-1 text-xs text-white/70 hover:border-white/25"
          >
            {b.host.replace(".com", "").replace(".co.in", "")}
          </a>
        ))}
      </div>
    </div>
  );
}