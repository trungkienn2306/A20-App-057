"use client";

import { AlertTriangle } from "lucide-react";

interface ConfirmDialogProps {
  title: string;
  description: string;
  confirmLabel?: string;
  destructive?: boolean;
  isPending?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  title,
  description,
  confirmLabel = "Xác nhận",
  destructive = false,
  isPending = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: "rgba(23,28,33,0.32)" }}
      role="alertdialog"
      aria-modal="true"
    >
      <div
        className="w-full max-w-sm p-6"
        style={{
          background: "var(--surface-container-lowest)",
          borderRadius: "var(--radius-xl)",
          boxShadow: "var(--shadow-modal)",
        }}
      >
        <div className="flex items-start gap-4">
          {destructive && (
            <div
              className="flex-shrink-0 w-10 h-10 rounded-full flex items-center justify-center"
              style={{ background: "var(--tertiary-container)" }}
            >
              <AlertTriangle size={18} style={{ color: "var(--tertiary)" }} />
            </div>
          )}
          <div>
            <h3
              className="text-base font-semibold"
              style={{
                fontFamily: "var(--font-serif)",
                color: "var(--on-surface)",
              }}
            >
              {title}
            </h3>
            <p
              className="text-sm mt-1"
              style={{ color: "var(--on-surface-variant)" }}
            >
              {description}
            </p>
          </div>
        </div>

        <div className="flex gap-3 justify-end mt-6">
          <button className="btn-ghost" onClick={onCancel} disabled={isPending}>
            Hủy
          </button>
          <button
            className="btn-primary"
            onClick={onConfirm}
            disabled={isPending}
            style={
              destructive
                ? {
                    background: "linear-gradient(135deg, var(--tertiary), #a00010)",
                  }
                : undefined
            }
          >
            {isPending ? "Đang xử lý..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
