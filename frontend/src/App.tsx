import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import {
  Account,
  ChatMessage,
  Conversation,
  Language,
  MemoryFiles,
  clearMemoryFile,
  createConversation,
  getConversationMessages,
  getConversations,
  getMemoryFiles,
  login,
  logout,
  refreshSession,
  register,
  sendConversationMessage,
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
  const [tab, setTab] = useState<"chat" | "memory">("chat");
  const [memory, setMemory] = useState<MemoryFiles | null>(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [activeMemoryLoad, setActiveMemoryLoad] = useState(false);
  const messageEnd = useRef<HTMLDivElement>(null);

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
    messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function startNewConversation() {
    setError("");
    try {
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
    if (!content || !activeId || sending) return;
    setSending(true);
    setError("");
    setDraft("");
    try {
      const turn = await sendConversationMessage(activeId, content, language);
      setMessages((items) => [...items, turn.user_message, turn.assistant_message]);
      setConversations((items) => items.map((item) => item.id === activeId ? turn.conversation : item));
    } catch (cause) {
      setDraft(content);
      setError(cause instanceof Error ? cause.message : text.error);
    } finally {
      setSending(false);
    }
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
          <button className="new-chat-button" type="button" onClick={startNewConversation}>＋ {text.newChat}</button>
          <div className="sidebar-tabs">
            <button className={tab === "chat" ? "selected" : ""} type="button" onClick={() => setTab("chat")}>{text.chat}</button>
            <button className={tab === "memory" ? "selected" : ""} type="button" onClick={showMemory}>{text.memory}</button>
          </div>
          <div className="conversation-list" aria-label={text.chat}>
            {conversations.length === 0 && <p className="empty-list">{text.noConversations}</p>}
            {conversations.map((conversation) => (
              <button
                key={conversation.id}
                className={`conversation-item ${activeId === conversation.id && tab === "chat" ? "active" : ""}`}
                type="button"
                onClick={() => { setActiveId(conversation.id); setTab("chat"); }}
              >
                <span aria-hidden="true">◌</span>
                <span>{conversation.title || text.newChat}</span>
              </button>
            ))}
          </div>
        </aside>

        <main className="chat-main">
          {error && <p className="error-banner chat-error" role="alert">{error}</p>}
          {tab === "chat" ? (
            <section className="chat-conversation" aria-label={text.chat}>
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
                  <article className={`message-row ${message.role}`} key={message.id}>
                    <div className="message-bubble">
                      <p>{message.content}</p>
                    </div>
                  </article>
                ))}
                {sending && <div className="thinking-indicator"><span />{text.thinking}</div>}
                <div ref={messageEnd} />
              </div>
              <form className="chat-composer" onSubmit={submitMessage}>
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
                <button className="send-button" type="submit" disabled={sending || !draft.trim() || !activeId}>{text.send}</button>
              </form>
            </section>
          ) : (
            <MemoryPanel memory={memory} loading={activeMemoryLoad} text={text} onClear={clearFile} />
          )}
        </main>
      </div>
    </div>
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
