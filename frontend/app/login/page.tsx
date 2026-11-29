"use client";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "../../lib/supabase-browser";

export default function LoginPage() {
  const router = useRouter(); const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [displayName, setDisplayName] = useState(""); const [message, setMessage] = useState(""); const [error, setError] = useState(""); const [loading, setLoading] = useState(false);
  async function submit(e: FormEvent) { e.preventDefault(); setLoading(true); setError(""); setMessage(""); const supabase = createSupabaseBrowserClient();
    if (mode === "signin") { const { error } = await supabase.auth.signInWithPassword({ email, password }); if (error) setError(error.message); else { const next = new URLSearchParams(window.location.search).get("next") || "/dashboard"; router.push(next); } }
    else { const { data, error } = await supabase.auth.signUp({ email, password, options: { data: { display_name: displayName } } }); if (error) setError(error.message); else if (data.user && data.session) { await supabase.from("profiles").upsert({ id: data.user.id, email, display_name: displayName }); router.push("/dashboard"); } else setMessage("Account created. Check your email, then sign in."); }
    setLoading(false);
  }
  return <main className="shell auth-shell"><section className="auth-card"><div className="brand">FRAG <span>DRAFT V</span></div><div className="kicker">BGMI fantasy community arena</div><h1>{mode === "signin" ? "Welcome back." : "Join the arena."}</h1><p>{mode === "signin" ? "Sign in to manage squads and enter live rounds." : "Create an account to build teams and compete."}</p><form onSubmit={submit}>{mode === "signup" && <input required minLength={2} placeholder="Display name" value={displayName} onChange={e => setDisplayName(e.target.value)} />}<input required type="email" placeholder="Email" value={email} onChange={e => setEmail(e.target.value)} /><input required minLength={8} type="password" placeholder="Password" value={password} onChange={e => setPassword(e.target.value)} /><button className="button" disabled={loading}>{loading ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}</button></form>{error && <p className="error">{error}</p>}{message && <p className="success">{message}</p>}<button className="text-button" onClick={() => { setMode(mode === "signin" ? "signup" : "signin"); setError(""); }}>{mode === "signin" ? "Need an account? Create one" : "Already registered? Sign in"}</button></section></main>;
}
