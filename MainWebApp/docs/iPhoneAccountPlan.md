# AIHuMo on iPhone and account setup

Review branch novaStudioWebOverhaul, starting at 957aa02. Keep the existing workout route and desktop layout. Use the phone browser for sign-in and the confirmation link. Never discard account or workout data to test signup.

## Sequence and acceptance

1. Trace the deployed public Supabase URL and auth settings. Check each table using schema columns with a zero-row limit. Distinguish schema reachability from permission to read another user's data.
2. Keep signup, password login and email links on trusted application origins. Retain bot protection and rate limits. Test pending confirmation, immediate sessions, a repeated login, expired links and missing profile rows. Never log tokens or email addresses.
3. Use the authenticated UUID as the sole owner key. Verify one profile and one preferences row, generate collision-safe names and preserve edits. Test a second user and denied cross-account writes in temporary PostgreSQL before any live migration.
4. Make navigation, signup, profile and the studio usable on narrow and landscape phones. Check safe areas, text entry, challenge width, video bounds, touch controls, graph layout and table scrolling. Preserve in-page state during navigation.
5. Run production build, type and lint checks, browser smoke tests and mobile WebKit checks. Prepare a branch preview. Separately verify phone mail delivery, link handling and protected data access with the actual account. A browser emulation cannot verify iOS Mail, the physical camera or provider delivery.
6. Roll back the app by selecting the prior preview. Database changes require a separate reviewed migration and pre-change schema snapshot. Do not run the full initialization script against populated production data.

## Table map and live schema check

| Page | Source | Owner or relation |
| --- | --- | --- |
| Account and profile | userProfiles, workoutPref | Auth UUID matches id and userID respectively |
| Browse and progress | programs, userPrograms, workoutSessions | Public catalog fields and owner-filtered program and session lists |
| Community | communityPosts, communityChallenges, communityPostReplies | Up to 30 recent replies for visible posts, show at most three per post when signed in |
| Friends | userFriends, friendConversations, friendMessage | Accepted friendships, conversation participants and recent message dates only |
| Notifications | notifications | Signed-in userID on read and update |

The deployed public endpoint accepted zero-row projections for all 12 tables. The live catalog uses created_at on programs and friendMessage, and porgramID on userPrograms. The program lists do not query these mismatched columns. Friend activity handles both timestamp spellings. Leave historical column names intact until a separately planned migration. This check does not establish live row policies, foreign keys, default values, constraints or trigger behavior.

## Reproduction and rollout

Run from MainWebApp with Node 24, the locked app dependencies and a separate QA directory. Set QA_DIR to its absolute path. Install @electric-sql/pglite@0.6.3 and playwright@1.66.1 there, then install WebKit with the Playwright CLI. Run the following in order.

1. Run `node --test tests/*.test.mjs` for the core tests and isolated auth handlers. The latter use simulated mail, session, bot checks and storage.
2. Run `node tests/profileDatabase.mjs` for isolated PostgreSQL with a minimal auth schema. Tests cover existing users, trigger inserts, repeated migration, profile edits, two identities and access policies. No external account or live database is used.
3. Run `npm run build`, then `npm run start -- -H 127.0.0.1 -p 3077`. Run `node tests/phoneWebkit.mjs` on the same machine. HTTP loopback tests omit the HTTPS upgrade directive for local resources only. Production keeps that policy. Set STUDIO_URL to the local /workouts/annotation URL for `node tests/studio-browser-smoke.mjs` with Chrome installed.
4. For a live rollout, check the target's email provider, allowed /auth/confirm URLs, Turnstile hostnames, existing auth triggers, primary keys, grants and owner policies. Apply supabase/migrations/20261220190000WorkoutProfiles.sql only after those checks and a backup. It also revokes the legacy caller-supplied profile function. Confirm other clients are off it. Never expose an admin key in a browser.
5. Start in Safari and sign in before opening unsaved local media. For new users, enter a display name, email and password and open the confirmation in the same browser. For existing accounts, sign in by password or request a sign-in link. Verify profile edits survive signing out and back in. Sign in with a second test identity to check isolation. Verify recording permission and playback on the phone.

The connected management account could not open the website database. Live database migration, signup mail delivery and device verification remain separate checks.
