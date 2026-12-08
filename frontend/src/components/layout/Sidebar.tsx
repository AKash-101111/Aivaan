import { useState } from "react";
import {
  Check,
  Download,
  LogOut,
  MessageSquare,
  Moon,
  PanelLeftClose,
  Pencil,
  Plus,
  Search,
  Settings,
  Sun,
  Trash2,
  User as UserIcon,
  X,
} from "lucide-react";
import { AivaanLogo } from "../ui/AivaanLogo";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import type { ChatSession } from "../../types";
import { groupChatsByDate } from "../../utils/dateGroups";

interface SidebarProps {
  chats: ChatSession[];
  activeChatId: string | null;
  isOpenMobile: boolean;
  isCollapsedDesktop: boolean;
  onCloseMobile: () => void;
  onToggleCollapseDesktop: () => void;
  onNewChat: () => void;
  onSelectChat: (chatId: string) => void;
  onRenameChat: (chatId: string, title: string) => Promise<void>;
  onDeleteChat: (chatId: string) => Promise<void>;
  onOpenSettings: (tab?: "general" | "api" | "account") => void;
  canInstallApp?: boolean;
  onInstallApp?: () => void;
}

export function Sidebar({
  chats,
  activeChatId,
  isOpenMobile,
  isCollapsedDesktop,
  onCloseMobile,
  onToggleCollapseDesktop,
  onNewChat,
  onSelectChat,
  onRenameChat,
  onDeleteChat,
  onOpenSettings,
  canInstallApp = false,
  onInstallApp,
}: SidebarProps) {
  const { profile, user, signOut } = useAuth();
  const { resolvedTheme, toggleTheme } = useTheme();

  const [searchQuery, setSearchQuery] = useState("");
  const [editingChatId, setEditingChatId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);

  const displayName =
    profile?.full_name ||
    user?.user_metadata?.full_name ||
    user?.user_metadata?.name ||
    user?.email?.split("@")[0] ||
    "User";

  const avatarUrl = profile?.avatar_url || user?.user_metadata?.avatar_url || null;

  const filteredChats = searchQuery.trim()
    ? chats.filter((c) =>
        c.title.toLowerCase().includes(searchQuery.trim().toLowerCase())
      )
    : chats;

  const grouped = groupChatsByDate(filteredChats);

  const startRename = (chat: ChatSession) => {
    setEditingChatId(chat.id);
    setEditingTitle(chat.title);
    setConfirmDeleteId(null);
  };

  const commitRename = async (chatId: string) => {
    const trimmed = editingTitle.trim();
    setEditingChatId(null);
    if (trimmed) {
      await onRenameChat(chatId, trimmed);
    }
  };

  const sidebarBody = (
    <div className="flex h-full w-[268px] flex-col border-r border-[#E4E4E7] bg-[#F8F9FA] dark:border-[#3F3F46] dark:bg-[#111113]">
      {/* Top brand bar */}
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <AivaanLogo variant="inline" />
        <button
          type="button"
          onClick={onToggleCollapseDesktop}
          title="Collapse sidebar"
          className="hidden rounded-lg p-1.5 text-[#71717A] transition hover:bg-[#E4E4E7]/60 hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:bg-[#27272A] dark:hover:text-[#FAFAFA] md:inline-flex"
        >
          <PanelLeftClose className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onCloseMobile}
          title="Close sidebar"
          className="rounded-lg p-1.5 text-[#71717A] hover:bg-[#E4E4E7]/60 md:hidden dark:text-[#A1A1AA]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* New chat button */}
      <div className="px-3 pt-2">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className="flex w-full items-center gap-2 rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm font-medium text-[#18181B] shadow-2xs transition hover:border-[#6366F1]/50 hover:bg-[#FFFFFF] dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:hover:border-[#818CF8]/50"
        >
          <Plus className="h-4 w-4 text-[#71717A] dark:text-[#A1A1AA]" />
          <span>New chat</span>
        </button>
      </div>

      {/* Search conversations */}
      <div className="px-3 pt-2.5">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#71717A] dark:text-[#A1A1AA]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search conversations..."
            className="w-full rounded-lg border border-transparent bg-[#E4E4E7]/50 py-1.5 pl-8 pr-3 text-xs text-[#18181B] placeholder-[#71717A] transition focus:border-[#6366F1] focus:bg-white focus:outline-none dark:bg-[#27272A]/70 dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA] dark:focus:bg-[#18181B]"
          />
        </div>
      </div>

      {/* Conversation history */}
      <div className="mt-3 flex-1 overflow-y-auto px-2 pb-3">
        {grouped.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-[#71717A] dark:text-[#A1A1AA]">
            {searchQuery.trim()
              ? "No matching conversations."
              : "Your conversations will appear here."}
          </div>
        ) : (
          <div className="space-y-4">
            {grouped.map((group) => (
              <div key={group.label}>
                <div className="px-2.5 pb-1 text-[11px] font-medium text-[#71717A] dark:text-[#A1A1AA]">
                  {group.label}
                </div>
                <div className="space-y-0.5">
                  {group.items.map((chat) => {
                    const isActive = chat.id === activeChatId;
                    const isEditing = editingChatId === chat.id;
                    const isDeleting = confirmDeleteId === chat.id;

                    return (
                      <div
                        key={chat.id}
                        className={`group relative flex items-center rounded-lg px-2.5 py-2 text-sm transition ${
                          isActive
                            ? "bg-[#E4E4E7]/80 font-medium text-[#18181B] dark:bg-[#27272A] dark:text-[#FAFAFA]"
                            : "text-[#18181B]/85 hover:bg-[#E4E4E7]/50 dark:text-[#FAFAFA]/85 dark:hover:bg-[#27272A]/60"
                        }`}
                      >
                        {isEditing ? (
                          <div className="flex w-full items-center gap-1">
                            <input
                              type="text"
                              autoFocus
                              value={editingTitle}
                              onChange={(e) => setEditingTitle(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") commitRename(chat.id);
                                if (e.key === "Escape") setEditingChatId(null);
                              }}
                              className="w-full rounded border border-[#6366F1] bg-white px-2 py-0.5 text-xs text-[#18181B] focus:outline-none dark:bg-[#18181B] dark:text-[#FAFAFA]"
                            />
                            <button
                              type="button"
                              onClick={() => commitRename(chat.id)}
                              className="rounded p-1 text-[#16A34A] hover:bg-[#16A34A]/10"
                              title="Save title"
                            >
                              <Check className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        ) : isDeleting ? (
                          <div className="flex w-full items-center justify-between gap-2 text-xs">
                            <span className="truncate text-[#DC2626]">Delete chat?</span>
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                onClick={async () => {
                                  setConfirmDeleteId(null);
                                  await onDeleteChat(chat.id);
                                }}
                                className="rounded bg-[#DC2626] px-2 py-0.5 text-[11px] font-medium text-white hover:bg-[#DC2626]/90"
                              >
                                Delete
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteId(null)}
                                className="rounded px-1.5 py-0.5 text-[11px] text-[#71717A] hover:bg-[#E4E4E7] dark:hover:bg-[#3F3F46]"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                onSelectChat(chat.id);
                                onCloseMobile();
                              }}
                              className="flex min-w-0 flex-1 items-center gap-2 text-left"
                            >
                              <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#71717A] dark:text-[#A1A1AA]" />
                              <span className="truncate text-[13px]">{chat.title}</span>
                            </button>
                            <div className="ml-1 hidden shrink-0 items-center gap-0.5 group-hover:flex">
                              <button
                                type="button"
                                onClick={() => startRename(chat)}
                                title="Rename"
                                className="rounded p-1 text-[#71717A] hover:bg-white hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:bg-[#3F3F46] dark:hover:text-[#FAFAFA]"
                              >
                                <Pencil className="h-3 w-3" />
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteId(chat.id)}
                                title="Delete"
                                className="rounded p-1 text-[#71717A] hover:bg-white hover:text-[#DC2626] dark:text-[#A1A1AA] dark:hover:bg-[#3F3F46]"
                              >
                                <Trash2 className="h-3 w-3" />
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Bottom controls */}
      <div className="border-t border-[#E4E4E7] p-2.5 dark:border-[#3F3F46]">
        {canInstallApp && onInstallApp && (
          <button
            type="button"
            onClick={() => {
              onInstallApp();
              onCloseMobile();
            }}
            className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium text-[#6366F1] transition hover:bg-[#6366F1]/10 dark:text-[#818CF8]"
          >
            <Download className="h-4 w-4" />
            <span>Install App</span>
          </button>
        )}

        <button
          type="button"
          onClick={() => {
            onOpenSettings("general");
            onCloseMobile();
          }}
          className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-[#18181B] transition hover:bg-[#E4E4E7]/60 dark:text-[#FAFAFA] dark:hover:bg-[#27272A]"
        >
          <Settings className="h-4 w-4 text-[#71717A] dark:text-[#A1A1AA]" />
          <span>Settings</span>
        </button>

        <button
          type="button"
          onClick={toggleTheme}
          className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-[#18181B] transition hover:bg-[#E4E4E7]/60 dark:text-[#FAFAFA] dark:hover:bg-[#27272A]"
        >
          {resolvedTheme === "dark" ? (
            <Sun className="h-4 w-4 text-[#71717A] dark:text-[#A1A1AA]" />
          ) : (
            <Moon className="h-4 w-4 text-[#71717A] dark:text-[#A1A1AA]" />
          )}
          <span>Theme</span>
        </button>

        {/* User Profile Row */}
        <div className="relative mt-1">
          <button
            type="button"
            onClick={() => setProfileMenuOpen((prev) => !prev)}
            className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left transition hover:bg-[#E4E4E7]/60 dark:hover:bg-[#27272A]"
          >
            {avatarUrl ? (
              <img
                src={avatarUrl}
                alt={displayName}
                className="h-7 w-7 rounded-full object-cover"
              />
            ) : (
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#E4E4E7] bg-white text-[#18181B] dark:border-[#3F3F46] dark:bg-[#27272A] dark:text-[#FAFAFA]">
                <UserIcon className="h-3.5 w-3.5" />
              </div>
            )}
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium text-[#18181B] dark:text-[#FAFAFA]">
                {displayName}
              </div>
              <div className="text-[11px] text-[#71717A] dark:text-[#A1A1AA]">
                My account
              </div>
            </div>
          </button>

          {profileMenuOpen && (
            <div className="absolute bottom-full left-0 right-0 z-20 mb-1.5 rounded-xl border border-[#E4E4E7] bg-white p-1.5 shadow-lg dark:border-[#3F3F46] dark:bg-[#27272A]">
              <button
                type="button"
                onClick={() => {
                  setProfileMenuOpen(false);
                  onOpenSettings("account");
                  onCloseMobile();
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[#18181B] hover:bg-[#F8F9FA] dark:text-[#FAFAFA] dark:hover:bg-[#3F3F46]/60"
              >
                <UserIcon className="h-3.5 w-3.5" />
                <span>Account settings</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setProfileMenuOpen(false);
                  signOut();
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[#DC2626] hover:bg-[#DC2626]/10"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span>Sign out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`hidden h-full shrink-0 transition-all duration-200 md:block ${
          isCollapsedDesktop ? "w-0 overflow-hidden" : "w-[268px]"
        }`}
      >
        {sidebarBody}
      </aside>

      {/* Mobile drawer */}
      {isOpenMobile && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/40 backdrop-blur-[1px]"
            onClick={onCloseMobile}
          />
          <div className="relative z-50 h-full">{sidebarBody}</div>
        </div>
      )}
    </>
  );
}
