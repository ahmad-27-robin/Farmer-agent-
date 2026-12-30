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
  sources: WebCitation[];
  attachments: ImageAttachment[];
  image_diagnoses: ImageDiagnosis[];
}

export interface ImageAttachment {
  id: string;
  filename: string;
  content_type: string;
}

export interface VisionCandidate {
  label: string;
  score: number;
}

export interface ImageDiagnosis {
  id: string;
  document_id: string;
  status: "screened" | "uncertain_crop" | "uncertain_condition" | "unsupported_crop" | "failed";
  crop_label: string | null;
  crop_confidence: number | null;
  crop_candidates: VisionCandidate[];
  condition_candidates: VisionCandidate[];
  message: string | null;
  model_repository: string;
  model_revision: string;
  crop_model_used: string | null;
  crop_detector: string | null;
  inference_ms: number | null;
}

export interface WebCitation {
  citation_id: string;
  title: string;
  url: string | null;
  excerpt: string;
  retrieved_at: string | null;
  published_date: string | null;
  provider: string | null;
  source_type: "web" | "document" | "weather" | "farm_record";
  document_id: string | null;
  page_number: number | null;
}

export interface WebSearchCandidate {
  title: string;
  url: string;
  description: string;
  position: number;
  published_date?: string | null;
}

export type ResearchEvent =
  | { type: "document_search_started"; query: string }
  | { type: "search_started"; query: string }
  | { type: "search_results"; query: string; results: WebSearchCandidate[] }
  | { type: "source_reading"; url: string; title: string }
  | { type: "source_context"; source: WebCitation }
  | { type: "source_failed"; url: string; message: string }
  | { type: "tool_error"; tool: string; message: string }
  | { type: "vision_started"; attachment_id: string; filename: string }
  | { type: "vision_error"; attachment_id: string; message: string }
  | {
      type: "vision_result";
      diagnosis: Omit<ImageDiagnosis, "id" | "document_id"> & { attachment_id: string; filename: string };
    }
  | { type: "final"; turn: ChatTurn }
  | { type: "error"; status_code: number; message: string };

export interface ChatTurn {
  conversation: Conversation;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  memory_review_scheduled: boolean;
}

export interface VoiceSession {
  session_id: string;
  sdp: string;
}

export interface VoiceImageAttachment extends ImageAttachment {
  attachment_number: number;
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

export interface FarmerDocument {
  id: string;
  filename: string;
  scope: "conversation" | "library";
  content_type: string;
  size_bytes: number;
  processing_status: "uploaded" | "processing" | "ready" | "failed";
  processing_error: string | null;
  created_at: string;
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
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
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

export function createVoiceSession(conversationId: string, sdp: string): Promise<VoiceSession> {
  return apiRequest<VoiceSession>(`/api/v1/conversations/${conversationId}/voice/session`, {
    method: "POST",
    body: JSON.stringify({ sdp }),
  });
}

export function endVoiceSession(conversationId: string, sessionId: string): Promise<void> {
  return apiRequest<void>(
    `/api/v1/conversations/${conversationId}/voice/session/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
  );
}

export function uploadVoiceImage(
  conversationId: string,
  sessionId: string,
  file: File,
): Promise<VoiceImageAttachment> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<VoiceImageAttachment>(
    `/api/v1/conversations/${conversationId}/voice/session/${encodeURIComponent(sessionId)}/images`,
    { method: "POST", body: form },
  );
}

export function removeVoiceImage(
  conversationId: string,
  sessionId: string,
  imageId: string,
): Promise<void> {
  return apiRequest<void>(
    `/api/v1/conversations/${conversationId}/voice/session/${encodeURIComponent(sessionId)}/images/${imageId}`,
    { method: "DELETE" },
  );
}

export async function sendConversationMessage(
  conversationId: string,
  content: string,
  language: Language,
  attachmentIds: string[],
  onEvent: (event: ResearchEvent) => void,
): Promise<ChatTurn> {
  const path = `/api/v1/conversations/${conversationId}/messages/stream`;
  const body = JSON.stringify({ content, language, attachment_ids: attachmentIds });

  async function startStream(): Promise<Response> {
    const headers = new Headers({ "Content-Type": "application/json" });
    if (activeAccessToken) headers.set("Authorization", `Bearer ${activeAccessToken}`);
    return fetch(`${API_BASE}${path}`, {
      method: "POST",
      body,
      headers,
      credentials: "include",
    });
  }

  let response = await startStream();
  if (response.status === 401) {
    const session = await refreshSession();
    setAccessToken(session.access_token);
    response = await startStream();
  }
  if (!response.ok) return parseResponse<ChatTurn>(response);
  if (!response.body) throw new Error("The chat stream was not available. Please try again.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalTurn: ChatTurn | null = null;

  function processBlock(block: string) {
    const data = block.split("\n").filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trim()).join("\n");
    if (!data) return;
    const event = JSON.parse(data) as ResearchEvent;
    if (event.type === "final") finalTurn = event.turn;
    if (event.type === "error") throw new Error(event.message);
    onEvent(event);
  }

  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done }).replaceAll("\r\n", "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        processBlock(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
      }
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }
  if (!finalTurn) throw new Error("The chat ended before the assistant finished its reply.");
  return finalTurn;
}

export function uploadConversationImage(conversationId: string, file: File): Promise<ImageAttachment> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<ImageAttachment>(`/api/v1/conversations/${conversationId}/images`, {
    method: "POST",
    body: form,
  });
}

export function getMemoryFiles(): Promise<MemoryFiles> {
  return apiRequest<MemoryFiles>("/api/v1/memory");
}

export function clearMemoryFile(target: "user" | "memory"): Promise<MemoryFile> {
  return apiRequest<MemoryFile>(`/api/v1/memory/${target}`, { method: "DELETE" });
}

export function getDocuments(): Promise<FarmerDocument[]> {
  return apiRequest<FarmerDocument[]>("/api/v1/documents");
}

export function uploadDocument(file: File): Promise<FarmerDocument> {
  const form = new FormData();
  form.append("file", file);
  form.append("scope", "library");
  return apiRequest<FarmerDocument>("/api/v1/documents", {
    method: "POST",
    body: form,
  });
}

export function deleteDocument(documentId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/documents/${documentId}`, { method: "DELETE" });
}

export function retryDocument(documentId: string): Promise<FarmerDocument> {
  return apiRequest<FarmerDocument>(`/api/v1/documents/${documentId}/retry`, { method: "POST" });
}

export async function downloadDocumentFile(documentId: string): Promise<Blob> {
  const path = `/api/v1/documents/${documentId}/file`;
  const request = () => {
    const headers = new Headers();
    if (activeAccessToken) headers.set("Authorization", `Bearer ${activeAccessToken}`);
    return fetch(`${API_BASE}${path}`, { headers, credentials: "include" });
  };
  let response = await request();
  if (response.status === 401) {
    const session = await refreshSession();
    setAccessToken(session.access_token);
    response = await request();
  }
  if (!response.ok) return parseResponse<Blob>(response);
  return response.blob();
}
