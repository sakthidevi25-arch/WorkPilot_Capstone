import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type DragEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  File as FileIcon,
  FileSpreadsheet,
  FileText,
  Loader2,
  Presentation,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import type { ConversionFormat, ConversionFormatInfo, ConvertResponse } from "../types";
import { api, getErrorMessage } from "../lib/api";
import { FALLBACK_CONVERTER_CAPABILITIES } from "../lib/constants";
import { cn, downloadBlob } from "../lib/utils";
import type { ToastKind } from "./Toast";

interface FileConverterScreenProps {
  onNotify: (kind: ToastKind, message: string) => void;
  onBackToChat?: () => void;
}

const FORMAT_ICONS = {
  docx: FileText,
  xlsx: FileSpreadsheet,
  pptx: Presentation,
  pdf: FileIcon,
} as const;

const FORMAT_ACCENTS: Record<ConversionFormat, string> = {
  docx: "bg-sky-100 text-sky-600",
  xlsx: "bg-teal-100 text-teal-600",
  pptx: "bg-amber-100 text-amber-600",
  pdf: "bg-rose-100 text-rose-600",
};

const OPTION_DEFINITIONS = [
  {
    key: "include_charts",
    label: "Include charts",
    hint: "Render workbook charts as native slides when possible.",
    applies: (source: ConversionFormat, target: ConversionFormat) =>
      source === "xlsx" && target === "pptx",
  },
  {
    key: "include_text",
    label: "Include text content",
    hint: "Keep headings and paragraph text alongside tables.",
    applies: (source: ConversionFormat, target: ConversionFormat) =>
      target === "pptx" || (source === "docx" && target === "xlsx"),
  },
  {
    key: "include_notes",
    label: "Include speaker notes",
    hint: "Append slide notes as italic paragraphs in the document.",
    applies: (source: ConversionFormat, target: ConversionFormat) =>
      source === "pptx" && target === "docx",
  },
  {
    key: "detect_tables",
    label: "Detect tables",
    hint: "Group aligned PDF text into worksheet rows.",
    applies: (source: ConversionFormat, target: ConversionFormat) =>
      source === "pdf" && target === "xlsx",
  },
  {
    key: "page_numbers",
    label: "Add page numbers",
    hint: "Print page numbers in the PDF footer.",
    applies: (_source: ConversionFormat, target: ConversionFormat) => target === "pdf",
  },
] as const;

type OptionKey = (typeof OPTION_DEFINITIONS)[number]["key"];

const DEFAULT_OPTIONS: Record<OptionKey, boolean> = {
  include_charts: true,
  include_text: true,
  include_notes: true,
  detect_tables: true,
  page_numbers: true,
};

