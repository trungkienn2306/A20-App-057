"use client";

// ─── DEV1-MERGE ──────────────────────────────────────────────────────────────
// Developer 1: student-specific layouts (mobile-first, PWA shell) can be added
// as a separate StudentAppShell or by extending this with role-based variants.
// AppShell is intentionally role-agnostic so both Dev1 and Dev2 screens share
// the same nav chrome. Role-gated nav links live inside TopNavBar.tsx.
// ─────────────────────────────────────────────────────────────────────────────

import { TopNavBar } from "./TopNavBar";

interface AppShellProps {
  children: React.ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  return (
    <>
      <TopNavBar />
      <main
        className="min-h-screen"
        style={{ background: "var(--surface)" }}
      >
        {children}
      </main>
    </>
  );
}
