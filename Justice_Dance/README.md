# Justice Dance

Justice Dance is the movement game application in AIHM Workspace. It reads
AIHuMo processed feature files and adds rhythm, dance, and partner-sync
challenges without running pose detection again.

The game window and its active game catalog live in this folder. The reusable
feature-processing and game-scoring backend remains in `AIHuMo_Pipeline/src`.
Only Justice Dance is currently registered as a movement game.

## Start

From the `AIHMapps` folder, run:

```powershell
python Justice_Dance/main.py
```

## Check

```powershell
python -m pytest Justice_Dance/tests
```

User recordings, feature files, annotations, and game results stay in the
AIHuMo user-data locations and are excluded from Git.
