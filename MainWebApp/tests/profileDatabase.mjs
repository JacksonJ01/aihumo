import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
const { PGlite } = createRequire(resolve(process.env.QA_DIR || ".", "package.json"))("@electric-sql/pglite");
const db = new PGlite();
const idA = "aaaa0000-0000-4000-b000-000000000001";
const idB = "aaaa0000-0000-4000-b000-000000000002";
const read = file => readFileSync(file, "utf8").replace("create extension if not exists \"pgcrypto\";", "");
const rows = async sql => (await db.query(sql)).rows;
try {
  await db.exec(`
    create role anon;
    create role authenticated;
    create schema auth;
    grant usage on schema auth to authenticated;
    create table auth.users(id uuid primary key, email text, raw_user_meta_data jsonb);
    create function auth.uid() returns uuid language sql as $$ select '${idA}'::uuid $$;
    create function auth.jwt() returns jsonb language sql as $$ select '{"email":"same@example.org"}'::jsonb $$;
    create function auth.role() returns text language sql as $$ select current_user::text $$;
    insert into auth.users values ('${idA}', 'same@example.org', '{"displayName":"Alex"}');
  `);
  await db.exec(read("supabase/schema.sql"));
  const migration = read("supabase/migrations/20261220190000WorkoutProfiles.sql");
  await db.exec(`
    update public."userProfiles" set "displayName"='Edited', "focus"='Strength';
    update public."workoutPref" set "camEnabled"=false;
    insert into auth.users values ('${idB}', 'same@example.net', '{"displayName":"Alex","userName":"identical"}');
  `);
  await db.exec(migration);
  const profiles = await rows('select * from public."userProfiles" order by id');
  assert.equal(profiles.length,2);
  assert.equal(profiles[0].displayName,'Edited');
  assert.equal(profiles[0].focus,'Strength');
  assert.equal(profiles[1].displayName,'Alex');
  assert.notEqual(profiles[0].userName,profiles[1].userName);
  assert.equal((await rows('select * from public."workoutPref"')).length,2);
  await db.exec("set role authenticated");
  assert.equal((await rows('select * from public."userProfiles"')).length,1);
  assert.deepEqual(await rows('select "camEnabled" from public."workoutPref"'),[{camEnabled:false}]);
  assert.equal((await rows(`update public."userProfiles" set "bio"='mine' returning id`)).length,1);
  await assert.rejects(db.exec(`update public."userProfiles" set email='wrong@example.org'`), /row-level security/);
  await db.exec('set role anon');
  await assert.rejects(db.exec('select * from public."userProfiles"'), /permission denied/);
  console.log("Passed signup, backfill, replay, profile edits, preference retention, owner isolation and anonymous denial.");
} finally { await db.close(); }
