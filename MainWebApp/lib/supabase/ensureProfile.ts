import type { SupabaseClient, User } from "@supabase/supabase-js";

// The auth trigger normally provisions both rows. Repair older accounts using
// the signed-in session and owner policies, never a privileged client.
export async function ensureProfile(client: SupabaseClient, user: User) {
  if (!user.email) throw new Error("Missing authenticated email");
  const id = user.id;
  const [profile, preferences] = await Promise.all([
    client.from("userProfiles").select("displayName").eq("id", id).maybeSingle(),
    client.from("workoutPref").select("userID").eq("userID", id).maybeSingle(),
  ]);
  if (profile.error || preferences.error) throw profile.error || preferences.error;

  let row = profile.data;
  if (!row) {
    const metadata = user.user_metadata ?? {};
    const displayName = String(metadata.displayName ?? "").trim().slice(0, 60) || "Athlete";
    const userName = "athlete" + id.replaceAll("-", "");
    const result = await client.from("userProfiles").upsert({
      id, email: user.email, displayName, userName,
      primaryGoal: "", weeklyGoal: 0, focus: "General", expLevel: "Beginner", city: "", bio: "",
    }, { onConflict: "id", ignoreDuplicates: true });
    if (result.error) throw result.error;
    const verified = await client.from("userProfiles").select("displayName").eq("id", id).single();
    if (verified.error) throw verified.error;
    row = verified.data;
  }
  if (!preferences.data) {
    const result = await client.from("workoutPref").upsert({
      userID: id, camEnabled: true, audioEnabled: false, timePref: "Evenings", recoveryDay: "Sunday",
    }, { onConflict: "userID", ignoreDuplicates: true });
    if (result.error) throw result.error;
    const verified = await client.from("workoutPref").select("userID").eq("userID", id).single();
    if (verified.error) throw verified.error;
  }
  return Boolean(row.displayName?.trim());
}

export async function profileDestination(client: SupabaseClient, user: User, next: string) {
  try {
    const complete = await ensureProfile(client, user);
    return complete ? next : "/profile?required=displayName&next=" + encodeURIComponent(next);
  } catch (error) {
    console.error("[auth] Profile setup failed", (error as { code?: string })?.code ?? "unknown");
    return "/auth/error?code=profile-init-failed";
  }
}
