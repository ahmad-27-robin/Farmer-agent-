import { ChangeEvent, FormEvent, KeyboardEvent, ReactNode, useEffect, useRef, useState } from "react";
import {
  Account,
  ChatMessage,
  Conversation,
  FarmerDocument,
  ImageAttachment,
  ImageDiagnosis,
  Language,
  MemoryFiles,
  ResearchEvent,
  VoiceImageAttachment,
  WebCitation,
  WebSearchCandidate,
  clearMemoryFile,
  createConversation,
  createVoiceSession,
  deleteDocument,
  downloadDocumentFile,
  getDocuments,
  getConversationMessages,
  getConversations,
  getMemoryFiles,
  endVoiceSession,
  removeVoiceImage as removeVoiceImageRequest,
  login,
  logout,
  refreshSession,
  register,
  retryDocument,
  sendConversationMessage,
  uploadConversationImage,
  uploadVoiceImage,
  uploadDocument,
} from "./api/client";

const copy = {
  en: {
    eyebrow: "YOUR FARMING COMPANION",
    heading: "A little help for every growing season.",
    description: "Sign in to keep your farm conversations together.",
    login: "Sign in",
    register: "Create account",
    name: "Your name",
    email: "Email address",
    password: "Password (at least 12 characters)",
    confirmPassword: "Confirm password",
    tenant: "Farm workspace name",
    language: "Your language",
    units: "Measurement units",
    create: "Create my account",
    enter: "Sign in",
    switchToLogin: "Already have an account? Sign in",
    switchToRegister: "New here? Create an account",
    loading: "Checking your account…",
    welcome: "Welcome",
    signOut: "Sign out",
    error: "Something went wrong. Please try again.",
    english: "English",
    urdu: "Urdu",
    local: "Local units",
    metric: "Metric",
    imperial: "Imperial",
    newChat: "New conversation",
    chat: "Chat",
    memory: "Memory",
    documents: "My documents",
    memoryTitle: "What I’ll remember",
    userMemory: "About you",
    workspaceMemory: "Farm and workspace context",
    memoryEmpty: "Nothing saved here yet. You can ask me to remember something during a chat.",
    clear: "Clear",
    clearConfirm: "Clear this memory file? This cannot be undone.",
    chatWelcome: "What would you like help with on your farm?",
    chatHint: "Ask about your farm, share a document, or tell me what you’d like me to remember.",
    placeholder: "Write your message…",
    send: "Send",
    thinking: "Thinking…",
    noConversations: "Your conversations will appear here.",
    memoryWarning: "Some saved text was hidden because it did not pass the memory safety check.",
    characters: "characters",
    searching: "Searching the web",
    candidatesFound: "Candidate pages found",
    readingSource: "Reading this source",
    contextReady: "Page context ready",
    sourceFailed: "Could not read this page",
    searchFailed: "Web research could not complete",
    sources: "Sources",
    searchCandidates: "Search results",
    openSource: "Open source",
    checked: "Checked",
    uploadDocument: "Add a document",
    uploading: "Uploading document…",
    emptyDocuments: "Save a document here to use it in any conversation.",
    documentLibrary: "Your private document library",
    statusUploaded: "Queued",
    statusProcessing: "Processing text…",
    statusReady: "Ready in chats",
    statusFailed: "Could not process",
    retry: "Retry processing",
    removeDocument: "Remove",
    removeDocumentConfirm: "Remove this document from your library?",
    page: "page",
    downloadOriginal: "Open original document",
    documentSearch: "Searching your saved documents",
    documentEmpty: "No relevant passages found in your documents.",
    attachPhoto: "Add leaf photo",
    attachDocument: "Add document",
    photoButton: "Photo",
    documentButton: "Docs",
    uploadingPhoto: "Uploading photo…",
    removePhoto: "Remove photo",
    photoLimit: "Attach up to three JPEG, PNG, or WebP photos (10 MB each).",
    identifyCrop: "Identifying crop and screening leaf…",
    screeningComplete: "Leaf screening returned",
    cropEstimate: "Crop estimate",
    cropCandidates: "Crop candidates",
    conditionCandidates: "Condition candidates",
    modelScore: "Model score (not calibrated certainty)",
    screeningStatus: "Screening status",
    modelDetails: "Model details",
    diagnosisUncertain: "Treat this as a screening estimate, not a confirmed diagnosis.",
    talk: "Talk",
    voiceConnecting: "Connecting securely…",
    voiceListening: "Listening",
    voiceThinking: "Checking with your farming assistant…",
    voiceSpeaking: "Speaking",
    voiceClosing: "Ending voice session…",
    voiceError: "Voice chat could not start. Check your microphone and connection, then try again.",
    voicePermission: "Allow microphone access to start voice chat.",
    voiceSecureContext: "Microphone access needs HTTPS or localhost. Open the app securely and try again.",
    muteMicrophone: "Mute microphone",
    unmuteMicrophone: "Unmute microphone",
    endVoice: "End voice chat",
    caller: "You",
    assistant: "Assistant",
    retryVoice: "Try again",
    closeVoice: "Close",
    voicePrivacy: "Questions sent to the assistant are saved as chat text. This app does not store raw microphone audio.",
    voiceAddPhoto: "Add photo",
    voiceUploadingPhoto: "Adding photo…",
    voiceRemovePhoto: "Remove photo",
    voicePhotoHint: "The photo stays private and is checked by the app's leaf-screening service.",
    voicePhotoLimit: "Up to three JPEG, PNG, or WebP photos, 10 MB each.",
  },
  ur: {
    eyebrow: "آپ کا زرعی معاون",
    heading: "ہر فصل کے موسم میں تھوڑی مدد۔",
    description: "اپنی زرعی گفتگو محفوظ رکھنے کے لیے سائن اِن کریں۔",
    login: "سائن اِن",
    register: "اکاؤنٹ بنائیں",
    name: "آپ کا نام",
    email: "ای میل پتہ",
    password: "پاس ورڈ (کم از کم 12 حروف)",
    confirmPassword: "پاس ورڈ دوبارہ درج کریں",
    tenant: "فارم ورک اسپیس کا نام",
    language: "آپ کی زبان",
    units: "پیمائش کی اکائیاں",
    create: "میرا اکاؤنٹ بنائیں",
    enter: "سائن اِن",
    switchToLogin: "اکاؤنٹ ہے؟ سائن اِن کریں",
    switchToRegister: "نئے ہیں؟ اکاؤنٹ بنائیں",
    loading: "آپ کا اکاؤنٹ دیکھا جا رہا ہے…",
    welcome: "خوش آمدید",
    signOut: "سائن آؤٹ",
    error: "کچھ غلط ہو گیا۔ دوبارہ کوشش کریں۔",
    english: "انگریزی",
    urdu: "اردو",
    local: "مقامی اکائیاں",
    metric: "میٹرک",
    imperial: "امپیریل",
    newChat: "نئی گفتگو",
    chat: "گفتگو",
    memory: "یادداشت",
    documents: "میرے دستاویزات",
    memoryTitle: "میں کیا یاد رکھوں گا",
    userMemory: "آپ کے بارے میں",
    workspaceMemory: "فارم اور ورک اسپیس کا سیاق",
    memoryEmpty: "ابھی کچھ محفوظ نہیں۔ گفتگو میں کہیں کہ کیا یاد رکھنا ہے۔",
    clear: "صاف کریں",
    clearConfirm: "یہ یادداشت صاف کر دیں؟ یہ واپس نہیں آئے گی۔",
    chatWelcome: "اپنے فارم کے بارے میں کس چیز میں مدد چاہیے؟",
    chatHint: "فارم کے بارے میں پوچھیں یا گفتگو میں بتائیں کہ کیا یاد رکھنا ہے۔",
    placeholder: "اپنا پیغام لکھیں…",
    send: "بھیجیں",
    thinking: "سوچ رہا ہوں…",
    noConversations: "آپ کی گفتگو یہاں نظر آئے گی۔",
    memoryWarning: "حفاظتی جانچ کی وجہ سے کچھ محفوظ متن چھپا دیا گیا ہے۔",
    characters: "حروف",
    searching: "ویب پر تلاش جاری ہے",
    candidatesFound: "ممکنہ صفحات مل گئے",
    readingSource: "یہ ماخذ پڑھا جا رہا ہے",
    contextReady: "صفحے کا سیاق تیار ہے",
    sourceFailed: "یہ صفحہ نہیں پڑھا جا سکا",
    searchFailed: "ویب تحقیق مکمل نہیں ہو سکی",
    sources: "ذرائع",
    searchCandidates: "تلاش کے نتائج",
    openSource: "ماخذ کھولیں",
    checked: "تصدیق کا وقت",
    uploadDocument: "دستاویز شامل کریں",
    uploading: "دستاویز اپ لوڈ ہو رہی ہے…",
    emptyDocuments: "یہاں دستاویز محفوظ کریں تاکہ اسے ہر گفتگو میں استعمال کیا جا سکے۔",
    documentLibrary: "آپ کی نجی دستاویز لائبریری",
    statusUploaded: "قطار میں ہے",
    statusProcessing: "متن پڑھا جا رہا ہے…",
    statusReady: "گفتگو کے لیے تیار",
    statusFailed: "پروسیس نہیں ہو سکی",
    retry: "دوبارہ کوشش کریں",
    removeDocument: "ہٹائیں",
    removeDocumentConfirm: "اس دستاویز کو لائبریری سے ہٹا دیں؟",
    page: "صفحہ",
    downloadOriginal: "اصل دستاویز کھولیں",
    documentSearch: "آپ کی محفوظ دستاویزات تلاش ہو رہی ہیں",
    documentEmpty: "دستاویزات میں متعلقہ متن نہیں ملا۔",
    attachPhoto: "پتے کی تصویر شامل کریں",
    attachDocument: "دستاویز شامل کریں",
    photoButton: "تصویر",
    documentButton: "دستاویز",
    uploadingPhoto: "تصویر اپ لوڈ ہو رہی ہے…",
    removePhoto: "تصویر ہٹائیں",
    photoLimit: "تین JPEG، PNG یا WebP تصاویر شامل کریں (ہر ایک زیادہ سے زیادہ 10 MB)۔",
    identifyCrop: "فصل کی شناخت اور پتے کی جانچ جاری ہے…",
    screeningComplete: "پتے کی جانچ مکمل ہوئی",
    cropEstimate: "فصل کا اندازہ",
    cropCandidates: "ممکنہ فصلیں",
    conditionCandidates: "ممکنہ حالتیں",
    modelScore: "ماڈل اسکور (تصدیق شدہ یقین نہیں)",
    screeningStatus: "جانچ کی کیفیت",
    modelDetails: "ماڈل کی تفصیل",
    diagnosisUncertain: "اسے ابتدائی جانچ سمجھیں، تصدیق شدہ تشخیص نہیں۔",
    talk: "بات کریں",
    voiceConnecting: "محفوظ رابطہ قائم ہو رہا ہے…",
    voiceListening: "سن رہا ہوں",
    voiceThinking: "آپ کے زرعی معاون سے پوچھ رہا ہوں…",
    voiceSpeaking: "جواب دے رہا ہوں",
    voiceClosing: "آواز کی گفتگو ختم ہو رہی ہے…",
    voiceError: "آواز کی گفتگو شروع نہیں ہو سکی۔ مائیکروفون اور رابطہ چیک کر کے دوبارہ کوشش کریں۔",
    voicePermission: "آواز کی گفتگو کے لیے مائیکروفون کی اجازت دیں۔",
    voiceSecureContext: "مائیکروفون کے لیے HTTPS یا localhost ضروری ہے۔ محفوظ پتے سے ایپ کھول کر دوبارہ کوشش کریں۔",
    muteMicrophone: "مائیکروفون بند کریں",
    unmuteMicrophone: "مائیکروفون چلائیں",
    endVoice: "آواز کی گفتگو ختم کریں",
    caller: "آپ",
    assistant: "معاون",
    retryVoice: "دوبارہ کوشش کریں",
    closeVoice: "بند کریں",
    voicePrivacy: "معاون کو بھیجے گئے سوالات گفتگو کے متن کے طور پر محفوظ ہوتے ہیں۔ ایپ مائیکروفون کی اصل آڈیو محفوظ نہیں کرتی۔",
    voiceAddPhoto: "تصویر شامل کریں",
    voiceUploadingPhoto: "تصویر شامل ہو رہی ہے…",
    voiceRemovePhoto: "تصویر ہٹائیں",
    voicePhotoHint: "تصویر نجی رہے گی اور ایپ کی پتے کی جانچ سروس میں جائے گی۔",
    voicePhotoLimit: "تین تک JPEG، PNG یا WebP تصاویر، ہر ایک 10 MB تک۔",
  },
} satisfies Record<Language, Record<string, string>>;

