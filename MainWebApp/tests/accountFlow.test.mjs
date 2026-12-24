import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import ts from "typescript";

// Exercise the real server actions with transport, cookies and redirects isolated.
function fixture() {
  const user = { id: "00000000-0000-4000-8000-000000000001", email: "test@example.org", user_metadata: { displayName: "Reviewer" } };
  const state = { user, session: null, records: {}, calls: [], badLink: false, deny: false };
  const auth = async payload => {
    state.calls.push(payload);
    return { error: state.badLink ? { code: "invalid" } : null, data: { user, session: state.session } };
  };
  const client = {
    auth: { signUp: auth, signInWithPassword: auth, signInWithOtp: auth, exchangeCodeForSession: auth, verifyOtp: auth },
    from(table) {
      return {
        select() { return this; },
        eq(column, id) { assert.equal(id, user.id); return this; },
        maybeSingle() { return { data: state.records[table] ?? null }; },
        single() { return this.maybeSingle(); },
        upsert(row, options) {
          assert.equal(options.ignoreDuplicates, true);
          if (state.deny) return { error: { code: "42501" } };
          state.records[table] ??= row;
          return {};
        }
      };
    },
  };
  const mocks = {
    "next/headers": { headers: async () => new Headers({ host: "review.example.org", "x-forwarded-host": "untrusted.example.com" }) },
    "next/navigation": { redirect: target => { throw Object.assign(new Error("redirect"), {target}); } },
    "@/lib/rate-limit": { consumeRateLimit: () => ({ok:true}) },
    "@/lib/turnstile": { verifyTurnstileToken: async () => ({success:true}) },
    "@/lib/supabase/server": { createClient: async () => client },
  };
  const env = { VERCEL_ENV: "preview", VERCEL_URL:"review.example.org", NEXT_PUBLIC_SITE_URL:"https://main.example.org",
    NEXT_PUBLIC_SUPABASE_URL: "https://local.example.org", NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY:"test" };
  const require = createRequire(import.meta.url);
  function load(file) {
    const source = readFileSync(file, "utf8");
    const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } });
    const exports = {};
    new Function("require","exports","process", outputText)(name => mocks[name] ?? require(name), exports, {env});
    return exports;
  }
  for (const path of ["utils","auth-form","supabase/ensureProfile"]) mocks["@/lib/"+path] = load("lib/"+path+".ts");
  const form = new FormData();
  for (const [key,value] of Object.entries({ email:user.email, displayName:"Reviewer", password:"TestPassword1", repeat_password:"TestPassword1", next:"/workouts/annotation" })) form.set(key,value);
  return { state, form, ...load("app/auth/actions.ts"), ...load("app/auth/confirm/route.ts") };
}

test("pending signup defers writes and confirmation repairs only missing rows", async () => {
  const { state, form, signUpAction, loginAction, GET } = fixture();
  await assert.rejects(signUpAction({},form), { target:"/auth/sign-up-success" });
  assert.deepEqual(state.records,{});
  const link = new URL(state.calls[0].options.emailRedirectTo);
  assert.equal(link.origin,"https://review.example.org");
  assert.equal(link.searchParams.get("next"),"/workouts/annotation");
  state.session = {};
  await assert.rejects(GET({url:link.href+"&code=sample"}),{target:"/workouts/annotation"});
  assert.equal(state.records.userProfiles.id,state.user.id);
  assert.equal(state.records.workoutPref.userID,state.user.id);
  state.records.userProfiles.displayName="Edited";
  state.records.workoutPref.camEnabled=false;
  await assert.rejects(loginAction({},form),{target:"/workouts/annotation"});
  assert.equal(state.records.userProfiles.displayName,"Edited");
  assert.equal(state.records.workoutPref.camEnabled,false);
});
test("immediate sessions land in app and unsafe redirects stay local", async () => {
  const { state, form, signUpAction } = fixture();
  state.session = {};
  form.set("next","//other.example");
  await assert.rejects(signUpAction({},form),{target:"/"});
  assert.equal(state.records.userProfiles.displayName,"Reviewer");
});
test("passwordless login cannot create an account, bad links and profile errors stay visible", async () => {
  const { state, form, loginAction, GET } = fixture();
  form.set("method","link"); form.delete("password");
  assert.equal((await loginAction({},form)).status,"success");
  assert.equal(state.calls[0].options.shouldCreateUser,false);
  state.badLink=true;
  await assert.rejects(GET({url:"https://review.example.org/auth/confirm?code=expired"}),{target:"/auth/error?code=invalid-link"});
  state.badLink=false; state.session={}; state.deny=true;
  await assert.rejects(GET({url:"https://review.example.org/auth/confirm?type=signup&token_hash=sample"}),{target:"/auth/error?code=profile-init-failed"});
});
