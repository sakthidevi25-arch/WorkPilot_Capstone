import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ChatAttachmentPanel from "./ChatAttachmentPanel";
import type { ChatAttachmentOptions } from "../types";

const OPTIONS: ChatAttachmentOptions = {
  project_id: "project-1",
  project_name: "WorkPilot Capstone",
  project_slug: "workpilot-capstone",
  github_connected: false,
  github_repo: null,
  github_branch: null,
  allowed_extensions: [".md", ".pdf"],
  max_upload_mb: 20,
  temporary_retention_hours: 24,
};

const file = new File(["# RFC001"], "RFC001.md", { type: "text/markdown" });

describe("ChatAttachmentPanel", () => {
  it("attaches temporarily without permanent confirmation", async () => {
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(
      <ChatAttachmentPanel
        file={file}
        options={OPTIONS}
        uploading={false}
        error={null}
        onConfirm={onConfirm}
        onCancel={vi.fn()}
      />,
    );

    expect(screen.getByText(/expire after 24 hours/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /attach to conversation/i }));

    expect(onConfirm).toHaveBeenCalledWith("temporary");
  });

  it("requires explicit confirmation for permanent storage", async () => {
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(
      <ChatAttachmentPanel
        file={file}
        options={OPTIONS}
        uploading={false}
        error={null}
        onConfirm={onConfirm}
        onCancel={vi.fn()}
      />,
    );

    await user.click(
      screen.getByRole("radio", { name: /^Add to Project Knowledge Base/ }),
    );
    const confirmButton = screen.getByRole("button", { name: /confirm permanent upload/i });
    expect(confirmButton).toBeDisabled();

    await user.click(screen.getByRole("checkbox"));
    expect(confirmButton).toBeEnabled();
    await user.click(confirmButton);

    expect(onConfirm).toHaveBeenCalledWith("project");
  });

  it("disables GitHub when the project is not configured", () => {
    render(
      <ChatAttachmentPanel
        file={file}
        options={OPTIONS}
        uploading={false}
        error={null}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    expect(
      screen.getByRole("radio", { name: /^Save to GitHub and Project Knowledge Base/ }),
    ).toBeDisabled();
    expect(screen.getByText(/github is not configured/i)).toBeInTheDocument();
  });
});