export default function App() {
  const [account, setAccount] = useState<Account | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [language, setLanguage] = useState<Language>("en");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    refreshSession()
      .then((session) => {
        if (!active) return;
        setAccessToken(session.access_token);
        setAccount(session);
        setLanguage(session.user.preferred_language);
      })
      .catch(() => {
        if (active) setAccount(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function handleAuthenticated(session: Account) {
    setError("");
    setAccessToken(session.access_token);
    setAccount(session);
    setLanguage(session.user.preferred_language);
  }

  async function handleLogout() {
    try {
      await logout();
    } finally {
      setAccessToken(null);
      setAccount(null);
    }
  }

  if (loading) {
    return <main className="loading-screen">{copy[language].loading}</main>;
  }

  if (!account || !accessToken) {
    return (
      <AuthScreen
        language={language}
        onLanguageChange={setLanguage}
        onAuthenticated={handleAuthenticated}
        error={error}
        onError={setError}
      />
    );
  }

  return (
    <ChatWorkspace
      account={account}
      language={language}
      onLanguageChange={setLanguage}
      onLogout={handleLogout}
    />
  );
}

function AuthScreen({
  language,
  onLanguageChange,
  onAuthenticated,
  error,
  onError,
}: {
  language: Language;
  onLanguageChange: (language: Language) => void;
  onAuthenticated: (session: Account) => Promise<void>;
  error: string;
  onError: (message: string) => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [busy, setBusy] = useState(false);
  const text = copy[language];

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    if (mode === "register" && data.get("password") !== data.get("confirm_password")) {
      onError(language === "ur" ? "پاس ورڈ ایک جیسے نہیں ہیں۔" : "The passwords do not match.");
      return;
    }
    setBusy(true);
    onError("");
    try {
      const session = mode === "login"
        ? await login({ email: String(data.get("email")), password: String(data.get("password")) })
        : await register({
            email: String(data.get("email")),
            password: String(data.get("password")),
            display_name: String(data.get("display_name")),
            tenant_name: String(data.get("tenant_name")),
            preferred_language: language,
            preferred_units: String(data.get("preferred_units")) as "metric" | "imperial" | "local",
          });
      await onAuthenticated(session);
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : text.error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-layout" dir={language === "ur" ? "rtl" : "ltr"}>
      <section className="auth-story">
        <div className="story-topline">
          <a className="brand" href="/" aria-label="Growmate"><span className="brand-mark">✳</span><span>Growmate</span></a>
          <LanguageSelect language={language} onChange={onLanguageChange} text={text} />
        </div>
        <div className="story-copy">
          <span className="sun-icon" aria-hidden="true">☼</span>
          <p className="eyebrow">{text.eyebrow}</p>
          <h1>{text.heading}</h1>
          <p className="story-description">{text.description}</p>
          <div className="field-lines" aria-hidden="true"><i /><i /><i /></div>
        </div>
        <p className="story-footnote">A calmer way to care for what you grow.</p>
      </section>
      <section className="auth-form-side">
        <div className="auth-card">
          <div className="auth-tabs" role="tablist" aria-label="Account">
            <button className={mode === "login" ? "active" : ""} type="button" onClick={() => { setMode("login"); onError(""); }}>{text.login}</button>
            <button className={mode === "register" ? "active" : ""} type="button" onClick={() => { setMode("register"); onError(""); }}>{text.register}</button>
          </div>
          <h2>{mode === "login" ? text.login : text.register}</h2>
          {error && <p className="error-banner" role="alert">{error}</p>}
          <form onSubmit={submit} className="form-stack">
            {mode === "register" && <TextInput name="display_name" label={text.name} required autoComplete="name" />}
            <TextInput name="email" label={text.email} type="email" required autoComplete="email" />
            <TextInput name="password" label={text.password} type="password" required minLength={mode === "register" ? 12 : 1} maxLength={128} autoComplete={mode === "login" ? "current-password" : "new-password"} />
            {mode === "register" && (
              <>
                <TextInput name="confirm_password" label={text.confirmPassword} type="password" required minLength={12} maxLength={128} autoComplete="new-password" />
                <TextInput name="tenant_name" label={text.tenant} required maxLength={160} />
                <label className="input-label">
                  <span>{text.units}</span>
                  <select name="preferred_units" defaultValue="local">
                    <option value="local">{text.local}</option>
                    <option value="metric">{text.metric}</option>
                    <option value="imperial">{text.imperial}</option>
                  </select>
                </label>
              </>
            )}
            <button className="primary-button" type="submit" disabled={busy}>{busy ? "…" : mode === "login" ? text.enter : text.create}</button>
          </form>
          <button className="switch-mode" type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); onError(""); }}>
            {mode === "login" ? text.switchToRegister : text.switchToLogin}
          </button>
          <p className="privacy-note">Your farm conversations stay in your private workspace.</p>
        </div>
      </section>
    </main>
  );
}

function ChatWorkspace({
  account,
  language,
  onLanguageChange,
  onLogout,
}: {
  account: Account;
  language: Language;
  onLanguageChange: (language: Language) => void;
  onLogout: () => Promise<void>;
}) {
  const text = copy[language];
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [tab, setTab] = useState<"chat" | "memory" | "documents">("chat");
  const [memory, setMemory] = useState<MemoryFiles | null>(null);
  const [documents, setDocuments] = useState<FarmerDocument[]>([]);
  const [draft, setDraft] = useState("");
  const [pendingImages, setPendingImages] = useState<PendingImage[]>([]);
  const [voiceState, setVoiceState] = useState<VoiceCallState>("idle");
  const [voicePanelOpen, setVoicePanelOpen] = useState(false);
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [voiceLevel, setVoiceLevel] = useState(0);
  const [voiceError, setVoiceError] = useState("");
  const [voiceCaptions, setVoiceCaptions] = useState<{ user: string; assistant: string }>({ user: "", assistant: "" });
  const [voiceImages, setVoiceImages] = useState<VoicePhoto[]>([]);
  const [uploadingVoiceImage, setUploadingVoiceImage] = useState(false);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [activeMemoryLoad, setActiveMemoryLoad] = useState(false);
  const [documentsLoading, setDocumentsLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadingPhotos, setUploadingPhotos] = useState(false);
  const [uploadNotice, setUploadNotice] = useState("");
  const [researchActivity, setResearchActivity] = useState<ResearchActivity[]>([]);
  const messageEnd = useRef<HTMLDivElement>(null);
  const documentInput = useRef<HTMLInputElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const voiceImageInput = useRef<HTMLInputElement>(null);
  const voiceConnection = useRef<VoiceConnection | null>(null);
  const voiceAttempt = useRef(0);

  useEffect(() => {
    let active = true;
    (async () => {
      const items = await getConversations();
      if (!active) return;
      if (items.length) {
        setConversations(items);
        setActiveId(items[0].id);
      } else {
        const created = await createConversation();
        if (!active) return;
        setConversations([created]);
        setActiveId(created.id);
      }
    })()
      .catch((cause) => setError(cause instanceof Error ? cause.message : text.error))
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [text.error]);

  useEffect(() => {
    if (!activeId || tab !== "chat") return;
    let active = true;
    setMessages([]);
    getConversationMessages(activeId)
      .then((items) => { if (active) setMessages(items); })
      .catch((cause) => { if (active) setError(cause instanceof Error ? cause.message : text.error); });
    return () => { active = false; };
  }, [activeId, tab, text.error]);

  useEffect(() => {
    if (tab !== "documents") return;
    let active = true;
    const loadDocuments = async () => {
      try {
        const items = await getDocuments();
        if (active) setDocuments(items);
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : text.error);
      } finally {
        if (active) setDocumentsLoading(false);
      }
    };
    setDocumentsLoading(true);
    void loadDocuments();
    const timer = window.setInterval(() => {
      void getDocuments().then((items) => { if (active) setDocuments(items); }).catch(() => undefined);
    }, 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [tab, text.error]);

  useEffect(() => {
    messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  useEffect(() => () => {
    voiceAttempt.current += 1;
    const connection = voiceConnection.current;
    if (!connection) return;
    connection.cancelled = true;
    if (connection.sessionId && activeId) {
      void endVoiceSession(activeId, connection.sessionId).catch(() => undefined);
    }
    releaseVoiceConnection(connection);
  }, [activeId]);

  async function startNewConversation() {
    setError("");
    try {
      await discardPendingImages();
      const created = await createConversation();
      setConversations((items) => [created, ...items]);
      setActiveId(created.id);
      setMessages([]);
      setTab("chat");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    }
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if ((!content && pendingImages.length === 0) || !activeId || sending || uploadingPhotos) return;
    setSending(true);
    setError("");
    setResearchActivity([]);
    setDraft("");
    try {
      const turn = await sendConversationMessage(
        activeId,
        content,
        language,
        pendingImages.map((image) => image.id),
        (event) => {
        setResearchActivity((items) => updateResearchActivity(items, event));
        },
      );
      setMessages((items) => [...items, turn.user_message, turn.assistant_message]);
      setConversations((items) => items.map((item) => item.id === activeId ? turn.conversation : item));
      pendingImages.forEach((image) => URL.revokeObjectURL(image.previewUrl));
      setPendingImages([]);
      setResearchActivity([]);
    } catch (cause) {
      setDraft(content);
      setError(cause instanceof Error ? cause.message : text.error);
    } finally {
      setSending(false);
    }
  }

  async function handleImageSelection(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files || []);
    event.currentTarget.value = "";
    if (!files.length || !activeId) return;
    const remaining = 3 - pendingImages.length;
    if (files.length > remaining) {
      setError(text.photoLimit);
      return;
    }
    const allowedExtensions = /\.(jpe?g|png|webp)$/i;
    for (const file of files) {
      if (!(file.type === "image/jpeg" || file.type === "image/png" || file.type === "image/webp" || (!file.type && allowedExtensions.test(file.name)))) {
        setError(text.photoLimit);
        return;
      }
      if (file.size <= 0 || file.size > 10_000_000) {
        setError(text.photoLimit);
        return;
      }
    }
    setUploadingPhotos(true);
    setError("");
    try {
      for (const file of files) {
        const attachment = await uploadConversationImage(activeId, file);
        setPendingImages((items) => [
          ...items,
          { ...attachment, previewUrl: URL.createObjectURL(file) },
        ]);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    } finally {
      setUploadingPhotos(false);
    }
  }

  async function removePendingImage(image: PendingImage) {
    setPendingImages((items) => items.filter((item) => item.id !== image.id));
    URL.revokeObjectURL(image.previewUrl);
    try {
      await deleteDocument(image.id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    }
  }

  async function discardPendingImages() {
    const images = pendingImages;
    setPendingImages([]);
    images.forEach((image) => URL.revokeObjectURL(image.previewUrl));
    await Promise.all(images.map((image) => deleteDocument(image.id).catch(() => undefined)));
  }

  function clearVoiceImages() {
    setVoiceImages((items) => {
      items.forEach((image) => URL.revokeObjectURL(image.previewUrl));
      return [];
    });
  }

  async function handleVoiceImageSelection(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files || []);
    event.currentTarget.value = "";
    const sessionId = voiceConnection.current?.sessionId;
    if (!files.length || !activeId || !sessionId) return;
    if (files.length > 3 - voiceImages.length) {
      setVoiceError(text.voicePhotoLimit);
      return;
    }
    const allowedExtensions = /\.(jpe?g|png|webp)$/i;
    for (const file of files) {
      if (!(file.type === "image/jpeg" || file.type === "image/png" || file.type === "image/webp" || (!file.type && allowedExtensions.test(file.name))) || file.size <= 0 || file.size > 10_000_000) {
        setVoiceError(text.voicePhotoLimit);
        return;
      }
    }
    setUploadingVoiceImage(true);
    setVoiceError("");
    try {
      for (const file of files) {
        const attachment = await uploadVoiceImage(activeId, sessionId, file);
        setVoiceImages((items) => [...items, { ...attachment, previewUrl: URL.createObjectURL(file) }]);
      }
    } catch (cause) {
      setVoiceError(cause instanceof Error ? cause.message : text.voiceError);
    } finally {
      setUploadingVoiceImage(false);
    }
  }

  async function removeVoiceImage(image: VoicePhoto) {
    const sessionId = voiceConnection.current?.sessionId;
    if (!activeId || !sessionId) return;
    try {
      await removeVoiceImageRequest(activeId, sessionId, image.id);
      URL.revokeObjectURL(image.previewUrl);
      setVoiceImages((items) => items
        .filter((item) => item.id !== image.id)
        .map((item, index) => ({ ...item, attachment_number: index + 1 })));
    } catch (cause) {
      setVoiceError(cause instanceof Error ? cause.message : text.voiceError);
    }
  }

  function releaseVoiceConnection(connection: VoiceConnection) {
    if (voiceConnection.current === connection) voiceConnection.current = null;
    if (connection.animationFrame) cancelAnimationFrame(connection.animationFrame);
    connection.microphone.getTracks().forEach((track) => track.stop());
    connection.peer.close();
    connection.remoteAudio.pause();
    connection.remoteAudio.srcObject = null;
    if (connection.audioContext && connection.audioContext.state !== "closed") {
      void connection.audioContext.close().catch(() => undefined);
    }
    setVoiceLevel(0);
  }

  async function startVoiceSession() {
    if (!activeId || voiceConnection.current) return;
    const attempt = ++voiceAttempt.current;
    setVoicePanelOpen(true);
    setVoiceState("connecting");
    setVoiceError("");
    setVoiceMuted(false);
    setVoiceCaptions({ user: "", assistant: "" });
    clearVoiceImages();

    if (!navigator.mediaDevices?.getUserMedia) {
      setVoiceError(text.voiceSecureContext);
      setVoiceState("error");
      return;
    }

    let connection: VoiceConnection | null = null;
    let pendingMicrophone: MediaStream | null = null;
    try {
      const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
      pendingMicrophone = microphone;
      if (attempt !== voiceAttempt.current) {
        microphone.getTracks().forEach((track) => track.stop());
        return;
      }
      const peer = new RTCPeerConnection();
      const events = peer.createDataChannel("oai-events");
      const remoteAudio = new Audio();
      remoteAudio.autoplay = true;
      connection = {
        peer,
        events,
        microphone,
        remoteAudio,
        sessionId: null,
        audioContext: null,
        animationFrame: 0,
        cancelled: false,
      };
      pendingMicrophone = null;
      voiceConnection.current = connection;
      microphone.getAudioTracks().forEach((track) => peer.addTrack(track, microphone));
      peer.addEventListener("track", (event) => {
        remoteAudio.srcObject = event.streams[0] || new MediaStream([event.track]);
        void remoteAudio.play().catch(() => {
          setVoiceError("Your browser blocked voice playback. Check the tab's audio permission.");
        });
      });
      peer.addEventListener("connectionstatechange", () => {
        if (peer.connectionState === "connected") {
          setVoiceState((state) => state === "connecting" ? "listening" : state);
        }
        if ((peer.connectionState === "failed" || peer.connectionState === "disconnected") && !connection?.cancelled) {
          setVoiceError(text.voiceError);
          setVoiceState("error");
        }
      });
      events.addEventListener("open", () => {
        setVoiceState((state) => state === "connecting" ? "listening" : state);
      });
      events.addEventListener("message", (message) => {
        let serverEvent: Record<string, unknown>;
        try {
          serverEvent = JSON.parse(String(message.data)) as Record<string, unknown>;
        } catch {
          return;
        }
        const eventType = serverEvent.type;
        if (eventType === "session.started" || eventType === "session.created") {
          setVoiceState("listening");
          return;
        }
        if (eventType === "session.delegation.created" || eventType === "input_audio_buffer.speech_stopped") {
          setVoiceState("thinking");
          return;
        }
        if (eventType === "session.input_transcript.delta" && typeof serverEvent.delta === "string") {
          setVoiceCaptions((captions) => ({ ...captions, user: captions.user + serverEvent.delta }));
          return;
        }
        if (eventType === "session.input_transcript.done") {
          if (typeof serverEvent.transcript === "string") {
            setVoiceCaptions((captions) => ({ ...captions, user: serverEvent.transcript as string }));
          }
          setVoiceState("thinking");
          return;
        }
        if (eventType === "session.output_transcript.delta" && typeof serverEvent.delta === "string") {
          setVoiceState("speaking");
          setVoiceCaptions((captions) => ({ ...captions, assistant: captions.assistant + serverEvent.delta }));
          return;
        }
        if (eventType === "session.output_transcript.done") {
          if (typeof serverEvent.transcript === "string") {
            setVoiceCaptions((captions) => ({ ...captions, assistant: serverEvent.transcript as string }));
          }
          setVoiceState("listening");
          return;
        }
        const nestedEvent = serverEvent.event as Record<string, unknown> | undefined;
        if (eventType === "error" || eventType === "session.error" || nestedEvent?.type === "error") {
          const details = (serverEvent.error || nestedEvent?.error) as { message?: string } | undefined;
          setVoiceError(details?.message || text.voiceError);
          setVoiceState("error");
          return;
        }
        if (eventType === "session.closed") {
          releaseVoiceConnection(connection!);
          setVoiceState("idle");
          setVoicePanelOpen(false);
          clearVoiceImages();
          if (activeId) {
            void getConversationMessages(activeId).then(setMessages).catch(() => undefined);
            void getConversations().then(setConversations).catch(() => undefined);
          }
        }
      });

      const audioContext = new AudioContext();
      connection.audioContext = audioContext;
      await audioContext.resume();
      const analyser = audioContext.createAnalyser();
      analyser.fftSize = 256;
      audioContext.createMediaStreamSource(microphone).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      let lastPaint = 0;
      const animateLevel = (now: number) => {
        if (connection?.cancelled) return;
        analyser.getByteTimeDomainData(samples);
        let sum = 0;
        for (const sample of samples) {
          const centered = (sample - 128) / 128;
          sum += centered * centered;
        }
        if (now - lastPaint > 45) {
          setVoiceLevel(Math.min(1, Math.sqrt(sum / samples.length) * 3.8));
          lastPaint = now;
        }
        connection!.animationFrame = requestAnimationFrame(animateLevel);
      };
      connection.animationFrame = requestAnimationFrame(animateLevel);

      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      await waitForIceGathering(peer);
      const sdp = peer.localDescription?.sdp;
      if (!sdp) throw new Error("The browser did not create a WebRTC offer.");
      const answer = await createVoiceSession(activeId, sdp);
      connection.sessionId = answer.session_id;
      if (connection.cancelled) {
        await endVoiceSession(activeId, answer.session_id).catch(() => undefined);
        return;
      }
      await peer.setRemoteDescription({ type: "answer", sdp: answer.sdp });
    } catch (cause) {
      if (attempt !== voiceAttempt.current) return;
      if (connection) {
        connection.cancelled = true;
        if (connection.sessionId && activeId) {
          await endVoiceSession(activeId, connection.sessionId).catch(() => undefined);
        }
        releaseVoiceConnection(connection);
      } else {
        pendingMicrophone?.getTracks().forEach((track) => track.stop());
      }
      const message = cause instanceof Error ? cause.message : text.voiceError;
      const microphoneDenied = cause instanceof DOMException && cause.name === "NotAllowedError";
      setVoiceError(microphoneDenied ? text.voicePermission : message || text.voiceError);
      setVoiceState("error");
    }
  }

  async function stopVoiceSession() {
    voiceAttempt.current += 1;
    const connection = voiceConnection.current;
    if (!connection) {
      setVoicePanelOpen(false);
      setVoiceState("idle");
      return;
    }
    setVoiceState("closing");
    connection.cancelled = true;
    if (connection.sessionId && activeId) {
      try {
        await endVoiceSession(activeId, connection.sessionId);
      } catch {
        if (connection.events.readyState === "open") {
          connection.events.send(JSON.stringify({ type: "session.close", event_id: crypto.randomUUID() }));
        }
      }
    }
    releaseVoiceConnection(connection);
    setVoiceState("idle");
    setVoicePanelOpen(false);
    clearVoiceImages();
    if (activeId) {
      const [history, latestConversations] = await Promise.all([
        getConversationMessages(activeId).catch(() => null),
        getConversations().catch(() => null),
      ]);
      if (history) setMessages(history);
      if (latestConversations) setConversations(latestConversations);
    }
  }

  function toggleVoiceMute() {
    const connection = voiceConnection.current;
    if (!connection) return;
    const nextMuted = !voiceMuted;
    connection.microphone.getAudioTracks().forEach((track) => { track.enabled = !nextMuted; });
    setVoiceMuted(nextMuted);
  }

  async function showMemory() {
    setTab("memory");
    setActiveMemoryLoad(true);
    setError("");
    try {
      setMemory(await getMemoryFiles());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    } finally {
      setActiveMemoryLoad(false);
    }
  }

  function showDocuments() {
    setTab("documents");
    setError("");
  }

  async function handleDocumentUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!file) return;
    setUploading(true);
    setError("");
    setUploadNotice("");
    try {
      const document = await uploadDocument(file);
      setDocuments((items) => [document, ...items.filter((item) => item.id !== document.id)]);
      setUploadNotice(`${file.name} — ${text.statusUploaded}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteDocument(document: FarmerDocument) {
    if (!window.confirm(`${text.removeDocumentConfirm}\n${document.filename}`)) return;
    try {
      await deleteDocument(document.id);
      setDocuments((items) => items.filter((item) => item.id !== document.id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    }
  }

  async function handleRetryDocument(document: FarmerDocument) {
    try {
      const updated = await retryDocument(document.id);
      setDocuments((items) => items.map((item) => item.id === document.id ? updated : item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    }
  }

  async function openDocument(documentId: string, pageNumber?: number | null) {
    const popup = window.open("about:blank", "_blank");
    if (popup) popup.opener = null;
    try {
      const blob = await downloadDocumentFile(documentId);
      const objectUrl = URL.createObjectURL(blob);
      if (popup) {
        popup.location.href = `${objectUrl}${pageNumber ? `#page=${pageNumber}` : ""}`;
      } else {
        const link = window.document.createElement("a");
        link.href = objectUrl;
        link.download = "farmer-document";
        link.click();
      }
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
    } catch (cause) {
      popup?.close();
      setError(cause instanceof Error ? cause.message : text.error);
    }
  }

  async function clearFile(target: "user" | "memory") {
    if (!window.confirm(text.clearConfirm)) return;
    try {
      await clearMemoryFile(target);
      setMemory(await getMemoryFiles());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : text.error);
    }
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  return (
    <div className="app-shell chat-app" dir={language === "ur" ? "rtl" : "ltr"}>
      <header className="topbar">
        <a className="brand" href="/" aria-label={text.eyebrow}><span className="brand-mark">✳</span><span>Growmate</span></a>
        <div className="topbar-actions">
          <span className="account-name">{account.user.display_name || account.tenant.name}</span>
          <LanguageSelect language={language} onChange={onLanguageChange} text={text} />
          <button className="quiet-button" type="button" onClick={onLogout}>{text.signOut}</button>
        </div>
      </header>

      <div className="chat-layout">
        <aside className="chat-sidebar">
          <button className="new-chat-button" type="button" onClick={startNewConversation} disabled={sending || uploadingPhotos || voiceState !== "idle"}>＋ {text.newChat}</button>
          <div className="sidebar-tabs">
            <button className={tab === "chat" ? "selected" : ""} type="button" onClick={() => setTab("chat")}>{text.chat}</button>
            <button className={tab === "memory" ? "selected" : ""} type="button" onClick={showMemory}>{text.memory}</button>
            <button className={tab === "documents" ? "selected" : ""} type="button" onClick={showDocuments}>{text.documents}</button>
          </div>
          <div className="conversation-list" aria-label={text.chat}>
            {conversations.length === 0 && <p className="empty-list">{text.noConversations}</p>}
            {conversations.map((conversation) => (
              <button
                key={conversation.id}
                className={`conversation-item ${activeId === conversation.id && tab === "chat" ? "active" : ""}`}
                type="button"
                onClick={() => { void discardPendingImages(); setActiveId(conversation.id); setTab("chat"); }}
                disabled={sending || uploadingPhotos || voiceState !== "idle"}
              >
                <span aria-hidden="true">◌</span>
                <span>{conversation.title || text.newChat}</span>
              </button>
            ))}
          </div>
        </aside>

        <main className="chat-main">
          <input
            ref={documentInput}
            className="visually-hidden"
            type="file"
            accept=".pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown"
            onChange={handleDocumentUpload}
          />
          <input
            ref={imageInput}
            className="visually-hidden"
            type="file"
            accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
            multiple
            onChange={handleImageSelection}
          />
          <input
            ref={voiceImageInput}
            className="visually-hidden"
            type="file"
            accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
            multiple
            onChange={handleVoiceImageSelection}
          />
          {error && <p className="error-banner chat-error" role="alert">{error}</p>}
          {uploadNotice && <p className="success-banner chat-error">{uploadNotice}</p>}
          {tab === "chat" ? (
            <section className="chat-conversation" aria-label={text.chat}>
              <div className="chat-top-actions">
                <button
                  className="voice-start-button"
                  type="button"
                  onClick={() => void startVoiceSession()}
                  disabled={!activeId || voiceState !== "idle" || sending || uploadingPhotos}
                  aria-label={text.talk}
                >
                  <span aria-hidden="true">🎙</span> {text.talk}
                </button>
              </div>
              <div className="chat-messages" aria-live="polite">
                {messages.length === 0 && !loading && (
                  <div className="chat-welcome">
                    <span className="welcome-orb" aria-hidden="true">✳</span>
                    <p className="eyebrow">{text.eyebrow}</p>
                    <h1>{text.chatWelcome}</h1>
                    <p>{text.chatHint}</p>
                  </div>
                )}
                {messages.map((message) => (
                  <MessageBubble key={message.id} message={message} text={text} language={language} onOpenDocument={openDocument} />
                ))}
                {sending && researchActivity.length > 0 && (
                  <ResearchActivityPanel items={researchActivity} text={text} onOpenDocument={openDocument} />
                )}
                {sending && <div className="thinking-indicator"><span />{text.thinking}</div>}
                <div ref={messageEnd} />
              </div>
              <form className="chat-composer" onSubmit={submitMessage}>
                <button className="attach-button" type="button" onClick={() => imageInput.current?.click()} disabled={uploadingPhotos || sending || !activeId} aria-label={text.attachPhoto} title={text.attachPhoto}>
                  {uploadingPhotos ? "…" : <><span aria-hidden="true">▧</span><span className="attach-label">{text.photoButton}</span></>}
                </button>
                <button className="attach-button document-attach-button" type="button" onClick={() => documentInput.current?.click()} disabled={uploading || sending} aria-label={text.attachDocument} title={text.attachDocument}>
                  {uploading ? "…" : <><span aria-hidden="true">＋</span><span className="attach-label">{text.documentButton}</span></>}
                </button>
                <textarea
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={handleComposerKeyDown}
                  placeholder={text.placeholder}
                  maxLength={12_000}
                  rows={2}
                  aria-label={text.placeholder}
                  disabled={sending || !activeId}
                />
                <button className="send-button" type="submit" disabled={sending || uploadingPhotos || (!draft.trim() && pendingImages.length === 0) || !activeId}>{text.send}</button>
              </form>
              {pendingImages.length > 0 && (
                <div className="pending-images" aria-label={text.attachPhoto}>
                  {pendingImages.map((image) => (
                    <figure className="pending-image" key={image.id}>
                      <img src={image.previewUrl} alt={image.filename} />
                      <figcaption title={image.filename}>{image.filename}</figcaption>
                      <button type="button" onClick={() => void removePendingImage(image)} disabled={sending} aria-label={`${text.removePhoto}: ${image.filename}`}>×</button>
                    </figure>
                  ))}
                  <span className="photo-limit-hint">{text.photoLimit}</span>
                </div>
              )}
            </section>
          ) : (
            tab === "memory" ? (
              <MemoryPanel memory={memory} loading={activeMemoryLoad} text={text} onClear={clearFile} />
            ) : (
              <DocumentsPanel
                documents={documents}
                loading={documentsLoading}
                uploading={uploading}
                text={text}
                onUpload={() => documentInput.current?.click()}
                onDelete={handleDeleteDocument}
                onRetry={handleRetryDocument}
              />
            )
          )}
          {voicePanelOpen && (
            <VoiceCallPanel
              state={voiceState}
              muted={voiceMuted}
              level={voiceLevel}
              captions={voiceCaptions}
              images={voiceImages}
              canAddPhoto={voiceState !== "connecting" && voiceState !== "closing" && Boolean(voiceConnection.current?.sessionId)}
              uploadingPhoto={uploadingVoiceImage}
              error={voiceError}
              text={text}
              onMute={toggleVoiceMute}
              onEnd={() => void stopVoiceSession()}
              onRetry={() => void startVoiceSession()}
              onClose={() => void stopVoiceSession()}
              onAddPhoto={() => voiceImageInput.current?.click()}
              onRemovePhoto={(image) => void removeVoiceImage(image)}
            />
          )}
        </main>
      </div>
    </div>
  );
}

type PendingImage = ImageAttachment & { previewUrl: string };
type VoicePhoto = VoiceImageAttachment & { previewUrl: string };
type VoiceCallState = "idle" | "connecting" | "listening" | "thinking" | "speaking" | "closing" | "error";

interface VoiceConnection {
  peer: RTCPeerConnection;
  events: RTCDataChannel;
  microphone: MediaStream;
  remoteAudio: HTMLAudioElement;
  sessionId: string | null;
  audioContext: AudioContext | null;
  animationFrame: number;
  cancelled: boolean;
}

function waitForIceGathering(peer: RTCPeerConnection, timeoutMs = 10_000): Promise<void> {
  if (peer.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve, reject) => {
    const timeout = window.setTimeout(() => {
      peer.removeEventListener("icegatheringstatechange", onStateChange);
      reject(new Error("Secure voice connection setup timed out. Please try again."));
    }, timeoutMs);
    function onStateChange() {
      if (peer.iceGatheringState !== "complete") return;
      window.clearTimeout(timeout);
      peer.removeEventListener("icegatheringstatechange", onStateChange);
      resolve();
    }
    peer.addEventListener("icegatheringstatechange", onStateChange);
    onStateChange();
  });
}

function VoiceCallPanel({
  state,
  muted,
  level,
  captions,
  images,
  canAddPhoto,
  uploadingPhoto,
  error,
  text,
  onMute,
  onEnd,
  onRetry,
  onClose,
  onAddPhoto,
  onRemovePhoto,
}: {
  state: VoiceCallState;
  muted: boolean;
  level: number;
  captions: { user: string; assistant: string };
  images: VoicePhoto[];
  canAddPhoto: boolean;
  uploadingPhoto: boolean;
  error: string;
  text: (typeof copy)[Language];
  onMute: () => void;
  onEnd: () => void;
  onRetry: () => void;
  onClose: () => void;
  onAddPhoto: () => void;
  onRemovePhoto: (image: VoicePhoto) => void;
}) {
  const status = state === "connecting" ? text.voiceConnecting
    : state === "thinking" ? text.voiceThinking
      : state === "speaking" ? text.voiceSpeaking
        : state === "closing" ? text.voiceClosing
          : state === "error" ? error || text.voiceError
            : text.voiceListening;
  const barStrength = [0.25, 0.55, 0.85, 1, 0.72, 0.46, 0.27];
  return (
    <div className="voice-overlay">
      <section className="voice-call-panel" role="dialog" aria-modal="true" aria-label={text.talk}>
        <button className="voice-close-button" type="button" onClick={onClose} aria-label={text.closeVoice}>×</button>
        <span className={`voice-orb voice-orb-${state}`} aria-hidden="true">✳</span>
        <p className="eyebrow">{text.eyebrow}</p>
        <h2>{text.talk}</h2>
        <p className={`voice-status voice-status-${state}`} role="status">{status}</p>
        <div className={`voice-waveform ${state === "speaking" ? "is-speaking" : ""}`} aria-label={text.talk}>
          {barStrength.map((strength, index) => (
            <i key={index} style={{ height: `${7 + level * strength * 38}px` }} />
          ))}
        </div>
        <div className="voice-captions" aria-live="polite">
          {captions.user && <p><strong>{text.caller}:</strong> {captions.user}</p>}
          {captions.assistant && <p><strong>{text.assistant}:</strong> {captions.assistant}</p>}
          {!captions.user && !captions.assistant && <p>{text.voiceListening}</p>}
        </div>
        <div className="voice-photo-section">
          <button
            className="voice-photo-button"
            type="button"
            onClick={onAddPhoto}
            disabled={!canAddPhoto || uploadingPhoto || state === "error"}
            aria-label={text.voiceAddPhoto}
          >
            <span aria-hidden="true">{uploadingPhoto ? "…" : "▧"}</span> {uploadingPhoto ? text.voiceUploadingPhoto : text.voiceAddPhoto}
          </button>
          <p>{text.voicePhotoHint}</p>
          {images.length > 0 && (
            <div className="voice-photo-grid">
              {images.map((image) => (
                <figure className="voice-photo-preview" key={image.id}>
                  <img src={image.previewUrl} alt={`${image.attachment_number}. ${image.filename}`} />
                  <figcaption>{image.attachment_number}. {image.filename}</figcaption>
                  <button type="button" onClick={() => onRemovePhoto(image)} aria-label={`${text.voiceRemovePhoto}: ${image.filename}`}>×</button>
                </figure>
              ))}
            </div>
          )}
        </div>
        <div className="voice-controls">
          {state === "error" ? (
            <>
              <button className="voice-secondary-button" type="button" onClick={onRetry}>{text.retryVoice}</button>
              <button className="voice-end-button" type="button" onClick={onClose}>{text.closeVoice}</button>
            </>
          ) : (
            <>
              <button className="voice-secondary-button" type="button" onClick={onMute} disabled={state === "connecting" || state === "closing"}>
                {muted ? text.unmuteMicrophone : text.muteMicrophone}
              </button>
              <button className="voice-end-button" type="button" onClick={onEnd}>{text.endVoice}</button>
            </>
          )}
        </div>
        <p className="voice-privacy-note">{text.voicePrivacy}</p>
      </section>
    </div>
  );
}

type ResearchActivity =
  | { kind: "search"; query: string }
  | { kind: "document_search"; query: string }
  | { kind: "candidates"; query: string; results: WebSearchCandidate[] }
  | { kind: "reading"; url: string; title: string }
  | { kind: "context"; source: WebCitation }
  | { kind: "failed"; url: string; message: string }
  | { kind: "vision_started"; attachmentId: string; filename: string }
  | { kind: "vision_error"; attachmentId: string; message: string }
  | { kind: "vision_result"; diagnosis: Extract<ResearchEvent, { type: "vision_result" }>["diagnosis"] }
  | { kind: "error"; message: string };

function updateResearchActivity(items: ResearchActivity[], event: ResearchEvent): ResearchActivity[] {
  if (event.type === "document_search_started") return [...items, { kind: "document_search", query: event.query }];
  if (event.type === "search_started") return [...items, { kind: "search", query: event.query }];
  if (event.type === "search_results") return [...items, { kind: "candidates", query: event.query, results: event.results }];
  if (event.type === "source_reading") return [...items, { kind: "reading", url: event.url, title: event.title }];
  if (event.type === "source_context") {
    return [...items.filter((item) => !(item.kind === "reading" && item.url === event.source.url)), { kind: "context", source: event.source }];
  }
  if (event.type === "source_failed") {
    return [...items.filter((item) => !(item.kind === "reading" && item.url === event.url)), { kind: "failed", url: event.url, message: event.message }];
  }
  if (event.type === "vision_started") return [...items, { kind: "vision_started", attachmentId: event.attachment_id, filename: event.filename }];
  if (event.type === "vision_error") return [...items, { kind: "vision_error", attachmentId: event.attachment_id, message: event.message }];
  if (event.type === "vision_result") return [...items, { kind: "vision_result", diagnosis: event.diagnosis }];
  if (event.type === "tool_error") return [...items, { kind: "error", message: event.message }];
  return items;
}

function MessageBubble({
  message,
  text,
  language,
  onOpenDocument,
}: {
  message: ChatMessage;
  text: (typeof copy)[Language];
  language: Language;
  onOpenDocument: (documentId: string, pageNumber?: number | null) => Promise<void>;
}) {
  const attachments = message.attachments || [];
  const attachmentKey = attachments.map((item) => item.id).join(":");
  const [attachmentUrls, setAttachmentUrls] = useState<Record<string, string>>({});

  useEffect(() => {
    let active = true;
    const createdUrls: string[] = [];
    void Promise.all(attachments.map(async (attachment) => {
      try {
        const blob = await downloadDocumentFile(attachment.id);
        const url = URL.createObjectURL(blob);
        createdUrls.push(url);
        if (active) setAttachmentUrls((items) => ({ ...items, [attachment.id]: url }));
        else URL.revokeObjectURL(url);
      } catch {
        // Keep the message readable if its private image is unavailable.
      }
    }));
    return () => {
      active = false;
      createdUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  // The stable ID key avoids refetching images when message bubbles rerender.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attachmentKey]);

  return (
    <article className={`message-row ${message.role}`}>
      <div className="message-bubble">
        {message.content && <p>{renderCitations(message.content, message.sources || [], onOpenDocument)}</p>}
        {attachments.length > 0 && (
          <div className="message-image-grid">
            {attachments.map((attachment) => (
              <figure className="message-image" key={attachment.id}>
                {attachmentUrls[attachment.id]
                  ? <img src={attachmentUrls[attachment.id]} alt={attachment.filename} />
                  : <span className="message-image-loading">{attachment.filename}</span>}
                <figcaption>{attachment.filename}</figcaption>
              </figure>
            ))}
          </div>
        )}
        {message.role === "assistant" && message.sources?.length > 0 && (
          <div className="message-sources">
            <p className="sources-heading">{text.sources}</p>
            {message.sources.map((source) => (
              <div className="source-card" key={source.citation_id}>
                <span className="source-citation">[{source.citation_id}]</span>
                <span className="source-card-copy">
                  <strong>{source.title}</strong>
                  {source.excerpt && <span>{source.excerpt}</span>}
                  {source.page_number && <small>{text.page} {source.page_number}</small>}
                  {source.url && <small>{source.url}</small>}
                  {source.retrieved_at && <small>{text.checked}: {formatSourceDate(source.retrieved_at, language)}</small>}
                </span>
                  {source.url ? (
                    <a className="source-open-link" href={source.url} target="_blank" rel="noreferrer noopener" aria-label={`${text.openSource}: ${source.title}`}>↗</a>
                  ) : source.document_id ? (
                  <button className="source-open-link" type="button" onClick={() => onOpenDocument(source.document_id!, source.page_number)} aria-label={`${text.downloadOriginal}: ${source.title}`}>↗</button>
                ) : null}
              </div>
            ))}
          </div>
        )}
        {message.role === "assistant" && (message.image_diagnoses || []).map((diagnosis) => (
          <ImageDiagnosisCard key={diagnosis.id} diagnosis={diagnosis} text={text} />
        ))}
      </div>
    </article>
  );
}

function ImageDiagnosisCard({ diagnosis, text }: { diagnosis: ImageDiagnosis; text: (typeof copy)[Language] }) {
  const statusLabel = diagnosis.status.replaceAll("_", " ");
  return (
    <section className={`diagnosis-card diagnosis-${diagnosis.status}`} aria-label={text.screeningStatus}>
      <div className="diagnosis-heading">
        <span className="diagnosis-mark" aria-hidden="true">✳</span>
        <div>
          <strong>{text.screeningStatus}: {statusLabel}</strong>
          <span>{text.diagnosisUncertain}</span>
        </div>
      </div>
      {diagnosis.crop_label && (
        <p className="diagnosis-estimate"><strong>{text.cropEstimate}:</strong> {diagnosis.crop_label}
          {diagnosis.crop_confidence !== null && <small>{formatScore(diagnosis.crop_confidence)} · {text.modelScore}</small>}
        </p>
      )}
      {diagnosis.crop_candidates.length > 0 && <CandidateList heading={text.cropCandidates} candidates={diagnosis.crop_candidates} />}
      {diagnosis.condition_candidates.length > 0 && <CandidateList heading={text.conditionCandidates} candidates={diagnosis.condition_candidates} />}
      {diagnosis.message && <p className="diagnosis-message">{diagnosis.message}</p>}
      <details className="diagnosis-metadata">
        <summary>{text.modelDetails}</summary>
        <span>{diagnosis.model_repository} · {diagnosis.model_revision}</span>
        {diagnosis.crop_detector && <span>Detector: {diagnosis.crop_detector}</span>}
        {diagnosis.crop_model_used && <span>Classifier: {diagnosis.crop_model_used}</span>}
        {diagnosis.inference_ms !== null && <span>{diagnosis.inference_ms} ms</span>}
      </details>
    </section>
  );
}

function CandidateList({ heading, candidates }: { heading: string; candidates: ImageDiagnosis["condition_candidates"] }) {
  return (
    <div className="diagnosis-candidates">
      <strong>{heading}</strong>
      <ul>{candidates.map((candidate, index) => (
        <li key={`${candidate.label}-${index}`}><span>{candidate.label}</span><span>{formatScore(candidate.score)}</span></li>
      ))}</ul>
    </div>
  );
}

function formatScore(score: number): string {
  return `${(score * 100).toFixed(1)}%`;
}

function formatSourceDate(value: string, language: Language): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(language === "ur" ? "ur-PK" : "en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function renderCitations(
  content: string,
  sources: WebCitation[],
  onOpenDocument: (documentId: string, pageNumber?: number | null) => Promise<void>,
): ReactNode[] {
  const sourceById = new Map(sources.map((source) => [source.citation_id, source]));
  const parts: ReactNode[] = [];
  const marker = /\[([SD]\d+)\]/g;
  let cursor = 0;
  for (const match of content.matchAll(marker)) {
    const index = match.index ?? 0;
    if (index > cursor) parts.push(content.slice(cursor, index));
    const citationId = match[1];
    const source = sourceById.get(citationId);
    parts.push(source?.url ? (
      <a className="inline-citation" href={source.url} key={`${index}-${citationId}`} target="_blank" rel="noreferrer noopener">[{citationId}]</a>
    ) : source?.document_id ? (
      <button className="inline-citation" key={`${index}-${citationId}`} type="button" onClick={() => onOpenDocument(source.document_id!, source.page_number)}>[{citationId}]</button>
    ) : match[0]);
    cursor = index + match[0].length;
  }
  if (cursor < content.length) parts.push(content.slice(cursor));
  return parts;
}

function ResearchActivityPanel({
  items,
  text,
  onOpenDocument,
}: {
  items: ResearchActivity[];
  text: (typeof copy)[Language];
  onOpenDocument: (documentId: string, pageNumber?: number | null) => Promise<void>;
}) {
  return (
    <section className="research-activity" aria-live="polite">
      {items.map((item, index) => {
        if (item.kind === "search") return <p className="activity-line" key={`search-${index}`}><span className="activity-dot searching" />{text.searching}: <strong>{item.query}</strong></p>;
        if (item.kind === "document_search") return <p className="activity-line" key={`doc-search-${index}`}><span className="activity-dot searching" />{text.documentSearch}: <strong>{item.query}</strong></p>;
        if (item.kind === "candidates") return (
          <details className="candidate-results" key={`candidates-${index}`}>
            <summary>{item.results.length} {text.candidatesFound}</summary>
            <ul>{item.results.map((result) => <li key={result.url}><a href={result.url} target="_blank" rel="noreferrer noopener">{result.title}</a><span>{result.description}</span></li>)}</ul>
          </details>
        );
        if (item.kind === "reading") return <p className="activity-line" key={`reading-${index}`}><span className="activity-dot searching" />{text.readingSource}: <a href={item.url} target="_blank" rel="noreferrer noopener">{item.title} ↗</a></p>;
        if (item.kind === "context") return (
          <article className="context-preview" key={`context-${item.source.citation_id}`}>
            <div><span className="source-citation">[{item.source.citation_id}]</span><strong>{text.contextReady}</strong></div>
            <p>{item.source.excerpt}</p>
            {item.source.url ? (
              <a href={item.source.url} target="_blank" rel="noreferrer noopener">{item.source.title} ↗</a>
            ) : item.source.document_id ? (
              <button className="source-doc-button" type="button" onClick={() => onOpenDocument(item.source.document_id!, item.source.page_number)}>
                {item.source.title}{item.source.page_number ? ` · ${text.page} ${item.source.page_number}` : ""} ↗
              </button>
            ) : <span>{item.source.title}</span>}
          </article>
        );
        if (item.kind === "failed") return <p className="activity-line failed" key={`failed-${index}`}>{text.sourceFailed}: <a href={item.url} target="_blank" rel="noreferrer noopener">{item.url}</a> — {item.message}</p>;
        if (item.kind === "vision_started") return <p className="activity-line" key={`vision-${item.attachmentId}`}><span className="activity-dot searching" />{text.identifyCrop} <strong>{item.filename}</strong></p>;
        if (item.kind === "vision_error") return <p className="activity-line failed" key={`vision-error-${item.attachmentId}`}>{item.message}</p>;
        if (item.kind === "vision_result") return <p className="activity-line" key={`vision-result-${item.diagnosis.attachment_id}`}>{text.screeningComplete}: <strong>{item.diagnosis.crop_label || text.screeningStatus}</strong></p>;
        return <p className="activity-line failed" key={`error-${index}`}>{text.searchFailed}: {item.message}</p>;
      })}
    </section>
  );
}

function MemoryPanel({
  memory,
  loading,
  text,
  onClear,
}: {
  memory: MemoryFiles | null;
  loading: boolean;
  text: (typeof copy)[Language];
  onClear: (target: "user" | "memory") => Promise<void>;
}) {
  return (
    <section className="memory-panel">
      <div className="memory-panel-heading">
        <p className="eyebrow">{text.eyebrow}</p>
        <h1>{text.memoryTitle}</h1>
      </div>
      {loading && <p className="memory-empty">{text.thinking}</p>}
      {!loading && memory && (
        <div className="memory-cards">
          <MemoryCard file={memory.user} title={text.userMemory} text={text} onClear={onClear} />
          <MemoryCard file={memory.workspace} title={text.workspaceMemory} text={text} onClear={onClear} />
        </div>
      )}
    </section>
  );
}

function DocumentsPanel({
  documents,
  loading,
  uploading,
  text,
  onUpload,
  onDelete,
  onRetry,
}: {
  documents: FarmerDocument[];
  loading: boolean;
  uploading: boolean;
  text: (typeof copy)[Language];
  onUpload: () => void;
  onDelete: (document: FarmerDocument) => Promise<void>;
  onRetry: (document: FarmerDocument) => Promise<void>;
}) {
  return (
    <section className="documents-panel">
      <div className="documents-heading">
        <div>
          <p className="eyebrow">{text.eyebrow}</p>
          <h1>{text.documents}</h1>
          <p>{text.documentLibrary}</p>
        </div>
        <button className="primary-button document-upload-button" type="button" onClick={onUpload} disabled={uploading}>
          {uploading ? text.uploading : `＋ ${text.uploadDocument}`}
        </button>
      </div>
      {loading && <p className="document-empty">{text.thinking}</p>}
      {!loading && documents.length === 0 && <p className="document-empty">{text.emptyDocuments}</p>}
      {!loading && documents.length > 0 && (
        <div className="document-list">
          {documents.map((document) => (
            <article className="document-row" key={document.id}>
              <span className="document-type-icon" aria-hidden="true">▤</span>
              <div className="document-copy">
                <strong>{document.filename}</strong>
                <span>{formatFileSize(document.size_bytes)} · {documentStatus(document, text)}</span>
                {document.processing_error && <small>{document.processing_error}</small>}
              </div>
              <div className="document-actions">
                {document.processing_status === "failed" && <button className="quiet-button" type="button" onClick={() => onRetry(document)}>{text.retry}</button>}
                {document.processing_status === "ready" && <span className="document-ready-dot" aria-label={text.statusReady}>●</span>}
                <button className="quiet-button document-remove" type="button" onClick={() => onDelete(document)}>{text.removeDocument}</button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

function documentStatus(document: FarmerDocument, text: (typeof copy)[Language]): string {
  if (document.processing_status === "ready") return text.statusReady;
  if (document.processing_status === "processing") return text.statusProcessing;
  if (document.processing_status === "failed") return text.statusFailed;
  return text.statusUploaded;
}

function formatFileSize(bytes: number): string {
  return bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1_000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`;
}

function MemoryCard({
  file,
  title,
  text,
  onClear,
}: {
  file: MemoryFiles["user"];
  title: string;
  text: (typeof copy)[Language];
  onClear: (target: "user" | "memory") => Promise<void>;
}) {
  return (
    <article className="memory-card">
      <div className="memory-card-heading">
        <div><h2>{title}</h2><p>{file.characters_used} / {file.character_limit} {text.characters}</p></div>
        <button className="quiet-button" type="button" onClick={() => onClear(file.target)}>{text.clear}</button>
      </div>
      {file.warnings.length > 0 && <p className="memory-warning" role="status">{text.memoryWarning}</p>}
      {file.content ? <pre>{file.content}</pre> : <p className="memory-empty">{text.memoryEmpty}</p>}
    </article>
  );
}

function TextInput(props: {
  name: string;
  label: string;
  type?: string;
  required?: boolean;
  minLength?: number;
  maxLength?: number;
  autoComplete?: string;
}) {
  return (
    <label className="input-label">
      <span>{props.label}</span>
      <input
        name={props.name}
        type={props.type || "text"}
        required={props.required}
        minLength={props.minLength}
        maxLength={props.maxLength}
        autoComplete={props.autoComplete}
      />
    </label>
  );
}

function LanguageSelect({
  language,
  onChange,
  text,
}: {
  language: Language;
  onChange: (language: Language) => void;
  text: (typeof copy)[Language];
}) {
  return (
    <label className="language-picker">
      <span className="visually-hidden">{text.language}</span>
      <select value={language} onChange={(event) => onChange(event.target.value as Language)} aria-label={text.language}>
        <option value="en">{text.english}</option>
        <option value="ur">{text.urdu}</option>
      </select>
    </label>
  );
}
