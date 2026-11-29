"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "../lib/supabase-browser";
export default function RealtimeRefresh() { const router = useRouter(); useEffect(() => { const supabase = createSupabaseBrowserClient(); const channel = supabase.channel("frag-draft-live").on("postgres_changes", { event: "*", schema: "public", table: "app_state" }, () => router.refresh()).on("postgres_changes", { event: "*", schema: "public", table: "team_entries" }, () => router.refresh()).subscribe(); return () => { supabase.removeChannel(channel); }; }, [router]); return null; }
