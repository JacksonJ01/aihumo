# Space Workspace

Space Workspace owns the Space Explorer and Space Simulation experiences. Its
search, simulation, and visualization code is kept separate from AIHuMo
movement processing and the AIHM launcher.

The AIHM Workspace opens this app from its own entry point. Shared preferences
are imported from the repository-level `shared/` package.

## Check

```powershell
python -m pytest Space_Workspace/tests
```

See `codebase.json` for the current category inventory. Downloaded observation
data and experiment outputs are local data and must remain outside Git.
