const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export type Language = "en" | "ur";
export type Units = "metric" | "imperial" | "local";

export interface Account {
  access_token: string;
  token_type: "Bearer";
  expires_in: number;
  user: {
    id: string;
    email: string;
    display_name: string | null;
    preferred_language: Language;
    preferred_units: Units;
  };
  tenant: {
    id: string;
    name: string;
    role: "owner" | "admin" | "member";
  };
}

export interface Farm {
  id: string;
  name: string;
  location_label: string | null;
  latitude: number | null;
  longitude: number | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string | null;
  summary: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  input_type: string;
  language: Language | null;
  created_at: string;
}

export interface MemoryFile {
  target: "user" | "memory";
  content: string;
  characters_used: number;
  character_limit: number;
  warnings: string[];
}

export interface MemoryFiles {
  user: MemoryFile;
  workspace: MemoryFile;
}

interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  tenant_name: string;
  preferred_language: Language;
  preferred_units: Units;
}

interface LoginPayload {
  email: string;
  password: string;
}

let activeAccessToken: string | null = null;

function setAccessToken(token: string | null) {
  activeAccessToken = token;
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((item: { msg?: string }) => item.msg).join(" ");
    } catch {
      // Keep a readable status-based fallback when the response has no JSON body.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

async function postAuth<T>(path: string, payload?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE}/api/v1/auth/${path}`, {
    method: "POST",
    credentials: "include",
    headers: payload ? { "Content-Type": "application/json" } : undefined,
    body: payload ? JSON.stringify(payload) : undefined,
  });
  return parseResponse<T>(response);
}

export async function login(payload: LoginPayload): Promise<Account> {
  const account = await postAuth<Account>("login", payload);
  setAccessToken(account.access_token);
  return account;
}

export async function register(payload: RegisterPayload): Promise<Account> {
  const account = await postAuth<Account>("register", payload);
  setAccessToken(account.access_token);
  return account;
}

export async function refreshSession(): Promise<Account> {
  const account = await postAuth<Account>("refresh");
  setAccessToken(account.access_token);
  return account;
}

export async function logout(): Promise<void> {
  try {
    await postAuth<void>("logout");
  } finally {
    setAccessToken(null);
  }
}

async function apiRequest<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (activeAccessToken) headers.set("Authorization", `Bearer ${activeAccessToken}`);

  let response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (response.status === 401 && retry) {
    try {
      const session = await refreshSession();
      headers.set("Authorization", `Bearer ${session.access_token}`);
      response = await fetch(`${API_BASE}${path}`, {
        ...init,
        headers,
        credentials: "include",
      });
    } catch {
      setAccessToken(null);
    }
  }
  return parseResponse<T>(response);
}

export function getFarms(): Promise<Farm[]> {
  return apiRequest<Farm[]>("/api/v1/farms");
}

export function createFarm(payload: { name: string; location_label: string | null }): Promise<Farm> {
  return apiRequest<Farm>("/api/v1/farms", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getConversations(): Promise<Conversation[]> {
  return apiRequest<Conversation[]>("/api/v1/conversations");
}

export function createConversation(title?: string): Promise<Conversation> {
  return apiRequest<Conversation>("/api/v1/conversations", {
    method: "POST",
    body: JSON.stringify({ title: title || null }),
  });
}

export function getConversationMessages(conversationId: string): Promise<ChatMessage[]> {
  return apiRequest<ChatMessage[]>(`/api/v1/conversations/${conversationId}/messages`);
}

export function sendConversationMessage(
  conversationId: string,
  content: string,
  language: Language,
): Promise<{ conversation: Conversation; user_message: ChatMessage; assistant_message: ChatMessage; memory_review_scheduled: boolean }> {
  return apiRequest(`/api/v1/conversations/${conversationId}/messages`, {
    method: "POST",
    body: JSON.stringify({ content, language }),
  });
}

export function getMemoryFiles(): Promise<MemoryFiles> {
  return apiRequest<MemoryFiles>("/api/v1/memory");
}

export function clearMemoryFile(target: "user" | "memory"): Promise<MemoryFile> {
  return apiRequest<MemoryFile>(`/api/v1/memory/${target}`, { method: "DELETE" });
}
