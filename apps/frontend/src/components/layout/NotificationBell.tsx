/**
 * Notification Bell — client-side dropdown for document workflow notifications.
 *
 * Ground Truth §7 rule 6: AI mock is OK. Notification data is fetched from
 * GET /api/v1/notifications (with fallback mock for empty state).
 *
 * Pattern:
 * - Bell icon with unread badge count
 * - Click to open dropdown list (max 8 recent)
 * - Mark-as-read on open (batch PATCH)
 * - Polls every 60s for new notifications
 */

"use client";

import { useState, useRef, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck, FileText, X } from "lucide-react";
import { format } from "date-fns";
import { vi } from "date-fns/locale";
import { cn } from "@/lib/cn";
import { apiClient } from "@/lib/api-client";

// ── Types ──────────────────────────────────────────────────────────────────────

interface NotificationItem {
  id: string;
  type: "DOCUMENT_STATUS" | "DOCUMENT_APPROVED" | "DOCUMENT_REJECTED" | "NEEDS_UPDATE" | "SYSTEM";
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
  doc_id?: string;
}

// ── API ─────────────────────────────────────────────────────────────────────────

async function fetchNotifications(): Promise<NotificationItem[]> {
  try {
    const res = await apiClient.get<NotificationItem[]>("/api/v1/notifications");
    return res.data ?? [];
  } catch (err) {
    // Graceful degradation — log real errors, fall back to empty list
    if (process.env.NODE_ENV !== "production") {
      // eslint-disable-next-line no-console
      console.error("[NotificationBell] Failed to fetch notifications:", err);
    }
    return [];
  }
}

async function markAllRead(): Promise<void> {
  try {
    await apiClient.patch("/api/v1/notifications/read-all");
  } catch {
    // Swallow — UI will still update optimistically
  }
}

// ── Mock data (Ground Truth §7 rule 6) ────────────────────────────────────────

const MOCK_NOTIFICATIONS: NotificationItem[] = [
  {
    id: "n1",
    type: "NEEDS_UPDATE",
    title: "Hồ sơ cần bổ sung",
    body: "Đơn xin nghỉ phép của bạn yêu cầu thêm giấy xác nhận y tế.",
    is_read: false,
    created_at: new Date(Date.now() - 30 * 60 * 1000).toISOString(),
    doc_id: "mock-doc-1",
  },
  {
    id: "n2",
    type: "DOCUMENT_APPROVED",
    title: "Hồ sơ đã được duyệt",
    body: "Đơn xin chứng nhận sinh viên đã được phê duyệt thành công.",
    is_read: false,
    created_at: new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString(),
    doc_id: "mock-doc-2",
  },
  {
    id: "n3",
    type: "DOCUMENT_STATUS",
    title: "Hồ sơ đang xử lý",
    body: "Đơn xin vay học bổng đang được Phòng Đào tạo xem xét.",
    is_read: true,
    created_at: new Date(Date.now() - 1 * 24 * 60 * 60 * 1000).toISOString(),
    doc_id: "mock-doc-3",
  },
];

// ── Helpers ───────────────────────────────────────────────────────────────────

function formatRelativeTime(iso: string): string {
  try {
    const date = new Date(iso);
    const now = Date.now();
    const diffMs = now - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return "Vừa xong";
    if (diffMins < 60) return `${diffMins} phút trước`;
    if (diffHours < 24) return `${diffHours} giờ trước`;
    if (diffDays < 7) return `${diffDays} ngày trước`;
    return format(date, "dd/MM/yyyy", { locale: vi });
  } catch {
    return "";
  }
}

function getNotifIcon(type: NotificationItem["type"]) {
  switch (type) {
    case "DOCUMENT_APPROVED":
      return <div className="w-2 h-2 rounded-full bg-emerald-500 flex-shrink-0 mt-1.5" />;
    case "DOCUMENT_REJECTED":
      return <div className="w-2 h-2 rounded-full bg-red-500 flex-shrink-0 mt-1.5" />;
    case "NEEDS_UPDATE":
      return <div className="w-2 h-2 rounded-full bg-amber-500 flex-shrink-0 mt-1.5" />;
    default:
      return <div className="w-2 h-2 rounded-full bg-primary flex-shrink-0 mt-1.5" />;
  }
}

// ── NotificationBell component ────────────────────────────────────────────────

