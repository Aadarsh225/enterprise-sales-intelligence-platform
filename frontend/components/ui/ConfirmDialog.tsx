"use client";

import { AlertCircle, Loader2 } from "lucide-react";

import Modal from "./Modal";
import { Button } from "./form";

interface ConfirmDialogProps {
  title: string;
  message: string;
  confirmLabel: string;
  busy: boolean;
  error?: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmDialog({ title, message, confirmLabel, busy, error, onConfirm, onCancel }: ConfirmDialogProps) {
  return (
    <Modal
      title={title}
      onClose={onCancel}
      locked={busy}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={onConfirm} disabled={busy}>
            {busy && <Loader2 size={16} className="animate-spin" />}
            {busy ? "Working..." : confirmLabel}
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">{message}</p>
      {error && (
        <div className="mt-4 flex gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700" role="alert">
          <AlertCircle size={18} className="shrink-0" />
          {error}
        </div>
      )}
    </Modal>
  );
}
