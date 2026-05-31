import { ArrowRight, CreditCard, LogOut, Send, Sparkles } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import type { Session } from "@supabase/supabase-js";

import { apiPost } from "./lib/api";
import { supabase } from "./lib/supabase";

type AgentResponse = {
  answer: string;
  sources: string[];
  model: string;
};

function useSession() {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setLoading(false);
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setLoading(false);
    });

    return () => subscription.unsubscribe();
  }, []);

  return { session, loading };
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="min-h-screen bg-zinc-50 text-zinc-950">
      <div className="mx-auto flex min-h-screen w-full max-w-5xl flex-col px-5 py-6">
        {children}
      </div>
    </main>
  );
}

function Landing() {
  return (
    <Shell>
      <section className="flex flex-1 flex-col justify-center gap-8">
        <div className="max-w-3xl">
          <p className="mb-3 text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Week 6 SaaS Template
          </p>
          <h1 className="text-5xl font-semibold leading-tight text-zinc-950">
            Turn the Week 5 agent into a deployed product.
          </h1>
          <p className="mt-5 max-w-2xl text-lg leading-8 text-zinc-600">
            This starter gives you auth, billing, deployment structure, and a
            clean dashboard surface. Your job is to connect the agent, apply a
            real design direction, and ship the URL.
          </p>
        </div>
        <div>
          <Link
            to="/auth"
            className="inline-flex items-center gap-2 border border-zinc-950 bg-zinc-950 px-5 py-3 text-sm font-semibold text-white"
          >
            Open auth flow <ArrowRight size={16} />
          </Link>
        </div>
      </section>
    </Shell>
  );
}

function AuthPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");

  async function signInWithEmail(event: FormEvent) {
    event.preventDefault();
    setMessage("");

    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) {
      const { error: signupError } = await supabase.auth.signUp({ email, password });
      if (signupError) {
        setMessage(signupError.message);
        return;
      }
      setMessage("Check your email if confirmation is enabled, then sign in.");
      return;
    }

    navigate("/dashboard");
  }

  async function signInWithGoogle() {
    await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo: `${window.location.origin}/auth/callback`,
      },
    });
  }

  return (
    <Shell>
      <section className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center">
        <Link to="/" className="mb-8 text-sm font-medium text-zinc-500">
          Back
        </Link>
        <h1 className="text-3xl font-semibold">Sign in</h1>
        <form className="mt-8 grid gap-4" onSubmit={signInWithEmail}>
          <label className="grid gap-2 text-sm font-medium">
            Email
            <input
              className="border border-zinc-300 bg-white px-3 py-3 outline-none focus:border-zinc-950"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </label>
          <label className="grid gap-2 text-sm font-medium">
            Password
            <input
              className="border border-zinc-300 bg-white px-3 py-3 outline-none focus:border-zinc-950"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          <button className="border border-zinc-950 bg-zinc-950 px-4 py-3 text-sm font-semibold text-white">
            Continue
          </button>
        </form>
        <button
          className="mt-3 border border-zinc-300 bg-white px-4 py-3 text-sm font-semibold"
          onClick={signInWithGoogle}
        >
          Continue with Google
        </button>
        {message ? <p className="mt-4 text-sm text-zinc-600">{message}</p> : null}
      </section>
    </Shell>
  );
}

function AuthCallback() {
  const navigate = useNavigate();

  useEffect(() => {
    const timer = window.setTimeout(() => navigate("/dashboard"), 750);
    return () => window.clearTimeout(timer);
  }, [navigate]);

  return (
    <Shell>
      <section className="flex flex-1 items-center justify-center">
        <p className="text-sm font-medium text-zinc-500">Finishing sign in...</p>
      </section>
    </Shell>
  );
}

type QueryRow = { prompt: string; answer: string | null; created_at: string };
type QueryStats = { count: number; limit: number; queries: QueryRow[] };

