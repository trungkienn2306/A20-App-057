"use client";

import { useState } from "react";
import { usePathname } from "next/navigation";
import { ChatWindow } from "./ChatWindow";
import { useChatStore } from "./chatStore";
import { cn } from "@/lib/cn";

/**
 * Floating chat launcher — bottom-right FAB that toggles the ChatWindow.
 * Admin and staff routes render the admin/staff chat widget instead.
 */
export function ChatButton() {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const locale = useChatStore((s) => s.locale);
  const ariaOpen = locale === "en" ? "Close assistant" : "Đóng trợ lý";
  const ariaClosed = locale === "en" ? "Open assistant" : "Mở trợ lý";

  if (
    pathname === "/login" ||
    pathname?.startsWith("/admin") ||
    pathname?.startsWith("/staff") ||
    pathname?.startsWith("/student")
  ) {
    return null;
  }

  return (
    <>
      <ChatWindow open={open} onClose={() => setOpen(false)} />
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={open ? ariaOpen : ariaClosed}
        className={cn(
          "fixed bottom-6 right-6 z-50 flex h-14 w-14 items-center justify-center",
          "rounded-full bg-primary text-on-primary shadow-lg",
          "hover:scale-105 transition-transform focus:outline-none focus:ring-2 focus:ring-primary",
        )}
      >
        <span className="material-symbols-outlined text-2xl">
          {open ? "close" : "chat"}
        </span>
      </button>
    </>
  );
}
