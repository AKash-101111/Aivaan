import { Download, PlusSquare, Share, X } from "lucide-react";

interface InstallBannerProps {
  visible: boolean;
  onInstall: () => void;
  onDismiss: () => void;
}

export function InstallBanner({ visible, onInstall, onDismiss }: InstallBannerProps) {
  if (!visible) return null;

  return (
    <div className="mx-auto mb-2 flex w-full max-w-3xl items-center justify-between gap-3 px-4">
      <div className="flex w-full items-center justify-between gap-3 rounded-xl border border-[#E4E4E7] bg-[#F8F9FA] px-3.5 py-2.5 text-xs dark:border-[#3F3F46] dark:bg-[#27272A]">
        <div className="flex min-w-0 items-center gap-2.5">
          <img src="/pwa-64x64.png" alt="Aivaan" className="h-6 w-6 shrink-0 rounded-md" />
          <div className="min-w-0">
            <p className="truncate font-medium text-[#18181B] dark:text-[#FAFAFA]">
              Install Aivaan App
            </p>
            <p className="truncate text-[11px] text-[#71717A] dark:text-[#A1A1AA]">
              Quick access from your home screen
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            onClick={onInstall}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#6366F1] px-3 py-1.5 text-[11px] font-medium text-white transition hover:bg-[#4F46E5]"
          >
            <Download className="h-3 w-3" />
            <span>Install</span>
          </button>
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss install prompt"
            className="rounded-lg p-1 text-[#71717A] transition hover:bg-[#E4E4E7]/60 hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:bg-[#3F3F46]"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}

interface IOSInstallModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function IOSInstallModal({ isOpen, onClose }: IOSInstallModalProps) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 backdrop-blur-[2px] sm:items-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="ios-install-title"
        className="w-full max-w-sm rounded-2xl border border-[#E4E4E7] bg-white p-5 shadow-xl dark:border-[#3F3F46] dark:bg-[#111113]"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <img src="/pwa-64x64.png" alt="Aivaan" className="h-9 w-9 rounded-xl" />
            <div>
              <h3
                id="ios-install-title"
                className="text-sm font-semibold text-[#18181B] dark:text-[#FAFAFA]"
              >
                Install Aivaan on iOS
              </h3>
              <p className="text-xs text-[#71717A] dark:text-[#A1A1AA]">
                Add to your Home Screen
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close instructions"
            className="rounded-lg p-1 text-[#71717A] hover:bg-[#F8F9FA] dark:text-[#A1A1AA] dark:hover:bg-[#27272A]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <ol className="mt-4 space-y-3 text-xs text-[#18181B] dark:text-[#FAFAFA]">
          <li className="flex items-center gap-2.5">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#6366F1]/10 font-semibold text-[#6366F1] dark:text-[#818CF8]">
              1
            </span>
            <span className="flex items-center gap-1.5">
              Tap the <Share className="inline h-4 w-4 text-[#6366F1]" /> <strong>Share</strong> button in Safari.
            </span>
          </li>
          <li className="flex items-center gap-2.5">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#6366F1]/10 font-semibold text-[#6366F1] dark:text-[#818CF8]">
              2
            </span>
            <span className="flex items-center gap-1.5">
              Scroll and tap <PlusSquare className="inline h-4 w-4 text-[#6366F1]" /> <strong>Add to Home Screen</strong>.
            </span>
          </li>
          <li className="flex items-center gap-2.5">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#6366F1]/10 font-semibold text-[#6366F1] dark:text-[#818CF8]">
              3
            </span>
            <span>
              Tap <strong>Add</strong> in the top-right corner to launch Aivaan as an app.
            </span>
          </li>
        </ol>

        <button
          type="button"
          onClick={onClose}
          className="mt-5 w-full rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#4F46E5]"
        >
          Got it
        </button>
      </div>
    </div>
  );
}
