# Vide Code

Vide Code helps a learner study a selected project by exploring its source,
filtering symbols, and reconstructing small functions against behavior tests.
It stores an index of code structure, not a replacement copy of the project.

## Prepare a project

1. Give `codebase_template.json` and the project to an AI coding assistant.
2. Ask it to fill the template with project-relative file paths, grouped by
   application concerns such as entry points, interface, processing, storage,
   security, tests, and documentation. Keep unused categories empty.
3. Save the result as `codebase.json` in the project folder. Review paths and
   exclude generated files, local data, credentials, and machine-specific
   settings.
4. In Vide Code, choose the project folder and its project-specific
   `codebase.json`, then scan. The general template is not the project manifest.

The app can also scan a folder without a manifest. In that case, it discovers
supported file types itself. Python uses AST-based indexing; other parsers are
selected from file extensions. Source files are read for learning and are not
rewritten by a scan.

## Generated records

Scan indexes, saved project profiles, and learning attempts are stored in the
user's local AIHuMo data directory. The existing `vibedev` storage folder name
is retained as a compatibility path so earlier study records remain readable.
These records and project-specific manifests may contain private structure and
are excluded from the public repository.

## Check

```powershell
python -m pytest Vide_Code/tests
```
