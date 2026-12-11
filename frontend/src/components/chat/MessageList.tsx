import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import "highlight.js/styles/github-dark.css";
import {
  AlertTriangle,
  ArrowDown,
  Check,
  Copy,
  KeyRound,
  RefreshCw,
} from "lucide-react";
import { AivaanLogo } from "../ui/AivaanLogo";
import type { Message } from "../../types";

interface MessageListProps {
  messages: Message[];
  isGenerating: boolean;
  onRetry: (messageId: string, options?: { allowFallback?: boolean; fallbackModel?: string }) => void;
  onRegenerate: (messageId: string) => void;
  onOpenApiSettings: () => void;
}

function CodeBlock({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const match = /language-(\w+)/.exec(className || "");
  const language = match?.[1] || "code";

  const extractText = (node: React.ReactNode): string => {
    if (typeof node === "string") return node;
    if (Array.isArray(node)) return node.map(extractText).join("");
    if (node && typeof node === "object" && "props" in node) {
      return extractText((node as { props?: { children?: React.ReactNode } }).props?.children);
    }
    return "";
  };

  const handleCopy = async () => {
    const text = extractText(children).replace(/\n$/, "");
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-[#3F3F46] bg-[#18181B]">
      <div className="flex items-center justify-between border-b border-[#3F3F46] bg-[#27272A] px-3.5 py-1.5 text-xs text-[#A1A1AA]">
        <span className="font-mono lowercase">{language}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] text-[#E4E4E7] transition hover:bg-[#3F3F46]"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-[#16A34A]" />
              <span>Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" />
              <span>Copy code</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto">
        <code className={className}>{children}</code>
      </pre>
    </div>
  );
}

function AssistantErrorCard({
  message,
  onRetry,
  onRetryWithFallback,
  onOpenApiSettings,
}: {
  message: Message;
  onRetry: () => void;
  onRetryWithFallback?: (fallbackModel: string) => void;
  onOpenApiSettings: () => void;
}) {
  const meta = message.errorMeta;
  const isQuota =
    meta?.code === "QUOTA_EXCEEDED" ||
    message.content.toLowerCase().includes("usage limit") ||
    message.content.toLowerCase().includes("quota has been exceeded");
  const isRateLimited = meta?.code === "RATE_LIMITED";
  const isHighDemand = meta?.code === "GEMINI_UNAVAILABLE";
  const isTimeout = meta?.code === "GEMINI_TIMEOUT";
  const isMissingKey = meta?.code === "MISSING_API_KEY";
  const isInvalidKey =
    meta?.code === "INVALID_API_KEY" ||
    meta?.code === "PERMISSION_DENIED" ||
    meta?.code === "BILLING_REQUIRED";
  const isModelError =
    meta?.code === "UNSUPPORTED_MODEL" || meta?.action === "change_model";
  const fallbackModel = meta?.fallback_model;

  return (
    <div className="rounded-2xl border border-[#DC2626]/30 bg-[#DC2626]/5 p-4 dark:border-[#DC2626]/40 dark:bg-[#DC2626]/10">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[#DC2626]" />
        <div className="min-w-0 flex-1">
          <h4 className="text-sm font-semibold text-[#18181B] dark:text-[#FAFAFA]">
            {isQuota
              ? "API quota exceeded"
              : isRateLimited
              ? "Rate limit reached"
              : isHighDemand
              ? "Gemini is experiencing high demand"
              : isTimeout
              ? "Request timed out"
              : isMissingKey
              ? "Gemini API key required"
              : isModelError
              ? "Selected model unavailable"
              : isInvalidKey
              ? "Invalid Gemini API key"
              : "Unable to generate response"}
          </h4>
          <p className="mt-1 text-sm text-[#18181B]/85 dark:text-[#FAFAFA]/85">
            {isQuota
              ? "Your Gemini API quota has been exceeded. Please check your usage limits or try again later."
              : message.content}
          </p>

          {isQuota && (
            <div className="mt-2 space-y-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
              <p className="font-mono text-[#DC2626]">
                Error code: 429 — Resource exhausted
              </p>
              <p>
                Note: API quotas may be shared across keys belonging to the same Google Cloud project.
              </p>
            </div>
          )}

          <div className="mt-3.5 flex flex-wrap items-center gap-2">
            {!isMissingKey && !isModelError && (
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E4E4E7] bg-white px-3 py-1.5 text-xs font-medium text-[#18181B] transition hover:bg-[#F8F9FA] dark:border-[#3F3F46] dark:bg-[#27272A] dark:text-[#FAFAFA] dark:hover:bg-[#3F3F46]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Retry</span>
              </button>
            )}
            {fallbackModel && onRetryWithFallback && (
              <button
                type="button"
                onClick={() => onRetryWithFallback(fallbackModel)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#6366F1]/40 bg-[#6366F1]/10 px-3 py-1.5 text-xs font-medium text-[#6366F1] transition hover:bg-[#6366F1]/20 dark:text-[#818CF8]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Try with {fallbackModel}</span>
              </button>
            )}
            {(isQuota ||
              isMissingKey ||
              isInvalidKey ||
              isModelError ||
              meta?.action === "update_api_key" ||
              meta?.action === "configure_api_key" ||
              meta?.action === "change_model") && (
              <button
                type="button"
                onClick={onOpenApiSettings}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#6366F1] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#4F46E5]"
              >
                <KeyRound className="h-3.5 w-3.5" />
                <span>
                  {isMissingKey
                    ? "Configure API Key"
                    : isModelError
                    ? "Change model"
                    : "Update API key"}
                </span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function MessageList({
  messages,
  isGenerating,
  onRetry,
  onRegenerate,
  onOpenApiSettings,
}: MessageListProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const scrollToBottom = (behavior: ScrollBehavior = "smooth") => {
    bottomRef.current?.scrollIntoView({ behavior });
  };

  useEffect(() => {
    scrollToBottom("smooth");
  }, [messages.length, isGenerating]);

  const handleScroll = () => {
    const el = containerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    setShowScrollBottom(distanceFromBottom > 140);
  };

  const handleCopyResponse = async (id: string, content: string) => {
    await navigator.clipboard.writeText(content);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <div className="relative flex-1 overflow-hidden">
      <div
        ref={containerRef}
        onScroll={handleScroll}
        className="h-full overflow-y-auto px-4 py-6"
      >
        <div className="mx-auto max-w-3xl space-y-6">
          {messages.map((msg) => {
            if (msg.role === "user") {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[82%] whitespace-pre-wrap rounded-2xl bg-[#F4F4F5] px-4 py-2.5 text-sm leading-relaxed text-[#18181B] dark:bg-[#27272A] dark:text-[#FAFAFA]">
                    {msg.content}
                  </div>
                </div>
              );
            }

            return (
              <div key={msg.id} className="flex items-start gap-3.5">
                <div className="mt-0.5 shrink-0">
                  <AivaanLogo size="sm" />
                </div>
                <div className="min-w-0 flex-1">
                  {msg.status === "error" ? (
                    <AssistantErrorCard
                      message={msg}
                      onRetry={() => onRetry(msg.id)}
                      onRetryWithFallback={(fbModel) =>
                        onRetry(msg.id, { allowFallback: true, fallbackModel: fbModel })
                      }
                      onOpenApiSettings={onOpenApiSettings}
                    />
                  ) : (
                    <>
                      <div className="aivaan-markdown prose prose-sm max-w-none text-[#18181B] dark:prose-invert dark:text-[#FAFAFA]">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          rehypePlugins={[rehypeHighlight]}
                          components={{
                            code({ className, children, ...props }) {
                              const isInline = !className && !String(children).includes("\n");
                              if (isInline) {
                                return (
                                  <code className={className} {...props}>
                                    {children}
                                  </code>
                                );
                              }
                              return <CodeBlock className={className}>{children}</CodeBlock>;
                            },
                          }}
                        >
                          {msg.content}
                        </ReactMarkdown>
                      </div>

                      <div className="mt-2 flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleCopyResponse(msg.id, msg.content)}
                          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-[#71717A] transition hover:bg-[#F4F4F5] hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:bg-[#27272A] dark:hover:text-[#FAFAFA]"
                        >
                          {copiedId === msg.id ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-[#16A34A]" />
                              <span>Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" />
                              <span>Copy</span>
                            </>
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => onRegenerate(msg.id)}
                          disabled={isGenerating}
                          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-[#71717A] transition hover:bg-[#F4F4F5] hover:text-[#18181B] disabled:opacity-40 dark:text-[#A1A1AA] dark:hover:bg-[#27272A] dark:hover:text-[#FAFAFA]"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          <span>Regenerate</span>
                        </button>
                      </div>
                    </>
                  )}
                </div>
              </div>
            );
          })}

          {isGenerating && (
            <div className="flex items-start gap-3.5">
              <div className="mt-0.5 shrink-0">
                <AivaanLogo size="sm" />
              </div>
              <div className="flex items-center gap-1.5 py-2">
                <span className="h-2 w-2 animate-bounce rounded-full bg-[#6366F1] [animation-delay:-0.3s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-[#6366F1] [animation-delay:-0.15s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-[#6366F1]" />
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      {showScrollBottom && (
        <button
          type="button"
          onClick={() => scrollToBottom("smooth")}
          aria-label="Scroll to bottom"
          className="absolute bottom-4 right-6 flex h-9 w-9 items-center justify-center rounded-full border border-[#E4E4E7] bg-white text-[#18181B] shadow-md transition hover:bg-[#F8F9FA] dark:border-[#3F3F46] dark:bg-[#27272A] dark:text-[#FAFAFA]"
        >
          <ArrowDown className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}
