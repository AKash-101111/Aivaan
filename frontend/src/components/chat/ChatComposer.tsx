import { useEffect, useRef, type KeyboardEvent } from "react";
import { ArrowUp, Loader2 } from "lucide-react";

interface ChatComposerProps {
  value: string;
  onChange: (val: string) => void;
  onSend: () => void;
  disabled?: boolean;
  loading?: boolean;
}

export function ChatComposer({
  value,
  onChange,
  onSend,
  disabled = false,
  loading = false,
}: ChatComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [value]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (value.trim() && !disabled && !loading) {
        onSend();
      }
    }
  };

  const canSend = Boolean(value.trim()) && !disabled && !loading;

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pb-4 pt-2">
      <div className="rounded-2xl border border-[#E4E4E7] bg-white p-3 shadow-2xs transition focus-within:border-[#6366F1]/60 dark:border-[#3F3F46] dark:bg-[#27272A]">
        <textarea
          ref={textareaRef}
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask Aivaan anything..."
          disabled={disabled}
          className="max-h-[180px] w-full resize-none bg-transparent px-1 py-1 text-sm text-[#18181B] placeholder-[#71717A] focus:outline-none dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
        />

        <div className="mt-2 flex items-center justify-between pt-1">
          <span className="px-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
            Gemini API
          </span>

          <button
            type="button"
            onClick={onSend}
            disabled={!canSend}
            aria-label="Send message"
            className="flex h-8 w-8 items-center justify-center rounded-full bg-[#6366F1] text-white transition hover:bg-[#4F46E5] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <ArrowUp className="h-4 w-4" />
            )}
          </button>
        </div>
      </div>

      <p className="mt-2 text-center text-[11px] text-[#71717A] dark:text-[#A1A1AA]">
        AI can make mistakes. Verify important information.
      </p>
    </div>
  );
}
