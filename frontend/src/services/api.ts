
import { supabase } from "./supabase";
import type {
  ApiErrorPayload,
  ApiSettings,
  ChatSession,
  DiscoverModelsResult,
  Message,
  SendMessageResult,
  TestApiKeyResult,
  UserProfile,
} from "../types";

const API_BASE_URL = (
  (import.meta.env.VITE_API_URL as string | undefined) || "http://localhost:8000"
).replace(/\/+$/, "");

export class ApiRequestError extends Error {
  status: number;
  payload: ApiErrorPayload;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.name = "ApiRequestError";
    this.status = status;
    this.payload = payload;
  }
}

async function getAccessToken(): Promise<string | null> {
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

const REQUEST_TIMEOUT_MS = 155_000;

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: options.signal ?? controller.signal,
    });
  } catch (err) {
    window.clearTimeout(timeoutId);
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiRequestError(504, {
        code: "GEMINI_TIMEOUT",
        message: "The request timed out before receiving a response. Please try again.",
        retryable: true,
        action: "retry",
      });
    }
    throw new ApiRequestError(0, {
      code: "NETWORK_ERROR",
      message:
        "Unable to reach the Aivaan backend server. If the server is waking up from sleep, please wait a few seconds and retry.",
      retryable: true,
      action: "retry",
    });
  }
  window.clearTimeout(timeoutId);

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    // Non-JSON response
  }

  if (!response.ok) {
    const errObj =
      data && typeof data === "object" && "error" in data
        ? (data as { error: ApiErrorPayload }).error
        : null;

    throw new ApiRequestError(
      response.status,
      errObj || {
        code: response.status === 401 ? "UNAUTHORIZED" : "REQUEST_FAILED",
        message: `Request failed with status ${response.status}.`,
        retryable: response.status >= 500,
        action: response.status === 401 ? "login" : "retry",
      }
    );
  }

  return data as T;
}

