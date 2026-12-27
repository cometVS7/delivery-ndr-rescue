"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

interface ChatMessage {
  message_id: string;
  role: "customer" | "assistant" | "operator";
  text: string;
  created_at: string;
}

interface ChatSession {
  awb: string;
  brand: string | null;
  reason_code: string | null;
  city: string | null;
  state: string;
  language: string;
  human_active: boolean;
  suppressed: boolean;
  pending_action: boolean;
  action: { kind: string; status: string } | null;
  messages: ChatMessage[];
}

export default function CustomerChatPage() {
  const params = useParams<{ token: string }>();
  const token = params.token;

  const [session, setSession] = useState<ChatSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadChat = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const res = await fetch(`/api/chat/${token}`, { cache: "no-store" });
        if (res.status === 404) {
          setError("This delivery chat link is invalid or expired.");
          return;
        }
        if (!res.ok) throw new Error("Failed to load");
        setSession(await res.json());
        setError(null);
      } catch {
        if (!silent) setError("Unable to connect to delivery chat. Please retry.");
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [token],
  );

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const res = await fetch(`/api/chat/${token}`, { cache: "no-store" });
        if (res.status === 404) {
          if (active) setError("This delivery chat link is invalid or expired.");
          return;
        }
        if (!res.ok) throw new Error("Failed to load");
        const data = await res.json();
        if (active) {
          setSession(data);
          setError(null);
        }
      } catch {
        if (active) setError("Unable to connect to delivery chat. Please retry.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        void loadChat(true);
      }
    }, 3000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [token, loadChat]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [session?.messages.length]);

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setSendError(null);
    try {
      const res = await fetch(`/api/chat/${token}/messages`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) {
        setSendError("Could not deliver your message. Please try again.");
        return;
      }
      const data = await res.json();
      if (data.error_notice) {
        setSendError(data.error_notice);
      }
      setInput("");
      await loadChat(true);
    } catch {
      setSendError("Network error. Please check your connection and retry.");
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-slate-100 px-4">
        <div className="rounded-lg bg-white px-6 py-4 text-sm text-slate-600 shadow">
          Loading delivery support chat...
        </div>
      </div>
    );
  }

  if (error || !session) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-slate-100 px-4">
        <div className="max-w-sm rounded-lg border border-rose-200 bg-white p-6 text-center shadow">
          <p className="text-sm text-rose-800">{error ?? "Chat unavailable."}</p>
          <button
            type="button"
            onClick={() => loadChat(false)}
            className="mt-4 rounded-md bg-[#075E54] px-4 py-2 text-xs font-medium text-white"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  const inputDisabled = session.suppressed || session.state === "closed";

  return (
    <div className="mx-auto flex h-dvh max-w-lg flex-col bg-[#EFEAE2] shadow-lg sm:border-x sm:border-slate-300">
      <header className="flex items-center justify-between bg-[#075E54] px-4 py-3 text-white shadow-sm">
        <div>
          <div className="text-sm font-semibold">
            {session.brand ?? "Dellivery"} Support
          </div>
          <div className="font-mono text-xs text-emerald-100">
            Shipment {session.awb} {session.city ? `· ${session.city}` : ""}
          </div>
        </div>
        <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-medium">
          {session.suppressed
            ? "Opted Out"
            : session.human_active
              ? "Specialist Active"
              : session.state === "resolved"
                ? "Confirmed"
                : session.pending_action
                  ? "Pending Sync"
                  : "Online"}
        </span>
      </header>

      {session.pending_action && (
        <div className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
          Confirming your delivery instruction with the courier. We will update you here shortly.
        </div>
      )}

      {session.state === "resolved" && session.action?.status === "confirmed" && (
        <div className="border-b border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">
          Confirmed in courier system ({session.action.kind}).
        </div>
      )}

      {session.human_active && !session.suppressed && (
        <div className="border-b border-sky-200 bg-sky-50 px-4 py-2 text-xs text-sky-900">
          A support specialist has joined this conversation.
        </div>
      )}

      {session.suppressed && (
        <div className="border-b border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-900">
          You have opted out of automated delivery messages for this number.
        </div>
      )}

      <div className="flex-1 space-y-2.5 overflow-y-auto px-3 py-4">
        {session.messages.map((m) => {
          const isCustomer = m.role === "customer";
          return (
            <div
              key={m.message_id}
              className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[82%] rounded-lg px-3 py-2 text-sm shadow-sm ${
                  isCustomer
                    ? "rounded-tr-none bg-[#D9FDD3] text-slate-900"
                    : "rounded-tl-none bg-white text-slate-900"
                }`}
              >
                {!isCustomer && (
                  <div className="mb-0.5 text-[10px] font-semibold uppercase tracking-wide text-[#075E54]">
                    {m.role === "operator" ? "Support Specialist" : "Delivery Assistant"}
                  </div>
                )}
                <div className="whitespace-pre-wrap leading-relaxed">{m.text}</div>
                <div className="mt-1 text-right text-[10px] text-slate-500">
                  {new Date(m.created_at).toLocaleTimeString("en-IN", {
                    timeZone: "Asia/Kolkata",
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </div>
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      {sendError && (
        <div className="border-t border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-800">
          {sendError}
        </div>
      )}

      <form
        onSubmit={handleSend}
        className="flex items-center gap-2 border-t border-slate-300 bg-[#F0F2F5] px-3 py-2.5"
      >
        <input
          type="text"
          value={input}
          disabled={inputDisabled || sending}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            inputDisabled
              ? "Messaging closed for this conversation"
              : "Type a message (or STOP to opt out)..."
          }
          className="flex-1 rounded-full border border-slate-300 bg-white px-4 py-2 text-sm text-slate-900 focus:border-[#075E54] focus:outline-none disabled:bg-slate-200"
        />
        <button
          type="submit"
          disabled={inputDisabled || sending || !input.trim()}
          className="rounded-full bg-[#075E54] px-4 py-2 text-sm font-medium text-white hover:bg-[#064e46] disabled:opacity-50"
        >
          {sending ? "..." : "Send"}
        </button>
      </form>
    </div>
  );
}
