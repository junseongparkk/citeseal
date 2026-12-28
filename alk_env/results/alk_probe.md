# ALK package probe (agent-learning-kit 0.3.8)

Checked locally on 2026-12-28 in the `alk_env/` folder.

## Install

- Virtual environment: `alk_env/.venv`, Python 3.12.16, created with `python3 -m venv .venv`
- Install command: `pip install agent-learning-kit==0.3.8` inside the virtual environment
- Result: installed, `agent-learning-kit 0.3.8`, 135 distributions in the venv, 1.2 GB on disk
- Notable resolved packages: claude-agent-sdk 0.2.205, google-adk 2.7.1, litellm 1.115.1,
  gepa 0.1.4, optuna 5.1.0, pandas 3.1.2, numpy 2.5.5, openai 3.76.1, pydantic 2.14.4,
  SQLAlchemy 2.1.10, fi-instrumentation-otel 1.5.2
- Console scripts provided by the wheel: `agent-learn`, `alk`, `alk-harness-sandbox`,
  `alk-harness-worker`

## Environment note

The first install attempt failed with `OSError: [Errno 28] No space left on device`
because the build machine mounted `/tmp` as a 128 MB tmpfs and pip unpacked into it.
Setting `TMPDIR` to a folder on a larger disk made the install succeed.
This is a local tmpfs limit, not an ALK package defect.

## Compatibility probe (all offline, no API key)

- `import fi.alk` and `importlib.metadata.version("agent-learning-kit")` -> 0.3.8
- `fi.alk.harness.releases`, `fi.alk.harness.world.snapshot`, `fi.alk.harness.world.runtime`,
  `fi.alk.harness.catalogue`, `fi.alk.harness.folder`, `fi.alk.harness.checks`,
  `fi.alk.harness.prove` import and run without network
- `python -m fi.alk.harness --help` lists the staged commands (understand, build,
  environment, scenarios, live, run, simulate, auto, author, chat)
- The prototype uses only the offline parts of ALK:
  - `GeneratedWorld` + `world.put` / `world.call` (the `EnvironmentAdapter` contract:
    `reset`, `observe`, `handle_tool_call`)
  - `snapshot.save` / `snapshot.restore`
  - `seal_environment_release` / `seal_suite_release` / `load_*_release`
  - `write_folder` / `read_folder` / `apply_setup` / `check_ready`
  - `run_check` / `reference_of` / `prove` / `run_world_check`
- Not run (honest limits):
  - The conversational harness stages (`agent-learn harness understand/build/run/live/chat`)
    need a model credential (Vertex AI service account or similar) and the `claude` CLI
    binary for the Claude Agent SDK. Both are absent here (`claude: not found`, no
    GOOGLE_APPLICATION_CREDENTIALS / OPENAI_API_KEY / FI_API_KEY in the environment), so
    no model call was made and the conversational loop was not exercised.
  - No hosted upload / platform registration of the sealed release was attempted
    (out of scope: local verification only, no push or submission).
  - The suite was sealed against SQLite only. ALK's PostgreSQL proof (`--postgres-dsn`)
    was not run because no PostgreSQL server is available here. The hosted release path
    may require that proof; the schema uses standard SQLite SQL that PostgreSQL accepts
    apart from `?` placeholders in handler SQL (ALK's PostgreSQL path translates or
    requires its own check; not verified here).

## Sealed outputs (produced by build_release.py)

- Environment digest: `sha256:60d68da96d2afa28da64e898eb44d708728e1e51689c1df176b17febe1cae497`
- Suite digest: `sha256:1111088f2c3c888970664f73b30768d16657b25dc8565a1e40bf01ab2cd49cec`
  (digests are rewritten on every rebuild; see `build/release_info.json` for the current values)
- CLI smoke check: `.venv/bin/agent-learn --help` exits 0 and prints the command list