function detectFormat(file: File): ConversionFormat | null {
  const match = /\.(docx|xlsx|pptx|pdf)$/i.exec(file.name);
  return match ? (match[1].toLowerCase() as ConversionFormat) : null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function detailLabel(key: string): string {
  return key
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .replace(/^\w/, (character) => character.toUpperCase());
}

function formatLabel(format: ConversionFormat): string {
  return (
    FALLBACK_CONVERTER_CAPABILITIES.formats.find((item) => item.id === format)?.label ?? format
  );
}

export default function FileConverterScreen({ onNotify, onBackToChat }: FileConverterScreenProps) {
  const [capabilities, setCapabilities] = useState(FALLBACK_CONVERTER_CAPABILITIES);
  const [capabilitiesLoading, setCapabilitiesLoading] = useState(true);
  const [capabilitiesWarning, setCapabilitiesWarning] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [sourceFormat, setSourceFormat] = useState<ConversionFormat | null>(null);
  const [targetFormat, setTargetFormat] = useState<ConversionFormat | "">("");
  const [options, setOptions] = useState<Record<OptionKey, boolean>>(DEFAULT_OPTIONS);
  const [instructions, setInstructions] = useState("");
  const [dragging, setDragging] = useState(false);
  const [converting, setConverting] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<ConvertResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    setCapabilitiesLoading(true);
    api
      .converterSupported()
      .then((response) => {
        if (cancelled) return;
        setCapabilities(response);
        setCapabilitiesWarning(null);
      })
      .catch((loadError) => {
        if (cancelled) return;
        setCapabilities(FALLBACK_CONVERTER_CAPABILITIES);
        setCapabilitiesWarning(
          `Using the built-in conversion matrix. ${getErrorMessage(loadError)}`,
        );
      })
      .finally(() => {
        if (!cancelled) setCapabilitiesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!converting) return;
    const timer = window.setInterval(() => {
      setProgress((current) => Math.min(90, current + Math.max(1, Math.round((90 - current) * 0.12))));
    }, 320);
    return () => window.clearInterval(timer);
  }, [converting]);

  const formatInfo = useMemo(
    () =>
      new Map<ConversionFormat, ConversionFormatInfo>(
        capabilities.formats.map((item) => [item.id, item]),
      ),
    [capabilities.formats],
  );

  const isSupported = useCallback(
    (source: ConversionFormat, target: ConversionFormat) =>
      capabilities.conversions.some(
        (conversion) => conversion.source === source && conversion.target === target,
      ),
    [capabilities.conversions],
  );

  const unavailableTargets = useMemo(() => {
    if (!sourceFormat) return [] as ConversionFormatInfo[];
    return capabilities.formats.filter(
      (item) => item.id !== sourceFormat && !isSupported(sourceFormat, item.id),
    );
  }, [capabilities.formats, isSupported, sourceFormat]);

  const activeOptions = useMemo(
    () =>
      sourceFormat && targetFormat
        ? OPTION_DEFINITIONS.filter((option) => option.applies(sourceFormat, targetFormat))
        : [],
    [sourceFormat, targetFormat],
  );

  const sourceLabel = sourceFormat ? formatInfo.get(sourceFormat)?.label ?? formatLabel(sourceFormat) : null;
  const targetLabel = targetFormat ? formatInfo.get(targetFormat)?.label ?? formatLabel(targetFormat) : null;
  const canConvert =
    Boolean(file) &&
    Boolean(sourceFormat) &&
    Boolean(targetFormat) &&
    Boolean(sourceFormat && targetFormat && isSupported(sourceFormat, targetFormat)) &&
    !converting;

  const resetFile = () => {
    setFile(null);
    setSourceFormat(null);
    setTargetFormat("");
    setResult(null);
    setError(null);
    setProgress(0);
    setInstructions("");
    setOptions(DEFAULT_OPTIONS);
    if (inputRef.current) inputRef.current.value = "";
  };

  const selectFile = (nextFile: File) => {
    const detected = detectFormat(nextFile);
    if (!detected) {
      setError("Only .docx, .xlsx, .pptx and .pdf files are supported.");
      return;
    }
    const limitMb = capabilities.max_upload_mb;
    if (nextFile.size > limitMb * 1024 * 1024) {
      setError(
        `This file is ${formatBytes(nextFile.size)}. The upload limit is ${limitMb} MB.`,
      );
      return;
    }
    setFile(nextFile);
    setSourceFormat(detected);
    const firstTarget =
      capabilities.conversions.find((conversion) => conversion.source === detected)?.target ?? "";
    setTargetFormat(firstTarget);
    setResult(null);
    setError(null);
    setProgress(0);
  };

  const handleFileInput = (event: ChangeEvent<HTMLInputElement>) => {
    const nextFile = event.target.files?.[0];
    if (nextFile) selectFile(nextFile);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    const nextFile = event.dataTransfer.files?.[0];
    if (nextFile) selectFile(nextFile);
  };

  const handleSourceChange = (value: string) => {
    const nextSource = value as ConversionFormat;
    setSourceFormat(nextSource);
    setTargetFormat((current) => {
      if (current && isSupported(nextSource, current)) return current;
      return capabilities.conversions.find((conversion) => conversion.source === nextSource)?.target ?? "";
    });
    setResult(null);
    setError(null);
  };

  const handleConvert = async () => {
    if (!file || !sourceFormat || !targetFormat) {
      setError("Choose a supported file and target format first.");
      return;
    }
    if (!isSupported(sourceFormat, targetFormat)) {
      setError(
        `${formatLabel(sourceFormat)} to ${formatLabel(targetFormat)} is not supported. Choose one of the available target formats.`,
      );
      return;
    }

    setConverting(true);
    setError(null);
    setResult(null);
    setProgress(6);

    const selectedOptions = Object.fromEntries(
      activeOptions.map((option) => [option.key, options[option.key]]),
    );

    try {
      const response = await api.convertFile({
        file,
        sourceFormat,
        targetFormat,
        options: selectedOptions,
        instructions,
      });
      setProgress(100);
      setResult(response);
      onNotify("success", `${response.output_filename} is ready to download.`);
    } catch (conversionError) {
      setError(getErrorMessage(conversionError));
      setProgress(0);
      onNotify("error", "The conversion could not be completed.");
    } finally {
      setConverting(false);
    }
  };

  const handleDownload = async () => {
    if (!result || downloading) return;
    setDownloading(true);
    try {
      const blob = await api.downloadConversion(result.file_id);
      downloadBlob(result.output_filename, blob);
      onNotify("success", "Download started.");
    } catch (downloadError) {
      onNotify("error", getErrorMessage(downloadError));
    } finally {
      setDownloading(false);
    }
  };

  const inputAccept = capabilities.formats.map((item) => item.extension).join(",");

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
      <header className="animate-fade-up flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-sky-500 text-white shadow-[0_16px_36px_-22px_rgba(115,87,232,0.9)]">
            <FileSpreadsheet className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#28243D] sm:text-2xl">
              File Converter
            </h1>
            <p className="mt-1 max-w-2xl text-sm leading-6 text-[#77738D]">
              Convert Word, Excel, PowerPoint and PDF files deterministically. Files are validated,
              stored under opaque IDs and removed automatically.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {onBackToChat && (
            <button
              type="button"
              onClick={onBackToChat}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-2 text-[11px] font-semibold text-[#4b4763] shadow-sm transition hover:border-brand-200 hover:bg-brand-50 hover:text-brand-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to chat
            </button>
          )}
          <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-1 text-[11px] font-medium text-[#77738D] shadow-sm">
            <ShieldCheck className="h-3.5 w-3.5 text-teal-500" />
            Local processing · no AI rewriting
          </span>
        </div>
      </header>

      {capabilitiesWarning && (
        <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
          <span className="min-w-0 flex-1">{capabilitiesWarning}</span>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="shrink-0 rounded-md border border-amber-300 px-2 py-0.5 font-medium hover:bg-amber-100"
          >
            Retry
          </button>
        </div>
      )}

      <div className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
        <div className="space-y-4">
          <section className="surface-card overflow-hidden">
            <div className="border-b border-[#E5E0F5] px-4 py-3">
              <h2 className="text-sm font-semibold text-[#28243D]">1. Choose a source file</h2>
              <p className="mt-0.5 text-[11px] text-[#77738D]">
                Supported inputs: {capabilities.formats.map((item) => item.extension).join(", ")} · up
                to {capabilities.max_upload_mb} MB
              </p>
            </div>
            <div className="p-4">
              <div
                onDragEnter={(event) => {
                  event.preventDefault();
                  setDragging(true);
                }}
                onDragOver={(event) => event.preventDefault()}
                onDragLeave={() => setDragging(false)}
                onDrop={handleDrop}
                className={cn(
                  "rounded-2xl border-2 border-dashed px-4 py-8 text-center transition",
                  dragging
                    ? "border-brand-400 bg-brand-50/70"
                    : "border-[#E5E0F5] bg-[#F8F7FF] hover:border-brand-200",
                )}
              >
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#FBF9FF] text-brand-500 shadow-sm">
                  <UploadCloud className="h-6 w-6" />
                </div>
                <p className="mt-3 text-sm font-medium text-[#28243D]">
                  {dragging ? "Drop the file to add it" : "Drag and drop a file here"}
                </p>
                <p className="mt-1 text-[11px] text-[#77738D]">
                  or choose a file from your computer
                </p>
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  className="primary-button mt-4 px-4 py-2 text-xs"
                >
                  <UploadCloud className="h-3.5 w-3.5" />
                  Browse files
                </button>
                <input
                  ref={inputRef}
                  type="file"
                  accept={inputAccept}
                  onChange={handleFileInput}
                  className="hidden"
                  aria-label="Choose a document to convert"
                />
              </div>

              {file && (
                <div className="mt-4 flex items-start gap-3 rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] p-3">
                  <div
                    className={cn(
                      "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl",
                      sourceFormat ? FORMAT_ACCENTS[sourceFormat] : "bg-[#F6F4FC] text-[#77738D]",
                    )}
                  >
                    {sourceFormat ? (
                      (() => {
                        const Icon = FORMAT_ICONS[sourceFormat];
                        return <Icon className="h-5 w-5" />;
                      })()
                    ) : (
                      <FileIcon className="h-5 w-5" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-medium text-[#28243D]" title={file.name}>
                      {file.name}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#77738D]">
                      {formatBytes(file.size)} · detected{" "}
                      {sourceFormat ? formatLabel(sourceFormat) : "unknown"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={resetFile}
                    className="icon-button shrink-0"
                    aria-label="Remove selected file"
                    title="Remove file"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] text-rose-700"
                >
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span className="min-w-0 flex-1">{error}</span>
                  <button
                    type="button"
                    onClick={() => setError(null)}
                    className="shrink-0 rounded p-0.5 hover:bg-rose-100"
                    aria-label="Dismiss error"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              )}
            </div>
          </section>

          <section className="surface-card">
            <div className="border-b border-[#E5E0F5] px-4 py-3">
              <h2 className="text-sm font-semibold text-[#28243D]">2. Configure the conversion</h2>
              <p className="mt-0.5 text-[11px] text-[#77738D]">
                Only the ten supported combinations are available.
              </p>
            </div>
            <div className="space-y-4 p-4">
              <div className="grid gap-3 sm:grid-cols-[1fr_auto_1fr] sm:items-end">
                <div>
                  <label
                    htmlFor="converter-source"
                    className="mb-1 block text-[11px] font-medium text-[#4b4763]"
                  >
                    Source format
                  </label>
                  <select
                    id="converter-source"
                    value={sourceFormat ?? ""}
                    onChange={(event) => handleSourceChange(event.target.value)}
                    disabled={!file}
                    className="w-full rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-2 text-xs text-[#28243D] outline-none transition focus:border-brand-400 focus:ring-2 focus:ring-brand-500/10 disabled:cursor-not-allowed disabled:bg-[#F8F7FF] disabled:text-[#9b97b5]"
                  >
                    <option value="">Select a file first</option>
                    {capabilities.formats.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label} ({item.extension})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="hidden pb-2 text-[#9b97b5] sm:block">
                  <ArrowRight className="h-4 w-4" />
                </div>
                <div>
                  <label
                    htmlFor="converter-target"
                    className="mb-1 block text-[11px] font-medium text-[#4b4763]"
                  >
                    Target format
                  </label>
                  <select
                    id="converter-target"
                    value={targetFormat}
                    onChange={(event) => {
                      setTargetFormat(event.target.value as ConversionFormat);
                      setResult(null);
                      setError(null);
                    }}
                    disabled={!sourceFormat}
                    className="w-full rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-2 text-xs text-[#28243D] outline-none transition focus:border-brand-400 focus:ring-2 focus:ring-brand-500/10 disabled:cursor-not-allowed disabled:bg-[#F8F7FF] disabled:text-[#9b97b5]"
                  >
                    <option value="">Select a target</option>
                    {capabilities.formats.map((item) => {
                      const supported = sourceFormat ? isSupported(sourceFormat, item.id) : false;
                      return (
                        <option key={item.id} value={item.id} disabled={!supported}>
                          {item.label} ({item.extension}){supported ? "" : " — not supported"}
                        </option>
                      );
                    })}
                  </select>
                </div>
              </div>

              {!sourceFormat && (
                <p className="rounded-lg bg-[#F8F7FF] px-3 py-2 text-[11px] text-[#77738D]">
                  Select a file to see which target formats are available.
                </p>
              )}

              {sourceFormat && unavailableTargets.length > 0 && (
                <p className="rounded-lg bg-[#F8F7FF] px-3 py-2 text-[11px] leading-5 text-[#77738D]">
                  Not available from {sourceLabel}:{" "}
                  {unavailableTargets.map((item) => item.label).join(", ")}. Only the combinations in
                  the supported conversions list are implemented.
                </p>
              )}

              {activeOptions.length > 0 && (
                <fieldset>
                  <legend className="mb-2 text-[11px] font-medium text-[#4b4763]">Options</legend>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {activeOptions.map((option) => (
                      <label
                        key={option.key}
                        className="flex cursor-pointer items-start gap-2 rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-2 transition hover:border-brand-200"
                      >
                        <input
                          type="checkbox"
                          checked={options[option.key]}
                          onChange={(event) =>
                            setOptions((current) => ({
                              ...current,
                              [option.key]: event.target.checked,
                            }))
                          }
                          className="mt-0.5 h-3.5 w-3.5 rounded border-[#D9D4EC] text-brand-500 focus:ring-brand-500/30"
                        />
                        <span className="min-w-0">
                          <span className="block text-[11px] font-medium text-[#28243D]">
                            {option.label}
                          </span>
                          <span className="mt-0.5 block text-[10.5px] leading-4 text-[#77738D]">
                            {option.hint}
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}

              <div>
                <div className="mb-1 flex items-center justify-between">
                  <label
                    htmlFor="converter-instructions"
                    className="text-[11px] font-medium text-[#4b4763]"
                  >
                    Instructions <span className="font-normal text-[#9b97b5]">(optional)</span>
                  </label>
                  <span className="text-[10px] text-[#9b97b5]">{instructions.length}/500</span>
                </div>
                <textarea
                  id="converter-instructions"
                  value={instructions}
                  onChange={(event) => setInstructions(event.target.value.slice(0, 500))}
                  rows={3}
                  placeholder="e.g. Quarterly revenue review — used as the title or subtitle in generated slides and documents."
                  className="w-full resize-none rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-2 text-xs leading-5 text-[#28243D] outline-none transition placeholder:text-[#9b97b5] focus:border-brand-400 focus:ring-2 focus:ring-brand-500/10"
                />
                <p className="mt-1 text-[10.5px] text-[#9b97b5]">
                  Instructions only set a title or subtitle. Conversion content is never rewritten by
                  an AI model.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2 border-t border-[#E5E0F5] pt-3">
                <button
                  type="button"
                  onClick={() => void handleConvert()}
                  disabled={!canConvert}
                  className="primary-button px-4 py-2 text-xs disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {converting ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                  {converting ? "Converting…" : "Convert file"}
                </button>
                {file && !converting && (
                  <button type="button" onClick={resetFile} className="ghost-button px-3 py-2 text-xs">
                    <RefreshCw className="h-3.5 w-3.5" />
                    Clear
                  </button>
                )}
                {sourceFormat && targetFormat && (
                  <span className="text-[11px] text-[#77738D]">
                    {sourceLabel} <ArrowRight className="inline h-3 w-3" /> {targetLabel}
                  </span>
                )}
              </div>

              {converting && (
                <div aria-live="polite">
                  <div className="mb-1 flex items-center justify-between text-[10.5px] text-[#77738D]">
                    <span>Validating and converting your file…</span>
                    <span>{progress}%</span>
                  </div>
                  <div
                    className="h-1.5 overflow-hidden rounded-full bg-[#F0EDFF]"
                    role="progressbar"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={progress}
                    aria-label="Conversion progress"
                  >
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-brand-500 to-sky-500 transition-[width] duration-300"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>

        <div className="space-y-4">
          {result ? (
            <section className="surface-card animate-fade-up overflow-hidden">
              <div className="border-b border-teal-100 bg-teal-50/70 px-4 py-3">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-teal-800">
                  <CheckCircle2 className="h-4 w-4 text-teal-600" />
                  Conversion complete
                </h2>
                <p className="mt-0.5 text-[11px] text-teal-700/80">
                  Ready to download. The file is available for {capabilities.retention_hours} hours.
                </p>
              </div>
              <div className="space-y-3 p-4">
                <div className="flex items-start gap-3 rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] p-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#FBF9FF] text-brand-500 shadow-sm">
                    {(() => {
                      const Icon = FORMAT_ICONS[result.target_format];
                      return <Icon className="h-5 w-5" />;
                    })()}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p
                      className="truncate text-xs font-medium text-[#28243D]"
                      title={result.output_filename}
                    >
                      {result.output_filename}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#77738D]">
                      {formatBytes(result.size_bytes)} · {formatLabel(result.target_format)}
                    </p>
                  </div>
                </div>

                <p className="text-[11px] leading-5 text-[#4b4763]">{result.summary}</p>

                {Object.entries(result.details ?? {}).filter(
                  ([, value]) => value !== null && typeof value !== "object",
                ).length > 0 && (
                  <dl className="grid grid-cols-2 gap-2 text-[10.5px]">
                    {Object.entries(result.details)
                      .filter(([, value]) => value !== null && typeof value !== "object")
                      .map(([key, value]) => (
                        <div key={key} className="rounded-lg bg-[#F8F7FF] px-2.5 py-1.5">
                          <dt className="text-[#9b97b5]">{detailLabel(key)}</dt>
                          <dd className="mt-0.5 truncate font-medium text-[#28243D]" title={String(value)}>
                            {String(value)}
                          </dd>
                        </div>
                      ))}
                  </dl>
                )}

                {result.warnings.length > 0 && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800">
                    <p className="flex items-center gap-1.5 font-medium">
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
                      Conversion notes
                    </p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-4">
                      {result.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => void handleDownload()}
                    disabled={downloading}
                    className="primary-button px-4 py-2 text-xs disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {downloading ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Download className="h-3.5 w-3.5" />
                    )}
                    {downloading ? "Preparing…" : "Download result"}
                  </button>
                  <button type="button" onClick={resetFile} className="ghost-button px-3 py-2 text-xs">
                    Convert another file
                  </button>
                </div>
              </div>
            </section>
          ) : (
            <section className="surface-card overflow-hidden">
              <div className="border-b border-[#E5E0F5] px-4 py-3">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-[#28243D]">
                  <FileIcon className="h-4 w-4 text-brand-500" />
                  Output
                </h2>
              </div>
              <div className="px-4 py-8 text-center">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F8F7FF] text-[#9b97b5]">
                  <Download className="h-5 w-5" />
                </div>
                <p className="mt-3 text-xs font-medium text-[#28243D]">No converted file yet</p>
                <p className="mx-auto mt-1 max-w-xs text-[11px] leading-5 text-[#77738D]">
                  Choose a source file, pick a supported target format and run the conversion. The
                  download will appear here.
                </p>
              </div>
            </section>
          )}

          <section className="surface-card overflow-hidden">
            <div className="border-b border-[#E5E0F5] px-4 py-3">
              <h2 className="text-sm font-semibold text-[#28243D]">Supported conversions</h2>
              <p className="mt-0.5 text-[11px] text-[#77738D]">
                {capabilitiesLoading ? "Loading…" : `${capabilities.conversions.length} combinations`}
              </p>
            </div>
            <ul className="divide-y divide-[#F0EDFF]">
              {capabilities.conversions.map((conversion) => {
                const selected =
                  conversion.source === sourceFormat && conversion.target === targetFormat;
                return (
                  <li
                    key={`${conversion.source}-${conversion.target}`}
                    className={cn(
                      "flex items-start gap-2 px-4 py-2.5 text-[11px]",
                      selected ? "bg-brand-50/60" : "bg-[#FBF9FF]",
                    )}
                  >
                    <ArrowRight
                      className={cn(
                        "mt-0.5 h-3 w-3 shrink-0",
                        selected ? "text-brand-500" : "text-[#C9C3DE]",
                      )}
                    />
                    <div className="min-w-0">
                      <p className={cn("font-medium", selected ? "text-brand-700" : "text-[#28243D]")}>
                        {conversion.label}
                      </p>
                      <p className="mt-0.5 leading-4 text-[#77738D]">{conversion.description}</p>
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>

          <section className="rounded-2xl border border-[#E5E0F5] bg-[#F8F7FF] p-4">
            <h2 className="flex items-center gap-1.5 text-xs font-semibold text-[#28243D]">
              <ShieldCheck className="h-4 w-4 text-teal-500" />
              Safety and limits
            </h2>
            <ul className="mt-2 space-y-1.5 text-[11px] leading-5 text-[#77738D]">
              <li>Uploads are limited to {capabilities.max_upload_mb} MB and outputs to {capabilities.max_output_mb} MB.</li>
              <li>Extensions, MIME types and internal file signatures are validated.</li>
              <li>Macros, embedded scripts, encrypted files and legacy .doc/.xls/.ppt are rejected.</li>
              <li>Converted files are deleted after {capabilities.retention_hours} hours.</li>
              <li>File contents are never sent to an AI model or written to logs.</li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
