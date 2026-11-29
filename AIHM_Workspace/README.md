# AIHM Workspace

AIHM Workspace is the desktop launch page for the applications in `AIHMapps`.
It owns navigation, recent-app shortcuts, shared settings, and app guides. Each
application keeps its own source, tests, and data contract.

## Start

From the `AIHMapps` folder, run:

```powershell
python AIHM_Workspace/main.py
```

The Hub opens AIHuMo Pipeline, Justice Dance, the cognitive games, Space
Workspace, Historical Map, and Vide Code from their owning folders. Shared
preferences and path helpers live in the root `shared/` folder.

## Check the Hub

```powershell
python -m pytest AIHM_Workspace/tests
```

See [INTEGRATION_MAP.md](../INTEGRATION_MAP.md) for application links and
[MIGRATION_MAP.md](../MIGRATION_MAP.md) for the source retirement record.