function Dashboard() {
  const { session, loading } = useSession();
  const [prompt, setPrompt] = useState("");
  const [response, setResponse] = useState<AgentResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [stats, setStats] = useState<QueryStats>({ count: 0, limit: 10, queries: [] });

  useEffect(() => {
    if (!session) return;
    const monthStart = new Date();
    monthStart.setDate(1);
    monthStart.setHours(0, 0, 0, 0);
    Promise.all([
      supabase
        .from("user_queries")
        .select("id", { count: "exact", head: true })
        .gte("created_at", monthStart.toISOString()),
      supabase
        .from("user_queries")
        .select("prompt, answer, created_at")
        .order("created_at", { ascending: false })
        .limit(5),
    ]).then(([countRes, historyRes]) => {
      setStats({
        count: countRes.count ?? 0,
        limit: 10,
        queries: historyRes.data ?? [],
      });
    });
  }, [session]);

  async function runQuery(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");

    try {
      const result = await apiPost<AgentResponse>("/api/agent/query", { prompt });
      setResponse(result);
      const monthStart = new Date();
      monthStart.setDate(1);
      monthStart.setHours(0, 0, 0, 0);
      Promise.all([
        supabase
          .from("user_queries")
          .select("id", { count: "exact", head: true })
          .gte("created_at", monthStart.toISOString()),
        supabase
          .from("user_queries")
          .select("prompt, answer, created_at")
          .order("created_at", { ascending: false })
          .limit(5),
      ]).then(([countRes, historyRes]) => {
        setStats({
          count: countRes.count ?? 0,
          limit: stats.limit,
          queries: historyRes.data ?? [],
        });
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Agent query failed.");
    } finally {
      setBusy(false);
    }
  }

  async function upgrade() {
    const result = await apiPost<{ url: string }>("/api/billing/create-checkout-session");
    window.location.href = result.url;
  }

  async function signOut() {
    await supabase.auth.signOut();
  }

  if (loading) {
    return (
      <Shell>
        <section className="flex flex-1 items-center justify-center">
          <p className="text-sm font-medium text-zinc-500">Loading session...</p>
        </section>
      </Shell>
    );
  }

  if (!session) {
    return <Navigate to="/auth" replace />;
  }

  return (
    <Shell>
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-200 pb-5">
        <div>
          <p className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Dashboard
          </p>
          <h1 className="text-3xl font-semibold">Capstone agent</h1>
        </div>
        <div className="flex gap-2">
          <button
            className="inline-flex items-center gap-2 border border-zinc-300 bg-white px-3 py-2 text-sm font-semibold"
            onClick={upgrade}
          >
            <CreditCard size={16} /> Upgrade
          </button>
          <button
            className="inline-flex items-center gap-2 border border-zinc-300 bg-white px-3 py-2 text-sm font-semibold"
            onClick={signOut}
          >
            <LogOut size={16} /> Sign out
          </button>
        </div>
      </header>

      <section className="grid flex-1 gap-6 py-8 md:grid-cols-[1fr_340px]">
        <form className="grid content-start gap-4" onSubmit={runQuery}>
          <label className="grid gap-2 text-sm font-medium">
            Ask your agent
            <textarea
              className="min-h-44 border border-zinc-300 bg-white p-4 outline-none focus:border-zinc-950"
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder="Paste a realistic user request for your capstone agent."
              required
            />
          </label>
          <button
            className="inline-flex w-fit items-center gap-2 border border-zinc-950 bg-zinc-950 px-5 py-3 text-sm font-semibold text-white disabled:opacity-60"
            disabled={busy}
          >
            <Send size={16} /> {busy ? "Running..." : "Run agent"}
          </button>
          {error ? <p className="text-sm text-red-700">{error}</p> : null}
          {response ? (
            <article className="border border-zinc-300 bg-white p-5">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-500">
                <Sparkles size={16} /> {response.model}
              </div>
              <p className="leading-7 text-zinc-800">{response.answer}</p>
            </article>
          ) : null}
        </form>

        <aside className="grid content-start gap-4">
          <div className="border border-zinc-300 bg-white p-5">
            <h2 className="font-semibold">Usage</h2>
            <div className="mt-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-zinc-500">This month</span>
                <span className="font-semibold">{stats.count} / {stats.limit}</span>
              </div>
              <div className="mt-2 h-2 w-full rounded-full bg-zinc-100">
                <div
                  className="h-2 rounded-full bg-zinc-950 transition-all"
                  style={{ width: `${Math.min((stats.count / stats.limit) * 100, 100)}%` }}
                />
              </div>
              {stats.count >= stats.limit && (
                <p className="mt-2 text-xs text-red-600">Limit reached — upgrade to Pro.</p>
              )}
            </div>
          </div>
          <div className="border border-zinc-300 bg-white p-5">
            <h2 className="font-semibold">Recent queries</h2>
            {stats.queries.length === 0 ? (
              <p className="mt-2 text-sm text-zinc-400">No queries yet.</p>
            ) : (
              <ul className="mt-3 grid gap-3">
                {stats.queries.map((q) => (
                  <li key={q.created_at} className="border-b border-zinc-100 pb-3 last:border-0 last:pb-0">
                    <p className="text-sm font-medium text-zinc-800 line-clamp-2">{q.prompt}</p>
                    {q.answer && (
                      <p className="mt-1 text-xs text-zinc-400 line-clamp-2">{q.answer}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </section>
    </Shell>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/auth" element={<AuthPage />} />
      <Route path="/auth/callback" element={<AuthCallback />} />
      <Route path="/dashboard" element={<Dashboard />} />
    </Routes>
  );
}