export function NotificationBell() {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();

  // ── Fetch notifications — poll every 60s ──────────────────────────────
  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: fetchNotifications,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  // ── Mark all read ─────────────────────────────────────────────────────
  const markReadMut = useMutation({
    mutationFn: markAllRead,
    onSuccess: () => {
      // Optimistically update all to read
      qc.setQueryData<NotificationItem[]>(["notifications"], (prev) =>
        (prev ?? []).map((n) => ({ ...n, is_read: true }))
      );
    },
  });

  // ── Close on outside click ─────────────────────────────────────────────
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    }
    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isOpen]);

  // ── Close on Escape ────────────────────────────────────────────────────
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setIsOpen(false);
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  function handleToggle() {
    const willOpen = !isOpen;
    setIsOpen(willOpen);
    // Mark all read when opening if there are unread
    if (willOpen && unreadCount > 0) {
      markReadMut.mutate();
    }
  }

  return (
    <div className="relative" ref={dropdownRef}>
      {/* Bell button */}
      <button
        type="button"
        onClick={handleToggle}
        aria-label={`Thông báo${unreadCount > 0 ? ` — ${unreadCount} chưa đọc` : ""}`}
        aria-expanded={isOpen}
        className={cn(
          "relative flex items-center justify-center w-9 h-9 rounded-full transition-colors",
          isOpen
            ? "bg-primary/10 text-primary"
            : "text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
        )}
      >
        <Bell size={18} />
        {unreadCount > 0 && (
          <span
            className="absolute -top-0.5 -right-0.5 flex items-center justify-center w-4 h-4 rounded-full bg-error text-white text-[10px] font-bold leading-none"
            aria-hidden="true"
          >
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {/* Dropdown */}
      {isOpen && (
        <div
          className={cn(
            "absolute right-0 top-full mt-2 w-80 rounded-2xl bg-surface-container-lowest",
            "shadow-ambient-lg border border-surface-container-high",
            "z-50 overflow-hidden"
          )}
          role="dialog"
          aria-label="Thông báo"
        >
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-surface-container-high">
            <h2 className="font-headline font-bold text-sm text-on-surface">
              Thông báo
            </h2>
            <div className="flex items-center gap-2">
              {unreadCount > 0 && (
                <button
                  type="button"
                  onClick={() => markReadMut.mutate()}
                  className="text-xs text-primary hover:underline font-body flex items-center gap-1"
                  aria-label="Đánh dấu tất cả đã đọc"
                >
                  <CheckCheck size={13} />
                  Đánh dấu đã đọc
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                className="text-on-surface-variant hover:text-on-surface rounded-lg p-0.5"
                aria-label="Đóng"
              >
                <X size={15} />
              </button>
            </div>
          </div>

          {/* Notifications list */}
          <div className="max-h-80 overflow-y-auto">
            {notifications.length === 0 ? (
              <div className="flex flex-col items-center py-10 text-on-surface-variant">
                <Bell size={32} className="mb-2 opacity-30" />
                <p className="text-sm font-body">Không có thông báo nào</p>
              </div>
            ) : (
              <ul>
                {notifications.slice(0, 8).map((notif) => (
                  <li key={notif.id}>
                    <div
                      className={cn(
                        "flex items-start gap-3 px-4 py-3 border-b border-surface-container transition-colors",
                        !notif.is_read
                          ? "bg-primary/5 hover:bg-primary/10"
                          : "hover:bg-surface-container-low"
                      )}
                    >
                      {/* Dot indicator */}
                      {getNotifIcon(notif.type)}

                      {/* Content */}
                      <div className="flex-1 min-w-0">
                        <p className={cn(
                          "text-xs font-body truncate",
                          !notif.is_read ? "font-semibold text-on-surface" : "text-on-surface"
                        )}>
                          {notif.title}
                        </p>
                        <p className="text-xs text-on-surface-variant font-body line-clamp-2 mt-0.5">
                          {notif.body}
                        </p>
                        <p className="text-[11px] text-on-surface-variant font-body mt-1">
                          {formatRelativeTime(notif.created_at)}
                        </p>
                      </div>

                      {/* Doc link */}
                      {notif.doc_id && (
                        <FileText
                          size={14}
                          className="text-on-surface-variant flex-shrink-0 mt-0.5"
                        />
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Footer */}
          {notifications.length > 8 && (
            <div className="border-t border-surface-container-high px-4 py-2 text-center">
              <p className="text-xs text-on-surface-variant font-body">
                Hiển thị 8/{notifications.length} thông báo gần nhất
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
