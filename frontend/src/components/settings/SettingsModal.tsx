import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  Loader2,
  LogOut,
  Settings as SettingsIcon,
  ShieldCheck,
  Sparkles,
  Trash2,
  User as UserIcon,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { api, ApiRequestError } from "../../services/api";
import type { ApiSettings, ModelInfo, ThemeMode } from "../../types";

interface SettingsModalProps {
  isOpen: boolean;
  initialTab: "general" | "api" | "account";
  apiSettings: ApiSettings | null;
  onClose: () => void;
  onApiSettingsUpdated: (settings: ApiSettings) => void;
}

type LocalConnectionStatus =
  | "verified"
  | "invalid_key"
  | "model_unavailable"
  | "quota_exceeded"
  | "service_unavailable"
  | "failed"
  | null;

const LANGUAGES = [
  "English",
  "Spanish",
  "French",
  "German",
  "Hindi",
  "Japanese",
  "Portuguese",
  "Chinese (Simplified)",
];

export function SettingsModal({
  isOpen,
  initialTab,
  apiSettings,
  onClose,
  onApiSettingsUpdated,
}: SettingsModalProps) {
  const { profile, user, updateProfile, signOut } = useAuth();
  const { theme, setTheme } = useTheme();

  const [activeTab, setActiveTab] = useState<"general" | "api" | "account">(initialTab);

  // General state
  const [preferredLanguage, setPreferredLanguage] = useState(
    profile?.preferred_language || "English"
  );
  const [chatHistoryEnabled, setChatHistoryEnabled] = useState(
    profile?.chat_history_enabled ?? true
  );
  const [generalStatus, setGeneralStatus] = useState<string | null>(null);
  const [savingGeneral, setSavingGeneral] = useState(false);

  // API Integration state
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [selectedModel, setSelectedModel] = useState(
    apiSettings?.selected_model || apiSettings?.configured_model || ""
  );
  const [discoveredModels, setDiscoveredModels] = useState<ModelInfo[]>(
    apiSettings?.models || []
  );
  const [discoveringModels, setDiscoveringModels] = useState(false);
  const [showApiKey, setShowApiKey] = useState(false);
  const [testingConn, setTestingConn] = useState(false);
  const [savingApi, setSavingApi] = useState(false);
  const [removingKey, setRemovingKey] = useState(false);
  const [localStatus, setLocalStatus] = useState<LocalConnectionStatus>(null);
  const [apiFeedback, setApiFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  // Account state
  const [fullNameInput, setFullNameInput] = useState(
    profile?.full_name || user?.user_metadata?.full_name || ""
  );
  const [savingAccount, setSavingAccount] = useState(false);
  const [accountStatus, setAccountStatus] = useState<string | null>(null);

  const wasOpenRef = useRef(false);

  useEffect(() => {
    if (isOpen && !wasOpenRef.current) {
      setActiveTab(initialTab);
      setApiFeedback(null);
      setGeneralStatus(null);
      setAccountStatus(null);
      setApiKeyInput("");
      setSelectedModel(
        apiSettings?.selected_model || apiSettings?.configured_model || ""
      );
      setDiscoveredModels(apiSettings?.models || []);
      setShowApiKey(false);
      setLocalStatus(null);
      setPreferredLanguage(profile?.preferred_language || "English");
      setChatHistoryEnabled(profile?.chat_history_enabled ?? true);
      setFullNameInput(profile?.full_name || user?.user_metadata?.full_name || "");
    } else if (!isOpen && wasOpenRef.current) {
      setApiKeyInput("");
      setSelectedModel(
        apiSettings?.selected_model || apiSettings?.configured_model || ""
      );
      setShowApiKey(false);
      setApiFeedback(null);
      setLocalStatus(null);
    }
    wasOpenRef.current = isOpen;
  }, [isOpen, initialTab, profile, user]);

  if (!isOpen) return null;

  const handleThemeChange = async (nextTheme: ThemeMode) => {
    setTheme(nextTheme);
    try {
      await updateProfile({ theme: nextTheme });
    } catch {
      // Local theme still applied
    }
  };

  const handleSaveGeneral = async () => {
    setSavingGeneral(true);
    setGeneralStatus(null);
    try {
      await updateProfile({
        preferred_language: preferredLanguage,
        chat_history_enabled: chatHistoryEnabled,
      });
      setGeneralStatus("Preferences saved.");
    } catch {
      setGeneralStatus("Failed to save preferences.");
    } finally {
      setSavingGeneral(false);
    }
  };

  const mapErrorToStatus = (err: ApiRequestError): LocalConnectionStatus => {
    const code = err.payload.code;
    if (code === "INVALID_API_KEY" || code === "PERMISSION_DENIED" || code === "BILLING_REQUIRED") {
      return "invalid_key";
    }
    if (code === "UNSUPPORTED_MODEL") {
      return "model_unavailable";
    }
    if (code === "QUOTA_EXCEEDED" || code === "RATE_LIMITED") {
      return "quota_exceeded";
    }
    if (code === "GEMINI_UNAVAILABLE" || code === "GEMINI_TIMEOUT") {
      return "service_unavailable";
    }
    return "failed";
  };

  const handleDiscoverModels = async (forceRefresh = true) => {
    if (discoveringModels) return;
    setDiscoveringModels(true);
    setApiFeedback(null);
    try {
      const res = await api.discoverModels(apiKeyInput.trim() || undefined, forceRefresh);
      setDiscoveredModels(res.models);
      if (!selectedModel && res.default_model) {
        setSelectedModel(res.default_model);
      } else if (!selectedModel && res.models.length > 0) {
        setSelectedModel(res.models[0].id);
      }
      if (res.models.length === 0) {
        setApiFeedback({
          type: "error",
          text: "No compatible text-generation models were returned for this API key.",
        });
      }
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setLocalStatus(mapErrorToStatus(err));
        setApiFeedback({ type: "error", text: err.payload.message });
      } else {
        setApiFeedback({ type: "error", text: "Failed to discover models." });
      }
    } finally {
      setDiscoveringModels(false);
    }
  };

  const handleTestConnection = async () => {
    if (testingConn || savingApi) return;
    setTestingConn(true);
    setApiFeedback(null);
    try {
      const res = await api.testApiKey(
        apiKeyInput.trim() || undefined,
        selectedModel || undefined
      );
      setLocalStatus("verified");
      setApiFeedback({ type: "success", text: res.message });
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setLocalStatus(mapErrorToStatus(err));
        setApiFeedback({ type: "error", text: err.payload.message });
      } else {
        setLocalStatus("failed");
        setApiFeedback({ type: "error", text: "Connection test failed." });
      }
    } finally {
      setTestingConn(false);
    }
  };

  const handleSaveAndApplyApi = async () => {
    if (savingApi || testingConn) return;
    const trimmedKey = apiKeyInput.trim();
    if (!trimmedKey && !apiSettings?.has_api_key) {
      setApiFeedback({
        type: "error",
        text: "Please enter a Gemini API key before saving.",
      });
      return;
    }

    setSavingApi(true);
    setApiFeedback(null);
    try {
      const updated = trimmedKey
        ? await api.saveApiSettings(trimmedKey, selectedModel || undefined)
        : await api.updateSelectedModel(selectedModel);
      setApiKeyInput("");
      setSelectedModel(
        updated.selected_model || updated.configured_model || selectedModel
      );
      if (updated.models) {
        setDiscoveredModels(updated.models);
      }
      setShowApiKey(false);
      setLocalStatus(updated.connection_status === "verified" ? "verified" : null);
      onApiSettingsUpdated(updated);
      setApiFeedback({
        type: "success",
        text: trimmedKey
          ? `API key verified, encrypted, and saved for ${updated.selected_model || updated.configured_model}.`
          : `Model updated to ${updated.selected_model || updated.configured_model}.`,
      });
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setLocalStatus(mapErrorToStatus(err));
        setApiFeedback({ type: "error", text: err.payload.message });
      } else {
        setLocalStatus("failed");
        setApiFeedback({ type: "error", text: "Failed to save API settings." });
      }
    } finally {
      setSavingApi(false);
    }
  };

  const handleRemoveApiKey = async () => {
    setRemovingKey(true);
    setApiFeedback(null);
    try {
      const updated = await api.deleteApiKey();
      setApiKeyInput("");
      setLocalStatus(null);
      onApiSettingsUpdated(updated);
      setApiFeedback({ type: "success", text: "API key removed." });
    } catch (err) {
      const message =
        err instanceof ApiRequestError
          ? err.payload.message
          : "Failed to remove API key.";
      setApiFeedback({ type: "error", text: message });
    } finally {
      setRemovingKey(false);
    }
  };

  const handleSaveAccount = async () => {
    if (!fullNameInput.trim()) return;
    setSavingAccount(true);
    setAccountStatus(null);
    try {
      await updateProfile({ full_name: fullNameInput.trim() });
      setAccountStatus("Display name updated.");
    } catch {
      setAccountStatus("Failed to update display name.");
    } finally {
      setSavingAccount(false);
    }
  };

  const getConnectionStatusDisplay = (): { label: string; colorClass: string } => {
    if (testingConn) {
      return {
        label: "Testing connection...",
        colorClass: "text-[#6366F1] dark:text-[#818CF8]",
      };
    }
    if (localStatus === "verified") {
      return {
        label: apiKeyInput.trim() ? "Key verified (unsaved)" : "Connection verified",
        colorClass: "text-[#16A34A]",
      };
    }
    if (localStatus === "invalid_key") {
      return { label: "Invalid API key", colorClass: "text-[#DC2626]" };
    }
    if (localStatus === "model_unavailable") {
      return { label: "Model unavailable", colorClass: "text-[#D97706]" };
    }
    if (localStatus === "quota_exceeded") {
      return { label: "Quota exceeded", colorClass: "text-[#DC2626]" };
    }
    if (localStatus === "service_unavailable") {
      return { label: "High demand — try again", colorClass: "text-[#D97706]" };
    }
    if (localStatus === "failed") {
      return { label: "Connection failed", colorClass: "text-[#DC2626]" };
    }
    if (apiSettings?.has_api_key) {
      if (apiSettings.connection_status === "verified" && !apiKeyInput.trim()) {
        return { label: "Connection verified", colorClass: "text-[#16A34A]" };
      }
      return { label: "API key saved (not verified)", colorClass: "text-[#D97706]" };
    }
    return { label: "Not configured", colorClass: "text-[#71717A] dark:text-[#A1A1AA]" };
  };

  const statusDisplay = getConnectionStatusDisplay();
  const avatarUrl = profile?.avatar_url || user?.user_metadata?.avatar_url || null;
  const authProvider =
    profile?.auth_provider || user?.app_metadata?.provider || "email";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-title"
        className="w-full max-w-2xl overflow-hidden rounded-2xl border border-[#E4E4E7] bg-white shadow-xl dark:border-[#3F3F46] dark:bg-[#111113]"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E4E4E7] px-6 py-4 dark:border-[#3F3F46]">
          <div className="flex items-center gap-2.5">
            <SettingsIcon className="h-5 w-5 text-[#18181B] dark:text-[#FAFAFA]" />
            <h2
              id="settings-title"
              className="text-base font-semibold text-[#18181B] dark:text-[#FAFAFA]"
            >
              Settings
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded-lg p-1.5 text-[#71717A] transition hover:bg-[#F8F9FA] hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:bg-[#27272A] dark:hover:text-[#FAFAFA]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex items-center gap-2 border-b border-[#E4E4E7] px-6 py-3 dark:border-[#3F3F46]">
          {(
            [
              { id: "general", label: "General" },
              { id: "api", label: "API Integration" },
              { id: "account", label: "Account" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`rounded-full px-4 py-1.5 text-xs font-medium transition ${
                activeTab === tab.id
                  ? "bg-[#F4F4F5] text-[#18181B] dark:bg-[#27272A] dark:text-[#FAFAFA]"
                  : "text-[#71717A] hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:text-[#FAFAFA]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Tab body */}
        <div className="max-h-[72vh] overflow-y-auto px-6 py-5">
          {activeTab === "general" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-sm font-medium text-[#18181B] dark:text-[#FAFAFA]">
                  Appearance
                </h3>
                <p className="mt-0.5 text-xs text-[#71717A] dark:text-[#A1A1AA]">
                  Choose how Aivaan looks on your device.
                </p>
                <div className="mt-3 grid grid-cols-3 gap-2.5">
                  {(["light", "dark", "system"] as const).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => handleThemeChange(mode)}
                      className={`rounded-xl border px-3 py-2.5 text-xs font-medium capitalize transition ${
                        theme === mode
                          ? "border-[#6366F1] bg-[#6366F1]/10 text-[#6366F1] dark:border-[#818CF8] dark:text-[#818CF8]"
                          : "border-[#E4E4E7] text-[#18181B] hover:bg-[#F8F9FA] dark:border-[#3F3F46] dark:text-[#FAFAFA] dark:hover:bg-[#27272A]"
                      }`}
                    >
                      {mode}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label
                  htmlFor="pref-language"
                  className="block text-sm font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Preferred response language
                </label>
                <select
                  id="pref-language"
                  value={preferredLanguage}
                  onChange={(e) => setPreferredLanguage(e.target.value)}
                  className="mt-2 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#6366F1] focus:outline-none dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA]"
                >
                  {LANGUAGES.map((lang) => (
                    <option key={lang} value={lang}>
                      {lang}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-start justify-between gap-4 rounded-xl border border-[#E4E4E7] p-4 dark:border-[#3F3F46]">
                <div>
                  <h4 className="text-sm font-medium text-[#18181B] dark:text-[#FAFAFA]">
                    Save chat history
                  </h4>
                  <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
                    {chatHistoryEnabled
                      ? "New conversations are saved to your account history."
                      : "Chat history is disabled. New conversations are temporary and will not be stored persistently."}
                  </p>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={chatHistoryEnabled}
                  onClick={() => setChatHistoryEnabled((prev) => !prev)}
                  className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors ${
                    chatHistoryEnabled
                      ? "bg-[#6366F1]"
                      : "bg-[#E4E4E7] dark:bg-[#3F3F46]"
                  }`}
                >
                  <span
                    className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow transition ${
                      chatHistoryEnabled ? "translate-x-5" : "translate-x-0"
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between pt-1">
                <span className="text-xs text-[#16A34A]">{generalStatus}</span>
                <button
                  type="button"
                  onClick={handleSaveGeneral}
                  disabled={savingGeneral}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-medium text-white hover:bg-[#4F46E5] disabled:opacity-60"
                >
                  {savingGeneral && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  <span>Save preferences</span>
                </button>
              </div>
            </div>
          )}

          {activeTab === "api" && (
            <div className="space-y-5">
              <div>
                <h3 className="text-sm font-semibold text-[#18181B] dark:text-[#FAFAFA]">
                  AI provider
                </h3>
                <div className="mt-3 flex items-center justify-between border-b border-[#E4E4E7] pb-4 dark:border-[#3F3F46]">
                  <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#6366F1]/10 text-[#6366F1] dark:text-[#818CF8]">
                      <Sparkles className="h-5 w-5" />
                    </div>
                    <div>
                      <div className="text-sm font-medium text-[#18181B] dark:text-[#FAFAFA]">
                        Google Gemini
                      </div>
                      <div className="text-xs text-[#71717A] dark:text-[#A1A1AA]">
                        Bring your own API key
                      </div>
                    </div>
                  </div>
                  <span className="rounded-full bg-[#F4F4F5] px-3 py-1 text-xs font-medium text-[#18181B] dark:bg-[#27272A] dark:text-[#FAFAFA]">
                    Selected
                  </span>
                </div>
              </div>

              {/* Connection status & saved key */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E4E4E7] bg-[#F8F9FA] px-3.5 py-2.5 text-xs dark:border-[#3F3F46] dark:bg-[#18181B]">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`font-medium ${statusDisplay.colorClass}`}>
                    {statusDisplay.label}
                  </span>
                  {apiSettings?.has_api_key && apiSettings.masked_api_key && (
                    <>
                      <span className="text-[#71717A]">•</span>
                      <span className="font-mono text-[#18181B] dark:text-[#FAFAFA]">
                        {apiSettings.masked_api_key}
                      </span>
                    </>
                  )}
                  {apiSettings?.has_api_key && apiSettings.updated_at && (
                    <span className="text-[#71717A] dark:text-[#A1A1AA]">
                      (Updated {new Date(apiSettings.updated_at).toLocaleDateString()})
                    </span>
                  )}
                </div>
                {apiSettings?.has_api_key && (
                  <button
                    type="button"
                    onClick={handleRemoveApiKey}
                    disabled={removingKey}
                    className="inline-flex items-center gap-1 text-[#DC2626] hover:underline disabled:opacity-60"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Remove key</span>
                  </button>
                )}
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="gemini-model"
                    className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                  >
                    Gemini model
                  </label>
                  <button
                    type="button"
                    onClick={() => handleDiscoverModels(true)}
                    disabled={discoveringModels || (!apiKeyInput.trim() && !apiSettings?.has_api_key)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#6366F1] hover:underline disabled:opacity-40 dark:text-[#818CF8]"
                  >
                    {discoveringModels && <Loader2 className="h-3 w-3 animate-spin" />}
                    <span>{discoveringModels ? "Discovering..." : "Refresh models"}</span>
                  </button>
                </div>
                {(() => {
                  const baseList: ModelInfo[] =
                    discoveredModels.length > 0
                      ? discoveredModels
                      : (apiSettings?.available_models || []).map((id) => ({
                          id,
                          display_name: id,
                        }));
                  const hasSelected =
                    Boolean(selectedModel) &&
                    baseList.some((m) => m.id === selectedModel);
                  const options: ModelInfo[] =
                    selectedModel && !hasSelected
                      ? [{ id: selectedModel, display_name: selectedModel }, ...baseList]
                      : baseList;

                  return (
                    <select
                      id="gemini-model"
                      value={selectedModel}
                      onChange={(e) => {
                        setSelectedModel(e.target.value);
                        setLocalStatus(null);
                        setApiFeedback(null);
                      }}
                      className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#6366F1] focus:outline-none dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA]"
                    >
                      {options.length === 0 ? (
                        <option value="">
                          Enter API key and click Refresh models
                        </option>
                      ) : (
                        options.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.display_name && m.display_name !== m.id
                              ? `${m.display_name} (${m.id})`
                              : m.id}
                          </option>
                        ))
                      )}
                    </select>
                  );
                })()}
                <p className="mt-1.5 text-[11px] text-[#71717A] dark:text-[#A1A1AA]">
                  Models are discovered from your API key. Click Test connection to verify generation access.
                </p>
              </div>

              <div>
                <label
                  htmlFor="gemini-api-key"
                  className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Gemini API key
                </label>
                <div className="mt-1.5 flex items-center gap-2">
                  <div className="relative flex-1">
                    <input
                      id="gemini-api-key"
                      type={showApiKey ? "text" : "password"}
                      value={apiKeyInput}
                      onChange={(e) => {
                        setApiKeyInput(e.target.value);
                        setLocalStatus(null);
                        setApiFeedback(null);
                      }}
                      placeholder={
                        apiSettings?.has_api_key
                          ? `Enter new key to replace ${apiSettings.masked_api_key}`
                          : "Enter your Gemini API key"
                      }
                      className="w-full rounded-full border border-[#E4E4E7] bg-white px-4 py-2.5 text-sm text-[#18181B] placeholder-[#71717A] focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowApiKey((prev) => !prev)}
                    aria-label={showApiKey ? "Hide API key" : "Show API key"}
                    className="flex h-10 w-11 items-center justify-center rounded-full border border-[#E4E4E7] text-[#71717A] transition hover:bg-[#F8F9FA] dark:border-[#3F3F46] dark:text-[#A1A1AA] dark:hover:bg-[#27272A]"
                  >
                    {showApiKey ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
                <p className="mt-2 text-xs text-[#71717A] dark:text-[#A1A1AA]">
                  Get your key from{" "}
                  <a
                    href="https://aistudio.google.com/apikey"
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-0.5 underline hover:text-[#6366F1] dark:hover:text-[#818CF8]"
                  >
                    <span>Google AI Studio</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  .
                </p>
              </div>

              {apiFeedback && (
                <div
                  className={`flex items-center gap-2 rounded-xl border px-3.5 py-2.5 text-xs ${
                    apiFeedback.type === "success"
                      ? "border-[#16A34A]/30 bg-[#16A34A]/10 text-[#16A34A]"
                      : "border-[#DC2626]/30 bg-[#DC2626]/10 text-[#DC2626]"
                  }`}
                >
                  {apiFeedback.type === "success" && (
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                  )}
                  <span>{apiFeedback.text}</span>
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={handleTestConnection}
                  disabled={testingConn || savingApi}
                  className="flex items-center justify-center gap-2 rounded-xl border border-[#E4E4E7] bg-white px-4 py-2.5 text-sm font-medium text-[#18181B] transition hover:bg-[#F8F9FA] disabled:opacity-60 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:hover:bg-[#27272A]"
                >
                  {testingConn && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>Test connection</span>
                </button>
                <button
                  type="button"
                  onClick={handleSaveAndApplyApi}
                  disabled={savingApi || testingConn}
                  className="flex items-center justify-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#4F46E5] disabled:opacity-60"
                >
                  {savingApi && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>Save &amp; Apply</span>
                </button>
              </div>

              <div className="rounded-xl border border-[#E4E4E7] bg-[#F8F9FA] p-4 dark:border-[#3F3F46] dark:bg-[#18181B]">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#18181B] dark:text-[#FAFAFA]">
                  <ShieldCheck className="h-4 w-4 text-[#16A34A]" />
                  <span>Secure API key storage</span>
                </div>
                <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
                  Your key will be encrypted on the backend and will never be publicly displayed.
                </p>
              </div>
            </div>
          )}

          {activeTab === "account" && (
            <div className="space-y-5">
              <div className="flex items-center gap-4">
                {avatarUrl ? (
                  <img
                    src={avatarUrl}
                    alt={fullNameInput || "User"}
                    className="h-14 w-14 rounded-full object-cover"
                  />
                ) : (
                  <div className="flex h-14 w-14 items-center justify-center rounded-full border border-[#E4E4E7] bg-[#F8F9FA] text-[#18181B] dark:border-[#3F3F46] dark:bg-[#27272A] dark:text-[#FAFAFA]">
                    <UserIcon className="h-6 w-6" />
                  </div>
                )}
                <div>
                  <div className="text-sm font-semibold text-[#18181B] dark:text-[#FAFAFA]">
                    {profile?.full_name || fullNameInput || "User"}
                  </div>
                  <div className="text-xs text-[#71717A] dark:text-[#A1A1AA]">
                    {profile?.email || user?.email}
                  </div>
                  <span className="mt-1.5 inline-block rounded-full bg-[#F4F4F5] px-2.5 py-0.5 text-[11px] font-medium capitalize text-[#71717A] dark:bg-[#27272A] dark:text-[#A1A1AA]">
                    Signed in via {authProvider}
                  </span>
                </div>
              </div>

              <div>
                <label
                  htmlFor="account-full-name"
                  className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Display name
                </label>
                <div className="mt-1.5 flex gap-2">
                  <input
                    id="account-full-name"
                    type="text"
                    value={fullNameInput}
                    onChange={(e) => setFullNameInput(e.target.value)}
                    className="flex-1 rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2 text-sm text-[#18181B] focus:border-[#6366F1] focus:outline-none dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA]"
                  />
                  <button
                    type="button"
                    onClick={handleSaveAccount}
                    disabled={savingAccount || !fullNameInput.trim()}
                    className="rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-medium text-white hover:bg-[#4F46E5] disabled:opacity-60"
                  >
                    {savingAccount ? "Saving..." : "Update"}
                  </button>
                </div>
                {accountStatus && (
                  <p className="mt-1.5 text-xs text-[#16A34A]">{accountStatus}</p>
                )}
              </div>

              <div className="border-t border-[#E4E4E7] pt-4 dark:border-[#3F3F46]">
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    signOut();
                  }}
                  className="inline-flex items-center gap-2 rounded-xl border border-[#DC2626]/30 px-4 py-2 text-xs font-medium text-[#DC2626] transition hover:bg-[#DC2626]/10"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Sign out</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
