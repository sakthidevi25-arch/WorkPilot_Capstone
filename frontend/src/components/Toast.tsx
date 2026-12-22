import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "../lib/utils";

export type ToastKind = "success" | "error" | "info";

export interface ToastState {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastProps {
  toast: ToastState | null;
  onClose: () => void;
}

const styles: Record<ToastKind, string> = {
  success: "border-teal-200 bg-[#FBF9FF] text-[#28243D]",
  error: "border-rose-200 bg-[#FBF9FF] text-[#28243D]",
  info: "border-brand-200 bg-[#FBF9FF] text-[#28243D]",
};

const iconStyles: Record<ToastKind, string> = {
  success: "text-teal-600",
  error: "text-rose-600",
  info: "text-brand-600",
};

export default function Toast({ toast, onClose }: ToastProps) {
  if (!toast) return null;
  const Icon = toast.kind === "success" ? CheckCircle2 : toast.kind === "error" ? AlertCircle : Info;

  return (
    <div className="pointer-events-none fixed bottom-5 right-5 z-[60] flex max-w-sm">
      <div
        className={cn(
           "pointer-events-auto flex animate-slide-in items-start gap-3 rounded-[10px] border px-4 py-3 text-sm shadow-[0_18px_45px_rgba(16,24,40,0.12)] backdrop-blur-xl",
          styles[toast.kind],
        )}
        role="status"
      >
        <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", iconStyles[toast.kind])} />
        <p className="pr-2 leading-5">{toast.message}</p>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1 text-[#9b97b5] transition hover:bg-[#F6F4FC] hover:text-[#28243D]"
          aria-label="Dismiss notification"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
