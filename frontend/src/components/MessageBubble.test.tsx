import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ChatMessage, GitHubCodeProposal } from "../types";
import MessageBubble from "./MessageBubble";

const proposal = {
  id: "proposal-1",
  project_id: "project-1",
  repo_full_name: "acme/payroll-service",
  base_branch: "main",
  file_path: "src/EmployeeService.cs",
  language: "csharp",
  instruction: "Update the file.",
  original_content: "old",
  proposed_content: "new",
  diff: "-old\n+new",
  explanation: "Updated the employee calculation.",
  change_summary: ["Updated calculation"],
  validation_results: [],
  status: "proposed",
  encoding: "utf-8",
  newline: "LF",
  base_blob_sha: "a".repeat(40),
  base_commit_sha: "b".repeat(40),
  is_new_file: false,
  added_lines: 1,
  removed_lines: 1,
  changed_lines: 0,
  created_at: "2026-01-01T00:00:00Z",
} as GitHubCodeProposal;

function proposalMessage(): ChatMessage {
  return {
    id: "message-1",
    role: "assistant",
    content: "Proposal ready for review.",
    task_mode: "code_assistant",
    metadata: { github_proposal: proposal },
    created_at: "2026-01-01T00:00:00Z",
  };
}

describe("MessageBubble GitHub proposal", () => {
  it("shows the proposal and opens it for approval", async () => {
    const onOpenGitHubProposal = vi.fn();
    const user = userEvent.setup();
    render(
      <MessageBubble
        message={proposalMessage()}
        isLast={false}
        onFollowup={vi.fn()}
        onOpenGitHubProposal={onOpenGitHubProposal}
      />,
    );

    expect(screen.getByText("src/EmployeeService.cs")).toBeInTheDocument();
    expect(screen.getByText("Updated the employee calculation.")).toBeInTheDocument();
    expect(screen.getByText(/nothing is committed/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /review & approve/i }));
    expect(onOpenGitHubProposal).toHaveBeenCalledWith("proposal-1");
  });
});
