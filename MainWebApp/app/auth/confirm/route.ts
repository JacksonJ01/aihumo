import { createClient } from "@/lib/supabase/server";
import { profileDestination } from "@/lib/supabase/ensureProfile";
import { getSafeAppPath } from "@/lib/utils";
import type { EmailOtpType } from "@supabase/supabase-js";
import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const code = searchParams.get("code");
  const tokenHash = searchParams.get("token_hash");
  const type = searchParams.get("type") as EmailOtpType | null;
  const next = getSafeAppPath(searchParams.get("next")) ?? "/";
  const supabase = await createClient();
  const result = code
    ? await supabase.auth.exchangeCodeForSession(code)
    : tokenHash && type && ["signup", "email", "magiclink", "invite", "recovery", "email_change"].includes(type)
      ? await supabase.auth.verifyOtp({ type, token_hash: tokenHash })
      : null;
  if (!result) redirect("/auth/error?code=invalid-request");
  if (result.error || !result.data.user || !result.data.session) redirect("/auth/error?code=invalid-link");
  if (type === "recovery" || next === "/auth/update-password") redirect("/auth/update-password");
  redirect(await profileDestination(supabase, result.data.user, next));
}
