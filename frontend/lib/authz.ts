import { createSupabaseServerClient } from "./supabase-server";

export async function requireAdmin() {
  const supabase = await createSupabaseServerClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return { supabase, user: null, isAdmin: false };
  // Use the security-definer RPC so admin membership is checked safely even
  // when the admins table is protected by row-level security.
  const { data: adminResult } = await supabase.rpc("is_admin");
  return { supabase, user, isAdmin: adminResult === true };
}
