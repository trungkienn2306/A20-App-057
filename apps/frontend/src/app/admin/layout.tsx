"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { TopNavBar } from "@/components/layout/TopNavBar";
import { AdminChatWidget } from "@/components/admin-chat";
import { getUserContext } from "@/lib/auth";
import type { UserContext } from "@/types";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<UserContext | null>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const ctx = getUserContext();
    setUser(ctx);
    setMounted(true);

    if (ctx?.role !== "ADMIN") {
      router.replace("/login");
    }
  }, [router]);

  if (!mounted || user?.role !== "ADMIN") return null;

  return (
    <div className="min-h-screen overflow-x-hidden bg-surface">
      <TopNavBar />
      <main className="max-w-screen-xl mx-auto px-4 sm:px-6 py-8">
        {children}
      </main>
      <AdminChatWidget />
    </div>
  );
}