export const api = {
  getProfile: () => request<UserProfile>("/api/profile"),

  updateProfile: (updates: Partial<Pick<UserProfile, "full_name" | "theme" | "preferred_language" | "chat_history_enabled">>) =>
    request<UserProfile>("/api/profile", {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),

  getSettings: () => request<ApiSettings>("/api/settings"),

  testApiKey: (apiKey?: string, model?: string) =>
    request<TestApiKeyResult>("/api/settings/test", {
      method: "POST",
      body: JSON.stringify({
        ...(apiKey ? { api_key: apiKey } : {}),
        ...(model ? { model } : {}),
      }),
    }),

  saveApiSettings: (apiKey: string, selectedModel?: string) =>
    request<ApiSettings>("/api/settings/api-key", {
      method: "PUT",
      body: JSON.stringify({
        api_key: apiKey,
        ...(selectedModel ? { selected_model: selectedModel } : {}),
      }),
    }),

  updateSelectedModel: (selectedModel: string) =>
    request<ApiSettings>("/api/settings/model", {
      method: "PATCH",
      body: JSON.stringify({ selected_model: selectedModel }),
    }),

  discoverModels: (apiKey?: string, forceRefresh = false) =>
    request<DiscoverModelsResult>("/api/settings/models/discover", {
      method: "POST",
      body: JSON.stringify({
        ...(apiKey ? { api_key: apiKey } : {}),
        force_refresh: forceRefresh,
      }),
    }),

  deleteApiKey: () =>
    request<ApiSettings>("/api/settings/api-key", {
      method: "DELETE",
    }),

  listChats: () => request<ChatSession[]>("/api/chats"),

  createChat: (title = "New chat") =>
    request<ChatSession>("/api/chats", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),

  renameChat: (chatId: string, title: string) =>
    request<ChatSession>(`/api/chats/${chatId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),

  deleteChat: (chatId: string) =>
    request<void>(`/api/chats/${chatId}`, {
      method: "DELETE",
    }),

  listMessages: (chatId: string) =>
    request<Message[]>(`/api/chats/${chatId}/messages`),

  sendMessage: (
    chatId: string,
    payload: {
      content: string;
      model?: string;
      allow_fallback?: boolean;
      fallback_model?: string;
      reuse_user_message_id?: string;
      context_messages?: Array<{ role: "user" | "assistant"; content: string }>;
    }
  ) =>
    request<SendMessageResult>(`/api/chats/${chatId}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  sendMessageStream: async (
    chatId: string,
    payload: {
      content: string;
      model?: string;
      allow_fallback?: boolean;
      fallback_model?: string;
      reuse_user_message_id?: string;
      context_messages?: Array<{ role: "user" | "assistant"; content: string }>;
    },
    handlers: {
      onMeta?: (data: { user_message: Message; chat_title?: string | null }) => void;
      onChunk: (text: string) => void;
      onDone: (assistantMessage: Message) => void;
      onError: (error: ApiErrorPayload, assistantMessage?: Message) => void;
    }
  ): Promise<void> => {
    const token = await getAccessToken();
    const headers = new Headers({ "Content-Type": "application/json" });
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

    let response: Response;
    try {
      response = await fetch(`${API_BASE_URL}/api/chats/${chatId}/messages/stream`, {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
    } catch (err) {
      window.clearTimeout(timeoutId);
      if (err instanceof DOMException && err.name === "AbortError") {
        throw new ApiRequestError(504, {
          code: "GEMINI_TIMEOUT",
          message: "The streaming request timed out. Please try again.",
          retryable: true,
          action: "retry",
        });
      }
      throw new ApiRequestError(0, {
        code: "NETWORK_ERROR",
        message:
          "Unable to reach the Aivaan backend server. If the server is waking up from sleep, please wait a few seconds and retry.",
        retryable: true,
        action: "retry",
      });
    }
    window.clearTimeout(timeoutId);

    if (!response.ok || !response.body) {
      let data: unknown = null;
      try {
        data = await response.json();
      } catch {
        // ignore
      }
      const errObj =
        data && typeof data === "object" && "error" in data
          ? (data as { error: ApiErrorPayload }).error
          : null;
      throw new ApiRequestError(
        response.status,
        errObj || {
          code: response.status === 401 ? "UNAUTHORIZED" : "REQUEST_FAILED",
          message: `Request failed with status ${response.status}.`,
          retryable: response.status >= 500,
          action: response.status === 401 ? "login" : "retry",
        }
      );
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    const processEventBlock = (block: string) => {
      const lines = block.split(/\r?\n/);
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) return;
      const parsed = JSON.parse(dataLines.join("\n"));

      if (eventName === "meta" && handlers.onMeta) {
        handlers.onMeta(parsed);
      } else if (eventName === "chunk") {
        handlers.onChunk(parsed.text || "");
      } else if (eventName === "done") {
        handlers.onDone(parsed.assistant_message);
      } else if (eventName === "error") {
        handlers.onError(parsed.error, parsed.assistant_message);
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() || "";
      for (const part of parts) {
        if (part.trim()) {
          processEventBlock(part);
        }
      }
    }
    if (buffer.trim()) {
      processEventBlock(buffer);
    }
  },

  retryMessage: (
    chatId: string,
    messageId: string,
    payload?: { model?: string; allow_fallback?: boolean; fallback_model?: string }
  ) =>
    request<Message>(`/api/chats/${chatId}/messages/${messageId}/retry`, {
      method: "POST",
      ...(payload ? { body: JSON.stringify(payload) } : {}),
    }),

  regenerateMessage: (
    chatId: string,
    messageId: string,
    payload?: { model?: string; allow_fallback?: boolean; fallback_model?: string }
  ) =>
    request<Message>(`/api/chats/${chatId}/messages/${messageId}/regenerate`, {
      method: "POST",
      ...(payload ? { body: JSON.stringify(payload) } : {}),
    }),
};
