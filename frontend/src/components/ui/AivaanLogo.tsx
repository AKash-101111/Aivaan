import { Brain } from "lucide-react";

interface AivaanLogoProps {
  size?: "sm" | "md" | "lg";
  variant?: "square" | "inline";
}

export function AivaanLogo({ size = "md", variant = "square" }: AivaanLogoProps) {
  if (variant === "inline") {
    return (
      <div className="flex items-center gap-2.5 select-none">
        <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#6366F1] text-white shadow-sm">
          <Brain className="h-4 w-4" />
        </div>
        <span className="text-[15px] font-semibold tracking-tight text-[#18181B] dark:text-[#FAFAFA]">
          Aivaan
        </span>
      </div>
    );
  }

  const dims =
    size === "lg"
      ? "h-12 w-12 rounded-2xl"
      : size === "sm"
      ? "h-8 w-8 rounded-lg"
      : "h-11 w-11 rounded-xl";
  const iconDims = size === "lg" ? "h-6 w-6" : size === "sm" ? "h-4 w-4" : "h-5 w-5";

  return (
    <div
      className={`inline-flex items-center justify-center bg-[#6366F1] text-white shadow-sm ${dims}`}
    >
      <Brain className={iconDims} />
    </div>
  );
}
