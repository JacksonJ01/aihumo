"use server";

import { profileDestination } from "@/lib/supabase/ensureProfile";
import { headers } from "next/headers";
import { redirect } from "next/navigation";

import {
  type AuthActionState,
  getAuthActionMessage,
  isValidEmail,
  normalizeEmail,
  validatePassword,
} from "@/lib/auth-form";
import { consumeRateLimit } from "@/lib/rate-limit";
import { createClient } from "@/lib/supabase/server";
import { verifyTurnstileToken } from "@/lib/turnstile";
import { getMissingSupabaseEnvVars, getSafeAppPath, hasEnvVars } from "@/lib/utils";

const DEFAULT_ERROR_MESSAGE = "Authentication is temporarily unavailable.";

function getRequestIp(headerStore: Headers) {
  return (
    headerStore.get("x-forwarded-for")?.split(",")[0]?.trim() ||
    headerStore.get("x-real-ip") ||
    "unknown"
  );
}

function getBaseUrl(headerStore: Headers) {
  const host = headerStore.get("host");
  if (process.env.VERCEL_ENV === "preview" && host &&
      [process.env.VERCEL_URL, process.env.VERCEL_BRANCH_URL].includes(host)) {
    return "https://" + host;
  }
  const configured = process.env.NEXT_PUBLIC_SITE_URL || process.env.SITE_URL;
  if (configured) return new URL(configured).origin;
  if (host && /^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host)) return "http://" + host;
  throw new Error("Application URL is not configured.");
}

function getRateLimitMessage(retryAfterMs: number) {
  const retryAfterSeconds = Math.max(Math.ceil(retryAfterMs / 1000), 1);
  return `Too many attempts. Try again in ${retryAfterSeconds} seconds.`;
}

function normalizePostAuthPath(pathname: string | null | undefined) {
  const safePath = getSafeAppPath(pathname);

  if (!safePath || safePath === "/protected") {
    return "/";
  }

  return safePath;
}

function getUpdatePasswordErrorMessage(error: unknown) {
  if (
    error &&
    typeof error === "object" &&
    "message" in error &&
    typeof error.message === "string" &&
    error.message.toLowerCase().includes("auth session missing")
  ) {
    return "Your password reset session expired or is invalid. Open the latest reset email and try again.";
  }

  return getAuthActionMessage("update-password");
}

async function enforceTurnstile(formData: FormData, headerStore: Headers) {
  const verification = await verifyTurnstileToken(
    String(formData.get("cf-turnstile-response") ?? "").trim(),
    getRequestIp(headerStore),
  );

  if (!verification.success) {
    return {
      status: "error",
      message: verification.message ?? DEFAULT_ERROR_MESSAGE,
    } satisfies AuthActionState;
  }

  return null;
}

function ensureAuthConfigured() {
  if (!hasEnvVars) {
    const missing = getMissingSupabaseEnvVars();

    return {
      status: "error",
      message: `Authentication is not configured for this deployment. Missing environment variables: ${missing.join(", ")}.`,
    } satisfies AuthActionState;
  }

  return null;
}

export async function loginAction(
  _previousState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const headerStore = await headers();
  const nextPath = normalizePostAuthPath(String(formData.get("next") ?? "").trim());
  const email = normalizeEmail(String(formData.get("email") ?? ""));
  const password = String(formData.get("password") ?? "");
  const byLink = formData.get("method") === "link";
  if (!isValidEmail(email)) return { status: "error", message: "Enter a valid email address." };
  if (!byLink && !password) return { status: "error", message: "Enter your password." };

  const authConfigError = ensureAuthConfigured();

  if (authConfigError) {
    return authConfigError;
  }

  const supabase = await createClient();

  const rateLimit = consumeRateLimit({
    key: `login:${getRequestIp(headerStore)}:${email}`,
    limit: 5,
    windowMs: 60_000,
  });

  if (!rateLimit.ok) {
    return { status: "error", message: getRateLimitMessage(rateLimit.retryAfterMs) };
  }

  const turnstileError = await enforceTurnstile(formData, headerStore);

  if (turnstileError) {
    return turnstileError;
  }

  if (byLink) {
    const callback = new URL("/auth/confirm", getBaseUrl(headerStore));
    callback.searchParams.set("next", nextPath);
    const { error } = await supabase.auth.signInWithOtp({
      email, options: { shouldCreateUser: false, emailRedirectTo: callback.toString() },
    });
    if (error?.status === 429) return { status: "error", message: "Please wait a minute before requesting another email." };
    if (error && error.code !== "otp_disabled" && error.code !== "signup_disabled") {
      return { status: "error", message: "We couldn't request a sign-in link. Try your password or sign up." };
    }
    return { status: "success", message: "If you have an account, check your inbox. Open the latest link in this browser." };
  }

  const { data, error } = await supabase.auth.signInWithPassword({ email, password });
  if (error || !data.user || !data.session) {
    return { status: "error", message: getAuthActionMessage("login") };
  }
  redirect(await profileDestination(supabase, data.user, nextPath));
}

