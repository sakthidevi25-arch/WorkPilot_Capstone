import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import FileConverterScreen from "./FileConverterScreen";
import { FALLBACK_CONVERTER_CAPABILITIES } from "../lib/constants";
import { api } from "../lib/api";
import { downloadBlob } from "../lib/utils";
import type { ConvertResponse } from "../types";

vi.mock("../lib/api", () => ({
  api: {
    converterSupported: vi.fn(),
    convertFile: vi.fn(),
    downloadConversion: vi.fn(),
  },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "Something went wrong.",
}));

vi.mock("../lib/utils", async () => {
  const actual = await vi.importActual<typeof import("../lib/utils")>("../lib/utils");
  return { ...actual, downloadBlob: vi.fn() };
});

const RESULT: ConvertResponse = {
  job_id: "a".repeat(32),
  file_id: "b".repeat(32),
  status: "completed",
  output_filename: "report_converted.xlsx",
  source_filename: "report.docx",
  source_format: "docx",
  target_format: "xlsx",
  size_bytes: 4096,
  summary: "Created 2 worksheet(s) from 1 table.",
  warnings: [],
  details: { worksheets: 2, tables: 1 },
  download_url: `/api/converter/download/${"b".repeat(32)}`,
  created_at: "2026-01-01T00:00:00+00:00",
};

function setup() {
  const onNotify = vi.fn();
  render(<FileConverterScreen onNotify={onNotify} />);
  return { onNotify };
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.converterSupported).mockResolvedValue(FALLBACK_CONVERTER_CAPABILITIES);
  vi.mocked(api.convertFile).mockResolvedValue(RESULT);
  vi.mocked(api.downloadConversion).mockResolvedValue(new Blob(["converted"]));
});

describe("FileConverterScreen", () => {
  it("lists only the supported conversions and exposes the dropzone", async () => {
    setup();

    expect(screen.getByRole("heading", { name: /file converter/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /browse files/i })).toBeInTheDocument();
    expect(await screen.findByText("Word → Excel")).toBeInTheDocument();
    expect(screen.getByText("PDF → Excel")).toBeInTheDocument();
    expect(screen.getAllByText(/not supported/i).length).toBeGreaterThan(0);
  });

  it("detects the source format and disables unsupported targets", async () => {
    const user = userEvent.setup();
    setup();
    await screen.findByText("Word → Excel");

    const input = screen.getByLabelText(/choose a document to convert/i);
    await user.upload(
      input,
      new File(["docx"], "report.docx", {
        type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      }),
    );

    expect(screen.getByText(/detected Word document/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/target format/i)).toHaveValue("xlsx");
    expect(screen.getByRole("option", { name: /Word document.*not supported/i })).toBeDisabled();
  });

  it("converts the selected file and downloads the result", async () => {
    const user = userEvent.setup();
    const { onNotify } = setup();
    await screen.findByText("Word → Excel");

    await user.upload(
      screen.getByLabelText(/choose a document to convert/i),
      new File(["docx"], "report.docx", {
        type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      }),
    );
    await user.click(screen.getByRole("button", { name: /^convert file$/i }));

    await screen.findByText("Conversion complete");
    expect(api.convertFile).toHaveBeenCalledWith(
      expect.objectContaining({
        sourceFormat: "docx",
        targetFormat: "xlsx",
        options: { include_text: true },
      }),
    );
    expect(onNotify).toHaveBeenCalledWith("success", expect.stringContaining("ready"));

    await user.click(screen.getByRole("button", { name: /download result/i }));
    await waitFor(() => expect(api.downloadConversion).toHaveBeenCalledWith(RESULT.file_id));
    expect(downloadBlob).toHaveBeenCalledWith(RESULT.output_filename, expect.any(Blob));
  });

  it("rejects unsupported file extensions before uploading", async () => {
    const user = userEvent.setup({ applyAccept: false });
    setup();
    await screen.findByText("Word → Excel");

    await user.upload(
      screen.getByLabelText(/choose a document to convert/i),
      new File(["text"], "notes.txt", { type: "text/plain" }),
    );

    expect(screen.getByRole("alert")).toHaveTextContent(/only \.docx, \.xlsx, \.pptx and \.pdf/i);
    expect(api.convertFile).not.toHaveBeenCalled();
  });
});
