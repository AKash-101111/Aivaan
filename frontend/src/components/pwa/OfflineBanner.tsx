import { WifiOff } from "lucide-react";
import { useOnlineStatus } from "../../hooks/usePWAInstall";

export function OfflineBanner() {
  const isOnline = useOnlineStatus();

  if (isOnline) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center justify-center gap-2 border-b border-[#D97706]/30 bg-[#D97706]/10 px-4 py-2 text-xs font-medium text-[#D97706]"
    >
      <WifiOff className="h-3.5 w-3.5 shrink-0" />
      <span>
        You&apos;re offline. Connect to the internet to send messages or sync your chats.
      </span>
    </div>
  );
}