export async function signUpAction(
  _previousState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const headerStore = await headers();
  const email = normalizeEmail(String(formData.get("email") ?? ""));
  const password = String(formData.get("password") ?? "");
  const repeatPassword = String(formData.get("repeat_password") ?? "");

  if (!isValidEmail(email)) {
    return { status: "error", message: "Enter a valid email address." };
  }

  const passwordValidationMessage = validatePassword(password);

  if (passwordValidationMessage) {
    return { status: "error", message: passwordValidationMessage };
  }

  if (password !== repeatPassword) {
    return { status: "error", message: "Passwords do not match." };
  }

  const displayName = String(formData.get("displayName") ?? "").trim().slice(0, 60);
  if (!displayName) return { status: "error", message: "Enter a display name." };
  // Private profiles cannot be searched before signup. Avoid collisions even
  // when multiple people use the same display name or email prefix.
  const profileSeed = { userName: "athlete" + crypto.randomUUID().replaceAll("-", ""), displayName };
  const nextPath = normalizePostAuthPath(String(formData.get("next") ?? ""));

  const authConfigError = ensureAuthConfigured();

  if (authConfigError) {
    return authConfigError;
  }

  const supabase = await createClient();

  const rateLimit = consumeRateLimit({
    key: `signup:${getRequestIp(headerStore)}:${email}`,
    limit: 3,
    windowMs: 10 * 60_000,
  });

  if (!rateLimit.ok) {
    return { status: "error", message: getRateLimitMessage(rateLimit.retryAfterMs) };
  }

  const turnstileError = await enforceTurnstile(formData, headerStore);

  if (turnstileError) {
    return turnstileError;
  }

  const { data, error } = await supabase.auth.signUp({
    email,
    password,
    options: {
      emailRedirectTo: new URL("/auth/confirm?next=" + encodeURIComponent(nextPath), getBaseUrl(headerStore)).toString(),
      data: profileSeed,
    },
  });

  if (error) {
    console.error("[auth] Signup failed", error.code);
    return { status: "error", message: error.status === 429
      ? "Please wait before trying again. Check your inbox for a confirmation email."
      : getAuthActionMessage("signup") };
  }
  if (data.session && data.user) {
    redirect(await profileDestination(supabase, data.user, nextPath));
  }
  redirect("/auth/sign-up-success");
}

export async function forgotPasswordAction(
  _previousState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const headerStore = await headers();
  const email = normalizeEmail(String(formData.get("email") ?? ""));

  if (!isValidEmail(email)) {
    return { status: "error", message: "Enter a valid email address." };
  }

  const authConfigError = ensureAuthConfigured();

  if (authConfigError) {
    return authConfigError;
  }

  const rateLimit = consumeRateLimit({
    key: `forgot-password:${getRequestIp(headerStore)}:${email}`,
    limit: 3,
    windowMs: 15 * 60_000,
  });

  if (!rateLimit.ok) {
    return { status: "error", message: getRateLimitMessage(rateLimit.retryAfterMs) };
  }

  const turnstileError = await enforceTurnstile(formData, headerStore);

  if (turnstileError) {
    return turnstileError;
  }

  const supabase = await createClient();
  const { error } = await supabase.auth.resetPasswordForEmail(email, {
    redirectTo: new URL("/auth/confirm?next=/auth/update-password", getBaseUrl(headerStore)).toString(),
  });

  if (error) {
    console.error("[auth] resetPasswordForEmail failed", error.code);
    return { status: "error", message: getAuthActionMessage("forgot-password") };
  }

  return {
    status: "success",
    message:
      "If an account exists for that email address, a reset link has been sent.",
  };
}

export async function updatePasswordAction(
  _previousState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const headerStore = await headers();
  const password = String(formData.get("password") ?? "");
  const repeatPassword = String(formData.get("repeat_password") ?? "");
  const passwordValidationMessage = validatePassword(password);

  if (passwordValidationMessage) {
    return { status: "error", message: passwordValidationMessage };
  }

  if (password !== repeatPassword) {
    return { status: "error", message: "Passwords do not match." };
  }

  const authConfigError = ensureAuthConfigured();

  if (authConfigError) {
    return authConfigError;
  }

  const rateLimit = consumeRateLimit({
    key: `update-password:${getRequestIp(headerStore)}`,
    limit: 5,
    windowMs: 10 * 60_000,
  });

  if (!rateLimit.ok) {
    return { status: "error", message: getRateLimitMessage(rateLimit.retryAfterMs) };
  }

  const turnstileError = await enforceTurnstile(formData, headerStore);

  if (turnstileError) {
    return turnstileError;
  }

  const supabase = await createClient();
  const { error } = await supabase.auth.updateUser({ password });

  if (error) {
    console.error("[auth] updateUser password failed", { error });
    return { status: "error", message: getUpdatePasswordErrorMessage(error) };
  }

  redirect("/protected");
}

export async function logoutAction() {
  if (hasEnvVars) {
    const supabase = await createClient();
    await supabase.auth.signOut();
  }

  redirect("/auth/login");
}