"use client";

import { useRef, useState } from "react";

type Props = {
  disabled?: boolean;
  onFile: (file: File) => void;
};

export function ResumeDrop({ disabled, onFile }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  function take(file?: File | null) {
    if (!file || disabled) return;
    onFile(file);
  }

  return (
    <label
      className={`block cursor-pointer rounded-2xl border border-dashed px-6 py-14 text-center transition ${
        over ? "border-accent bg-accent/10" : "border-white/20 bg-white/[0.03]"
      } ${disabled ? "pointer-events-none opacity-50" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        take(e.dataTransfer.files[0]);
      }}
    >
      <input
        ref={input}
        type="file"
        accept=".pdf,.docx,.txt"
        className="hidden"
        disabled={disabled}
        onChange={(e) => {
          take(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      <p className="text-base font-medium">Drop your resume here</p>
      <p className="mt-2 text-sm text-white/45">PDF, DOCX, or TXT · up to 8 MB</p>
      <span className="mt-5 inline-block rounded-full border border-white/15 px-4 py-1.5 text-sm text-white/80">
        Choose file
      </span>
    </label>
  );
}
