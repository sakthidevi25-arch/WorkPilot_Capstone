import { useEffect, useRef } from "react";
import { Bot, Loader2 } from "lucide-react";
import type { ChatMessage } from "../types";
import MessageBubble from "./MessageBubble";

interface MessageListProps {
  messages: ChatMessage[];
  sending: boolean;
  loadingLabel: string;
  onFollowup: (prompt: string) => void;
  onOpenGitHubProposal: (proposalId: string) => void;
}

export default function MessageList({
  messages,
  sending,
  loadingLabel,
  onFollowup,
  onOpenGitHubProposal,
}: MessageListProps) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  return (
    <div className="mx-auto w-full max-w-4xl px-4 py-6 sm:px-6 sm:py-8">
      <div className="space-y-7">
        {messages.map((message, index) => (
          <MessageBubble
            key={message.id}
            message={message}
            isLast={index === messages.length - 1}
            onFollowup={onFollowup}
            onOpenGitHubProposal={onOpenGitHubProposal}
          />
        ))}

        {sending && (
          <div className="flex animate-fade-up gap-3 sm:gap-4" data-testid="thinking-indicator">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-[10px] border border-slate-200 bg-blue-50">
              <Bot className="h-4 w-4 text-brand-600" />
            </div>
            <div className="flex items-center gap-3 rounded-[10px] border border-slate-200 bg-[#F3F0FF] px-4 py-3">
              <span className="flex items-center gap-1">
                <span className="thinking-dot" />
                <span className="thinking-dot" />
                <span className="thinking-dot" />
              </span>
              <span className="flex items-center gap-1.5 text-xs text-[#77738D]">
                <Loader2 className="h-3 w-3 animate-spin text-brand-500" />
                {loadingLabel}
              </span>
            </div>
          </div>
        )}
      </div>
      <div ref={endRef} className="h-1" />
    </div>
  );
}
