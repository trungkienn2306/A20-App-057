"use client";

/**
 * ConfirmationDialog — Radix Dialog shown when the chatbot returns
 * `requires_confirmation: true` for a destructive admin write operation.
 */

import * as Dialog from "@radix-ui/react-dialog";

interface ConfirmationDialogProps {
  payload: Record<string, unknown>;
  onConfirm: () => void;
  onCancel: () => void;
}

function renderPayloadRow(key: string, value: unknown): string {
  if (typeof value === "object" && value !== null) {
    return JSON.stringify(value);
  }
  return String(value);
}

export function ConfirmationDialog({
  payload,
  onConfirm,
  onCancel,
}: ConfirmationDialogProps) {
  const entries = Object.entries(payload);

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onCancel()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[60] bg-black/40 backdrop-blur-sm" />
        <Dialog.Content
          role="alertdialog"
          aria-label="Xác nhận thao tác"
          className="fixed left-1/2 top-1/2 z-[61] w-[22rem] max-w-[90vw] -translate-x-1/2 -translate-y-1/2 rounded-2xl bg-surface p-6 shadow-2xl"
        >
          <Dialog.Title className="mb-1 text-base font-semibold text-on-surface">
            Xác nhận thao tác
          </Dialog.Title>
          <Dialog.Description className="mb-4 text-sm text-on-surface-variant">
            Bạn có chắc muốn thực hiện thao tác này?
          </Dialog.Description>

          {entries.length > 0 && (
            <dl className="mb-5 rounded-lg bg-surface-container px-4 py-3 text-sm">
              {entries.map(([key, value]) => (
                <div key={key} className="flex gap-2 py-0.5">
                  <dt className="min-w-[6rem] font-medium text-on-surface-variant">
                    {key}:
                  </dt>
                  <dd className="break-all text-on-surface">
                    {renderPayloadRow(key, value)}
                  </dd>
                </div>
              ))}
            </dl>
          )}

          <div className="flex justify-end gap-3">
            <button
              type="button"
              onClick={onCancel}
              className="rounded-full border border-outline px-4 py-2 text-sm text-on-surface hover:bg-on-surface/8 focus:outline-none focus:ring-2 focus:ring-primary"
            >
              Hủy
            </button>
            <button
              type="button"
              onClick={onConfirm}
              className="rounded-full bg-error px-4 py-2 text-sm font-medium text-on-error hover:bg-error/90 focus:outline-none focus:ring-2 focus:ring-error"
            >
              Xác nhận
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
