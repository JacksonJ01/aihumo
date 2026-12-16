# AIHM Project Rulebook

Read this document before modifying any part of this workspace. It records the
owner's terminology, naming conventions, architecture decisions, and recurring
corrections. Treat it as the default project contract unless the owner gives a
newer, explicit instruction.

## Product names

- **AIHM Workspace** is the overall application hub. AIHM means **AI Human**
  and is pronounced like “AIM.” Display the written name as `AIHM Workspace`,
  never `AIM Workspace`, `AIHM Hub`, or `AIHuMo Workspace` unless quoting
  historical text.
- **AIHuMo Pipeline** is the movement-processing and annotation application.
  AIHuMo means **AI Human Movement**. Use `AIHuMo Pipeline` for the pipeline and
  its processing, annotation, alignment, graph, and movement-intelligence modes.
- The distinction is intentional: AIHM is the workspace; AIHuMo is the human-
  movement pipeline inside it.

## Canonical application baseline

- `AiHMapps/` is the canonical application tree and the baseline for future
  development. Place each application only in its owning folder there.
- `AiHMapps/INTEGRATION_MAP.md` defines application ownership and runtime/data
  flow. `AiHMapps/MIGRATION_MAP.md` defines the staged retirement of legacy
  source.
- `AiHMapps/APPLICATION_MAP.md` is the living purpose-to-source map for every
  AIHM Workspace application. Update its purpose, owner files, manifest, and
  test references whenever application ownership or behavior changes.
- `mainApp/` is legacy migration input, not an active development location.
  Do not add features there or launch canonical apps from its source modules.
- Preserve legacy processed data, reports, settings, models, recovery files,
  and other user-owned material until their canonical readers and paths have
  been verified. Do not delete a legacy folder wholesale to meet the source
  migration goal.
- Shared code has one authoritative implementation in `AiHMapps/shared/`.
  Application source should import shared interfaces rather than keep copied
  helpers.

## Identifier naming standard

The target style contains no owner-defined snake_case identifiers.

- Use **camelCase** for functions, methods, parameters, local variables,
  instance attributes, and module names.
- Use **PascalCase** for classes, dataclasses, exceptions, enums, module-level
  globals, and constants.
- Do not introduce new owner-defined names containing underscores.
- Do not use a leading underscore to mark private members. Use clear ownership,
  a narrow public interface, and documentation instead.
- Preserve product capitalization inside identifiers where practical, such as
  `AIHMWorkspaceController`, `openAIHMWorkspace`, `AIHuMoPipelineWindow`, and
  `aiHuMoPipelineWindow`.

### Required compatibility exceptions

Some underscores cannot be removed safely or are required by Python or an
external contract. Keep them only at a compatibility boundary:

- Python magic names such as `__init__`, `__name__`, and `__main__`.
- Required framework callbacks, protocol methods, third-party APIs, generated
  code, platform identifiers, and environment variables.
- Existing JSON keys, Parquet columns, SQLite columns, annotation fields,
  manifests, command-line flags, filenames, and recovery records when changing
  them would break saved work or external consumers.
- Temporary compatibility aliases during a versioned migration.

Do not silently rename a persisted field. Add a schema version, read both old
and new names, write the new form only after migration is supported, and test a
real legacy file. Existing underscore names are migration work, not permission
to add more.

## Whole-codebase naming migration

Convert existing identifiers incrementally by subsystem rather than with a
single blind replacement.

1. Inventory definitions, imports, callbacks, string-based Qt connections,
   serialization keys, tests, scripts, and packaging entry points.
2. Rename internal identifiers to camelCase or PascalCase.
3. Add narrow compatibility aliases where another subsystem or saved artifact
   still uses the old name.
4. Update imports and tests in the same change.
5. Run the focused subsystem tests, then the broader regression suite.
6. Remove an alias only after repository search confirms that nothing uses it
   and saved-data compatibility is preserved.

Never rename Python magic methods, external APIs, or persisted fields merely to
make a style check pass. Data integrity and recoverability take precedence.

## AIHuMo mode structure

- **Mode 0:** process one new video or a batch of session folders.
- **Mode 1:** single-video annotation or two-camera alignment/annotation.
- **Mode 2:** one Interactive Graph Viewer with two choices: 2D Graphs and 3D
  Graphs. Do not introduce “2A” or “2B” labels.
