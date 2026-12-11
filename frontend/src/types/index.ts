export type ThemeMode = "light" | "dark" | "system";

export interface UserProfile {
  id: string;
  full_name: string;
  email: string | null;
  avatar_url: string | null;
  auth_provider: string | null;
  theme: ThemeMode;
  preferred_language: string;
  chat_history_enabled: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface ModelInfo {
  id: string;
  display_name: string;
  description?: string | null;
  input_token_limit?: number | null;
  output_token_limit?: number | null;
}

export interface DiscoverModelsResult {
  models: ModelInfo[];
  default_model?: string | null;
}

export interface ApiSettings {
  provider: "google_gemini";
  has_api_key: boolean;
  masked_api_key: string | null;
  configured_model: string;
  selected_model?: string | null;
  available_models?: string[];
  models?: ModelInfo[];
  discovery_error?: string | null;
  connection_status: "not_configured" | "saved_unverified" | "verified";
  updated_at: string | null;
}

export interface TestApiKeyResult {
  valid: boolean;
  status: "verified";
  message: string;
  model: string;
}

export interface ChatSession {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  model: string | null;
  status: "completed" | "error" | "pending";
  created_at: string;
  errorMeta?: ApiErrorPayload;
}

export interface SendMessageResult {
  user_message: Message;
  assistant_message: Message;
  chat_title?: string | null;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  detail?: string | null;
  retryable?: boolean;
  fallback_model?: string | null;
  action?:
    | "configure_api_key"
    | "update_api_key"
    | "change_model"
    | "retry"
    | "login"
    | null;
}
