import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Hunt",
  description: "Your AI career research agent",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="mesh min-h-screen antialiased">{children}</body>
    </html>
  );
}