- **Mode 3:** retain Available Workspace until its replacement is approved.
- **Mode 4:** Movement Intelligence. Add Data and Compare / Quality Review live
  inside Mode 4. Do not add a separate Quality Review button below it.
- **Mode 5:** Record & Analyze and Run Model.
- Keep **Prepare Existing Recording** until the owner explicitly approves its
  removal.

On mode cards, one click selects the mode or submode and updates recent work.
Double-click or Enter opens a new workspace. Selecting another mode clears the
previous selection visibly.

## Processing and output safety

- Inspect existing architecture before editing; reuse working components.
- Mode 0 output is canonical and recoverable. Do not move it after completion.
- Organize new output beneath `AiHuMoPipeline/data/Mode0` through
  `AiHuMoPipeline/data/Mode5` by mode variant, participant,
  session, and video, using the logical pattern
  `mode{number}{variant}/{participant}/S####/V####`. Automatically allocate the
  next collision-free session and video identifiers. Preserve legacy discovery
  and resume support.
- In-progress Mode 0 work stays recoverable in its canonical processing
  location. Do not relocate completed data merely to make the folders look
  cleaner.
- Never overwrite human annotations, original recordings, raw landmarks, or
  completed outputs.
- Keep generated suggestions separate from accepted annotations.
- Use versioned, atomic output where practical and preserve completed work when
  cancellation, disk pressure, or a processing failure occurs.
- Do not change established JSON, Parquet, annotation, or manifest contracts
  without a documented migration and compatibility tests.

## Interface behavior

- The startup artwork must be the only visible window during startup. Show the
  AIHM Workspace only after the splash closes.
- Light/dark theme and settings must remain consistent across sub-apps.
- Setup belongs in AIHuMo Pipeline settings, not as an unsolicited AIHM
  Workspace startup popup.
- Keep video viewports bounded so portrait, landscape, single-camera, and
  two-camera media cannot push controls or annotation panels off screen.
- Preserve the temporal-annotation sliding panel unless a request explicitly
  changes it. Do not confuse it with the annotation editor menu.
- Center secondary windows on the active screen and size them proportionally;
  users must still be able to move and resize them.
- Keep Focus Mode artwork as the active Hub artwork system. Do not restore the
  retired Professional artwork selector without explicit approval.
- Keyboard handling must not close an app when Enter is pressed in a text
  field. Preserve fast keyboard navigation without stealing normal text input.
- Do not show obsolete session-default State, Exercise, Set, Last Rep, or Set
  Context controls in annotation workspaces; annotation data supplies context.
- Multi-camera alignment supports at most two aligned videos. Offer horizontal
  and vertical two-way splits, while keeping each viewport bounded.
- The Interactive Graph Viewer uses the readable scrollable multi-graph layout
  for Show All rather than compressing every trace into one small plot.
- The Hub carousel responds to intentional horizontal two-finger scrolling,
  explicit navigation, dragging, or edge hover. Ordinary pointer motion and a
  vertical mouse wheel must not move it.

## Annotation contract

- Keep activity, set, repetition, phase, form, and other annotations in a
  deterministic hierarchy. Sort contained child intervals before the next
  parent interval and use stable tie-breaking when boundaries match.
- Warn when an interval crosses a parent boundary instead of silently changing
  its meaning. Treat Other as independent when it cannot be nested safely.
- Activity intervals may use active, idle, or transition. Nested set,
  repetition, phase, and form annotations inherit active exercise context and
  must not offer misleading idle or transition choices.
- Single-frame boundaries are reserved for Form annotations. Store them as a
  point with identical start and end frame semantics, while retaining the
  owning repetition and phase context when available.
- Keep generated suggestions separate from accepted human annotations and
  preserve deterministic display ordering after save and reload.

## Change discipline

- Make the smallest coherent change that satisfies the request.
- Do not reinterpret an example as a required label or new mode.
- Preserve unrelated user work and avoid destructive repository operations.
- Diagnose before fixing. Distinguish implementation defects, missing assets,
  stale tests, and deliberate product changes.
- For UI work, test both the state model and the visible interaction.
- Update this rulebook when the owner corrects terminology, architecture, or
  workflow behavior so future changes use the latest decision.

