import { AlertCircle, CheckCircle2, ChevronDown, Clock3, MinusCircle, Wrench } from "lucide-react";
import type { ToolExecution } from "../types";
import { TOOL_LABELS } from "../lib/constants";
import { cn } from "../lib/utils";

const statusStyles = {
  success: "border-teal-200 bg-teal-50 text-teal-700",
  error: "border-rose-200 bg-rose-50 text-rose-600",
  skipped: "border-amber-200 bg-amber-50 text-amber-700",
};

function StatusIcon({ status }: { status: ToolExecution["status"] }) {
  if (status === "success") return <CheckCircle2 className="h-3.5 w-3.5" />;
  if (status === "error") return <AlertCircle className="h-3.5 w-3.5" />;
  return <MinusCircle className="h-3.5 w-3.5" />;
}

function readableDetails(details: Record<string, unknown>): string {
  try {
    return JSON.stringify(details, null, 2);
  } catch {
    return String(details);
  }
}

export default function ToolRuns({ executions }: { executions: ToolExecution[] }) {
  if (!executions.length) return null;

  return (
    <section className="mt-4 space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#77738D]">
          <Wrench className="h-3 w-3" />
          Tools
        </span>
        {executions.map((execution, index) => (
          <details
            key={`${execution.tool}-${index}`}
            className={cn(
              "group rounded-full border text-[11px]",
              statusStyles[execution.status] ?? statusStyles.skipped,
            )}
          >
            <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-full px-2.5 py-1 font-medium">
              <StatusIcon status={execution.status} />
              {TOOL_LABELS[execution.tool] ?? execution.tool}
              {execution.duration_ms > 0 && (
                <span className="flex items-center gap-0.5 opacity-60">
                  <Clock3 className="h-2.5 w-2.5" />
                  {execution.duration_ms}ms
                </span>
              )}
              <ChevronDown className="h-3 w-3 opacity-50 transition group-open:rotate-180" />
            </summary>
            <div className="mx-2 mb-2 mt-1 max-w-lg rounded-lg border border-[#E5E0F5] bg-[#FBF9FF] p-3 text-xs font-normal text-[#4b4763] shadow-lg shadow-[#28243D]/5">
              <p className="font-medium text-[#28243D]">{execution.summary || "Tool run"}</p>
              {execution.error && <p className="mt-1 text-rose-600">{execution.error}</p>}
              {execution.details && Object.keys(execution.details).length > 0 && (
                <pre className="mt-2 max-h-48 overflow-auto rounded-md border border-[#E5E0F5] bg-[#F8F7FF] p-2 text-[10px] leading-4 text-[#4b4763]">
                  {readableDetails(execution.details)}
                </pre>
              )}
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}
