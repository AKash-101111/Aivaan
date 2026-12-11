import { useCallback, useEffect, useState } from "react";
import { Info, Menu, PanelLeftOpen } from "lucide-react";
import { ChatComposer } from "../components/chat/ChatComposer";
import { MessageList } from "../components/chat/MessageList";
import { WelcomeScreen } from "../components/chat/WelcomeScreen";
import { Sidebar } from "../components/layout/Sidebar";
import { InstallBanner, IOSInstallModal } from "../components/pwa/InstallPrompt";
import { OfflineBanner } from "../components/pwa/OfflineBanner";
import { SettingsModal } from "../components/settings/SettingsModal";
import { useAuth } from "../context/AuthContext";
import { usePWAInstall } from "../hooks/usePWAInstall";
import { api, ApiRequestError } from "../services/api";
import type { ApiSettings, ChatSession, Message } from "../types";

export function Chat() {
  const { profile, user } = useAuth();

  const [chats, setChats] = useState<ChatSession[]>([]);
  const [activeChatId, setActiveChatId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [composerValue, setComposerValue] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);

  const [apiSettings, setApiSettings] = useState<ApiSettings | null>(null);

  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [desktopSidebarCollapsed, setDesktopSidebarCollapsed] = useState(false);

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<"general" | "api" | "account">("general");

  const {
    isInstallable,
    isDismissed,
    showIOSModal,
    setShowIOSModal,
    promptInstall,
    dismissInstall,
  } = usePWAInstall();

  const historyEnabled = profile?.chat_history_enabled ?? true;

  const displayName =
    profile?.full_name ||
    user?.user_metadata?.full_name ||
    user?.user_metadata?.name ||
    user?.email?.split("@")[0] ||
    "User";

  const loadInitialData = useCallback(async () => {
    try {
      const [chatsData, settingsData] = await Promise.all([
        api.listChats(),
        api.getSettings(),
      ]);
      setChats(chatsData);
      setApiSettings(settingsData);
    } catch {
      // Initial load errors handled gracefully when user interacts
    }
  }, []);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  const handleSelectChat = async (chatId: string) => {
    setActiveChatId(chatId);
    try {
      const msgs = await api.listMessages(chatId);
      setMessages(msgs);
    } catch {
      setMessages([]);
    }
  };

  const handleNewChat = () => {
    setActiveChatId(null);
    setMessages([]);
    setComposerValue("");
  };

  const handleRenameChat = async (chatId: string, title: string) => {
    const updated = await api.renameChat(chatId, title);
    setChats((prev) => prev.map((c) => (c.id === chatId ? updated : c)));
  };

  const handleDeleteChat = async (chatId: string) => {
    await api.deleteChat(chatId);
    setChats((prev) => prev.filter((c) => c.id !== chatId));
    if (activeChatId === chatId) {
      setActiveChatId(null);
      setMessages([]);
    }
  };

  const handleSend = async () => {
    const text = composerValue.trim();
    if (!text || isGenerating) return;

    setComposerValue("");
    setIsGenerating(true);

    const tempUserId = `temp-user-${Date.now()}`;
    const streamAssistantId = `stream-assistant-${Date.now()}`;
    const optimisticUserMsg: Message = {
      id: tempUserId,
      session_id: activeChatId || "temporary",
      role: "user",
      content: text,
      model: null,
      status: "completed",
      created_at: new Date().toISOString(),
    };

    const previousMessages = messages;
    setMessages((prev) => [...prev, optimisticUserMsg]);

    let targetChatId = activeChatId;
    try {
      if (historyEnabled && !targetChatId) {
        const created = await api.createChat("New chat");
        targetChatId = created.id;
        setActiveChatId(created.id);
        setChats((prev) => [created, ...prev]);
      }

      const streamChatId = historyEnabled ? targetChatId! : "temporary";
      const contextMessages = !historyEnabled
        ? previousMessages
            .filter((m) => m.status === "completed")
            .map((m) => ({ role: m.role, content: m.content }))
        : undefined;

      let hasReceivedChunk = false;

      await api.sendMessageStream(
        streamChatId,
        {
          content: text,
          model: apiSettings?.selected_model || apiSettings?.configured_model,
          context_messages: contextMessages,
        },
        {
          onMeta: ({ user_message, chat_title }) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempUserId ? user_message : m))
            );
            if (chat_title && historyEnabled && targetChatId) {
              setChats((prev) =>
                prev.map((c) =>
                  c.id === targetChatId
                    ? { ...c, title: chat_title, updated_at: new Date().toISOString() }
                    : c
                )
              );
            }
          },
          onChunk: (chunkText) => {
            if (!hasReceivedChunk) {
              hasReceivedChunk = true;
              setMessages((prev) => [
                ...prev,
                {
                  id: streamAssistantId,
                  session_id: streamChatId,
                  role: "assistant",
                  content: chunkText,
                  model: null,
                  status: "completed",
                  created_at: new Date().toISOString(),
                },
              ]);
            } else {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === streamAssistantId
                    ? { ...m, content: m.content + chunkText }
                    : m
                )
              );
            }
          },
          onDone: (assistantMsg) => {
            setMessages((prev) => {
              const hasStreamMsg = prev.some((m) => m.id === streamAssistantId);
              if (hasStreamMsg) {
                return prev.map((m) =>
                  m.id === streamAssistantId ? assistantMsg : m
                );
              }
              return [...prev, assistantMsg];
            });
          },
          onError: (payload, assistantErr) => {
            const errMsg: Message = assistantErr
              ? { ...assistantErr, errorMeta: payload }
              : {
                  id: `client-err-${Date.now()}`,
                  session_id: streamChatId,
                  role: "assistant",
                  content: payload.message,
                  model: null,
                  status: "error",
                  created_at: new Date().toISOString(),
                  errorMeta: payload,
                };
            setMessages((prev) => [
              ...prev.filter((m) => m.id !== streamAssistantId),
              errMsg,
            ]);
          },
        }
      );
    } catch (err) {
      const payload =
        err instanceof ApiRequestError
          ? err.payload
          : { code: "UNKNOWN_ERROR", message: "Failed to generate response.", retryable: true };
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== streamAssistantId),
        {
          id: `client-err-${Date.now()}`,
          session_id: targetChatId || "temporary",
          role: "assistant",
          content: payload.message,
          model: null,
          status: "error",
          created_at: new Date().toISOString(),
          errorMeta: payload,
        },
      ]);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleRetry = async (
    messageId: string,
    options?: { allowFallback?: boolean; fallbackModel?: string }
  ) => {
    if (isGenerating) return;
    setIsGenerating(true);

    const selectedModel = apiSettings?.selected_model || apiSettings?.configured_model;

    if (!historyEnabled || !activeChatId || messageId.startsWith("client-err-") || messageId.startsWith("temp-err-")) {
      // Retry by re-sending the last user message without duplicating it in UI or DB
      const idx = messages.findIndex((m) => m.id === messageId);
      const precedingUser = [...messages.slice(0, idx)].reverse().find((m) => m.role === "user");
      if (!precedingUser) {
        setIsGenerating(false);
        return;
      }
      try {
        const contextMessages = messages
          .slice(0, idx)
          .filter((m) => m.status === "completed" && m.id !== precedingUser.id)
          .map((m) => ({ role: m.role, content: m.content }));

        const isPersistedUserMsg =
          historyEnabled &&
          Boolean(activeChatId) &&
          !precedingUser.id.startsWith("temp-user-");

        const result = await api.sendMessage(activeChatId || "temporary", {
          content: precedingUser.content,
          model: selectedModel,
          allow_fallback: Boolean(options?.allowFallback),
          fallback_model: options?.fallbackModel,
          reuse_user_message_id: isPersistedUserMsg ? precedingUser.id : undefined,
          context_messages: contextMessages,
        });
        setMessages((prev) =>
          prev.map((m) => (m.id === messageId ? result.assistant_message : m))
        );
      } catch (err) {
        const payload =
          err instanceof ApiRequestError
            ? err.payload
            : { code: "UNKNOWN_ERROR", message: "Retry failed.", retryable: true };
        setMessages((prev) =>
          prev.map((m) =>
            m.id === messageId
              ? { ...m, content: payload.message, status: "error", errorMeta: payload }
              : m
          )
        );
      } finally {
        setIsGenerating(false);
      }
      return;
    }

    try {
      const updated = await api.retryMessage(activeChatId, messageId, {
        model: selectedModel,
        allow_fallback: Boolean(options?.allowFallback),
        fallback_model: options?.fallbackModel,
      });
      setMessages((prev) => prev.map((m) => (m.id === messageId ? updated : m)));
    } catch (err) {
      const payload =
        err instanceof ApiRequestError
          ? err.payload
          : { code: "UNKNOWN_ERROR", message: "Retry failed.", retryable: true };
      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId
            ? { ...m, content: payload.message, status: "error", errorMeta: payload }
            : m
        )
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const handleRegenerate = async (messageId: string) => {
    if (!activeChatId || isGenerating || !historyEnabled) return;
    setIsGenerating(true);
    try {
      const updated = await api.regenerateMessage(activeChatId, messageId);
      setMessages((prev) => prev.map((m) => (m.id === messageId ? updated : m)));
    } catch (err) {
      const payload =
        err instanceof ApiRequestError
          ? err.payload
          : { code: "UNKNOWN_ERROR", message: "Regeneration failed.", retryable: true };
      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId
            ? { ...m, content: payload.message, status: "error", errorMeta: payload }
            : m
        )
      );
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <div className="flex h-[100dvh] overflow-hidden bg-white dark:bg-[#18181B]">
      <Sidebar
        chats={chats}
        activeChatId={activeChatId}
        isOpenMobile={mobileSidebarOpen}
        isCollapsedDesktop={desktopSidebarCollapsed}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        onToggleCollapseDesktop={() => setDesktopSidebarCollapsed(true)}
        onNewChat={handleNewChat}
        onSelectChat={handleSelectChat}
        onRenameChat={handleRenameChat}
        onDeleteChat={handleDeleteChat}
        onOpenSettings={(tab = "general") => {
          setSettingsTab(tab);
          setSettingsOpen(true);
        }}
        canInstallApp={isInstallable}
        onInstallApp={promptInstall}
      />

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <OfflineBanner />
        {/* Top Header */}
        <header className="flex h-14 shrink-0 items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="Open menu"
              className="rounded-lg p-1.5 text-[#71717A] hover:bg-[#F8F9FA] md:hidden dark:text-[#A1A1AA] dark:hover:bg-[#27272A]"
            >
              <Menu className="h-5 w-5" />
            </button>
            {desktopSidebarCollapsed && (
              <button
                type="button"
                onClick={() => setDesktopSidebarCollapsed(false)}
                title="Expand sidebar"
                className="hidden rounded-lg p-1.5 text-[#71717A] hover:bg-[#F8F9FA] md:inline-flex dark:text-[#A1A1AA] dark:hover:bg-[#27272A]"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
            )}
            <span className="text-sm font-semibold text-[#18181B] dark:text-[#FAFAFA]">
              Aivaan
            </span>
          </div>
        </header>

        {!historyEnabled && (
          <div className="mx-auto flex w-full max-w-3xl items-center gap-2 px-4 pb-1 text-xs text-[#D97706]">
            <Info className="h-3.5 w-3.5 shrink-0" />
            <span>
              Chat history is disabled in Settings. Conversations in this mode are temporary and will not be saved.
            </span>
          </div>
        )}

        {/* Messages or Welcome Screen */}
        {messages.length === 0 ? (
          <WelcomeScreen
            userName={displayName}
            onSelectSuggestion={(prompt) => setComposerValue(prompt)}
          />
        ) : (
          <MessageList
            messages={messages}
            isGenerating={isGenerating}
            onRetry={handleRetry}
            onRegenerate={handleRegenerate}
            onOpenApiSettings={() => {
              setSettingsTab("api");
              setSettingsOpen(true);
            }}
          />
        )}

        {/* Optional Dismissible Install Banner */}
        <InstallBanner
          visible={isInstallable && !isDismissed}
          onInstall={promptInstall}
          onDismiss={dismissInstall}
        />

        {/* Bottom Chat Composer */}
        <ChatComposer
          value={composerValue}
          onChange={setComposerValue}
          onSend={handleSend}
          loading={isGenerating}
        />
      </div>

      <IOSInstallModal
        isOpen={showIOSModal}
        onClose={() => setShowIOSModal(false)}
      />

      <SettingsModal
        isOpen={settingsOpen}
        initialTab={settingsTab}
        apiSettings={apiSettings}
        onClose={() => setSettingsOpen(false)}
        onApiSettingsUpdated={(updated) => {
          setApiSettings(updated);
        }}
      />
    </div>
  );
}
