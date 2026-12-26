import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CutPilot — AI clip generator",
  description:
    "Find highlights in a YouTube interview and turn them into vertical video clips.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
