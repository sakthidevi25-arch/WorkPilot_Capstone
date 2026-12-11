export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function truncate(value: string, length = 120): string {
  if (value.length <= length) return value;
  return `${value.slice(0, length - 1).trimEnd()}…`;
}

export function downloadText(filename: string, content: string): void {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  downloadBlob(filename, blob);
}

export function downloadBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function docxFilename(filename: string): string {
  return `${filename.replace(/\.(md|markdown)$/i, "")}.docx`;
}

export function slugify(value: string): string {
  return (
    value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 60) || "workpilot-report"
  );
}

export function modeLabel(mode: string): string {
  const labels: Record<string, string> = {
    auto: "Auto Assist",
    project_docs: "Project Documentation",
    code_assistant: "Code Assistant",
    incident: "Incident Investigation",
    tests: "Test Generation",
    documentation: "Documentation Generator",
    reports: "Engineering Reports",
    converter: "File Converter",
  };
  return labels[mode] ?? mode;
}
