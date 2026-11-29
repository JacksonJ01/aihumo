# Shared components

This folder contains the small set of cross-app modules for settings, theme
styles, user-data paths, branding, and versioned data/output contracts.
Applications can import these public helpers. Shared modules must not import
private UI or business logic from an application.

## Check

Run the app-specific tests that exercise the shared behavior, followed by the
full repository test commands in the root README. User settings and runtime
outputs belong in the per-user data directory, never in Git.
