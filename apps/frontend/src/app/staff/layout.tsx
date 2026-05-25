"use client";

/**
 * Staff shell layout — wraps all /staff/* routes.
 *
 * Guard 1: role check — only STAFF and APPROVER may enter.
 * Guard 2: dept_id binding — staff without a dept assignment are blocked.
 *          Backend reads dept_id from JWT; an unbound account cannot query
 *          any department-scoped document queue.
 *
 * Ground Truth: docs/10-ai-agent-context/02-frontend-logic-context.md §3.1
 *
 * Hydration note: getUserContext() reads sessionStorage which is unavailable
 * during SSR. User state must be initialised inside useEffect to ensure the
 * server and client render identical HTML on first paint (both start as null).
 */

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { TopNavBar } from "@/components/layout/TopNavBar";
import { AdminChatWidget } from "@/components/admin-chat";
import { getUserContext } from "@/lib/auth";
import type { UserContext } from "@/types";
import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";

const ALLOWED_ROLES = ["STAFF", "APPROVER"] as const;
type AllowedRole = (typeof ALLOWED_ROLES)[number];

function isAllowedRole(role: string | undefined): role is AllowedRole {
  return ALLOWED_ROLES.includes(role as AllowedRole);
}

export default function StaffLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  // Start as null so SSR and first client paint are identical (no sessionStorage on server).
  const [user, setUser] = useState<UserContext | null>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const ctx = getUserContext();
    setUser(ctx);
    setMounted(true);

    // Guard 1: unauthenticated or wrong role → redirect to login
    if (!ctx || !isAllowedRole(ctx.role)) {
      router.replace("/login");
    }
  }, [router]);

  // Render nothing until client has hydrated — prevents SSR/client mismatch.
  if (!mounted) return null;

  if (!user || !isAllowedRole(user.role)) {
    // Prevent flash of protected content during redirect
    return null;
  }

  // Guard 2: dept_id must exist — staff without assignment cannot process docs
  if (!user.dept_id) {
    return (
      <div className="min-h-screen bg-surface">
        <TopNavBar />
        <div className="max-w-screen-xl mx-auto px-4 sm:px-6 py-24 flex flex-col items-center text-center">
          <div className="w-14 h-14 rounded-full bg-amber-100 flex items-center justify-center mb-4">
            <AlertTriangle size={24} className="text-amber-600" />
          </div>
          <h2 className="font-headline text-xl font-bold text-on-surface mb-2">
            Tài khoản chưa được gán phòng ban
          </h2>
          <p className="text-sm font-body text-on-surface-variant max-w-sm mb-6">
            Tài khoản của bạn chưa được liên kết với phòng ban nào. Vui lòng
            liên hệ Quản trị viên để được cấp quyền.
          </p>
          <Button variant="outline" onClick={() => router.replace("/login")}>
            Quay lại đăng nhập
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface">
      <TopNavBar />
      <main className="max-w-screen-xl mx-auto px-4 sm:px-6 py-8">
        {children}
      </main>
      <AdminChatWidget />
    </div>
  );
}
