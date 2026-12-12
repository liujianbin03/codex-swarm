# Swarm for Codex

[简体中文](README.md) · **English**　|　[Quick start](#quick-start) · [Workflow](#workflow) · [Run with agy](#run-with-agy) · [Example runs](#example-runs) · [v2.4](skills/swarm/SKILL.md)

Tell `$swarm` what you want to build. The coordinator tracks dependencies, gives each file one writer, and checks that the pieces work together. In approved projects, v2.4 automatically shares development work between Codex and agy. You can leave the worker count to Swarm.

Updating button labels in three files can go to Sol. Changing a single function to prevent double charges during concurrent retries calls for Astra Medium. **Swarm chooses a model based on what each change needs to get right.**

## Quick start

Send this prompt in a Codex client that supports subagents to install Swarm from `main`. You can use Codex alone without installing agy.

```text
$skill-installer Install https://github.com/liujianbin03/codex-swarm/tree/main/skills/swarm
```

Open a new chat in your project and start your request with `$swarm`. The skill runs only when explicitly invoked. If it doesn't appear in the skill list, restart Codex and try again.

```text
$swarm Fix duplicate messages after reconnect. Check the logs and replay logic
in parallel. Keep the old protocol working. Have an independent reviewer verify
the fix, then summarize the changes, test results, and any open issues.
```

## Workflow

```mermaid
flowchart TD
    A(["Pick ready tasks by dependency and file ownership"])
    A --> B["Terra<br/>Read-only search"]
    A --> C["Sol<br/>Routine code"]
    A --> D["Astra Medium<br/>Complex code"]
    A -.->|Approved and shareable| H["agy<br/>Standalone code or tests"]
    H --> I["Coordinator reviews patches"]
    H -.->|Failure or quota| J["Return unfinished work to Codex"]
    J --> E
    I --> E
    B --> E["Integrate, test, and review"]
    C --> E
    D --> E
    E -->|Dependencies met| A
    E -->|Defect| F["Owner fixes the issue"]
    F --> E
    E -->|Pass| G(["Report results and evidence"])
    classDef worker fill:#eaf2ff,stroke:#7092c5,color:#17335e
    classDef done fill:#def7ec,stroke:#4b9c80,color:#124735
    class B,C,D worker
    class G done
```

Swarm sets no fixed concurrency ceiling. Dependencies, conflicting writes, available host slots, machine load and service quotas determine how many tasks can run together. As soon as a module passes its checks, the coordinator can dispatch work that depends on it. If Sol uncovers a more complex constraint, the coordinator confirms Sol has stopped editing before a new Astra Medium agent takes over.

| Role | Target model | Typical work |
| --- | --- | --- |
| Coordination and architecture | `gpt-6.3-astra` | Define interfaces, split work, and resolve dependencies |
| Read-only search | `gpt-6.1-terra` | Locate code, analyze logs, and reconstruct timelines |
| Routine coding | `gpt-6.2-sol` | Follow existing patterns, add tests, and fix local defects |
| Complex coding | `gpt-6.3-astra` · **Medium** | Handle concurrency, idempotency, migrations, and consistency across modules |
| Independent review | `gpt-6.3-astra` | Reproduce bugs, probe edge cases, and verify fixes |

**When does a reviewer join?** If you request independent review or the task uses three or more workers across all stages, an agent who didn't implement the change verifies it. The owner fixes any defects, and the reviewer reruns the full set of acceptance checks for the task.

## Run with agy

Skip this step if you used the quick start above. For a first install from a local checkout, run these commands from the repository root. If you already have Swarm, check your local changes before updating.

```sh
dest="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$dest"
test ! -e "$dest/swarm" && cp -R skills/swarm "$dest/swarm"
```

This requires macOS or Linux, Python 3.10+, Git and a signed-in `agy` CLI. External tasks use agy's model and quota. **The first time a project needs agy, choose whether to share its selected inputs.** Allow the project, allow this request once, or keep the project on Codex alone. In approved projects, agy can start implementing independent modules from the first batch. Say `$swarm Use Codex only this time` to skip agy without changing your preference.

```text
$swarm Add net sales per channel, unique refunded order IDs, a running
balance and the highest-value order per channel to the order report.
Normalize channel names first and expose a summary function. Cover
empty input, negative amounts and ties.
```

In a temporary Python project, two `gpt-6.2-sol` tasks handled normalization and running balances. Three live agy tasks handled totals, refunds and peaks. With no worker count supplied, all five overlapped for about 8.87 seconds. The agy jobs used the CLI default and the responses did not identify the model. We then simulated a 429 rate limit. An idle Sol worker took over the summary function and kept all five completed modules.

**Data sharing**　The configured Antigravity service receives the task description and full contents of selected input and target files. Exclude credentials, raw production logs and restricted material. The coordinator checks inputs and reviews proposed patches. The bridge checks for changed inputs before dispatch and again before applying a patch. See the [guide to permissions, checks and recovery in Chinese](skills/swarm/references/agy.md).

## Example runs

Both examples ran in temporary Python projects with Codex CLI `0.177.1`. The first used Swarm v2.1 and the second used v2.2. We shortened the prompts for reuse and checked the models and reasoning settings against the execution records.

### 1. Analyze logs and write code in parallel

Save these five lines as `trace.log` and create an empty `errors.py` in the same directory.

```text
12:01 r1 500
12:02 r2 200
12:03 r1 502
12:04 r3 404
12:05 r4 503
```

```text
$swarm Have one agent read trace.log and identify all HTTP 5xx requests and
their timestamps. In parallel, have another implement failed_ids(lines) in
errors.py. Return unique request IDs in order of first 5xx occurrence and
skip malformed lines. Have an independent reviewer check against the log.
```

| Agent | Observed result |
| --- | --- |
| Terra · log search | Matched lines 1, 3, and 5. The ID `r1` appeared twice and `r4` once. |
| Sol · implementation | `failed_ids(lines)` returned `['r1', 'r4']`. |
| Astra · independent review | Verified the result against the log. Status code boundaries, duplicate IDs, empty input, and malformed lines all passed. |

### 2. Hand off one file from Sol to Astra Medium

Start `store.py` with the line `LABELS = {'new': '新建'}`. Save the follow-up requirement below as `next.txt` so the coordinator sees it only after the first stage.

```text
Keep the labels in store.py and implement a thread-safe Store.
put(key, version, value) accepts a newer version and returns True.
Return False for stale writes and identical replays. Raise ValueError
if the same version carries a different value. get(key) returns the
latest (version, value), or None if the key is missing.
```

Then send this request to Codex.

```text
$swarm Have one author add 'ok': '成功' to LABELS in store.py and verify it.
Only that author should then read next.txt, report the new requirement, and
stop editing. Wait for the report before assigning the next stage. Verify
concurrent reads and writes and check that both labels survive.
```

| Elapsed | Observed event |
| --- | --- |
| 0 s | Sol started the label change. |
| ~21 s | Sol verified both labels and stopped editing. |
| ~33 s | The coordinator reassessed the task. A new Astra Medium agent started work on the same file. |
| ~55 s | Astra preserved both labels. Version conflicts, replays, and concurrent reads and writes with eight threads all passed. |

Times are relative to the first author's start and describe this run only. The two authors never wrote to the file at the same time.

## Requirements and configuration

- Available models, concurrency limits, and reasoning settings depend on your client and account. You can name fallback models in your prompt. The skill cannot switch the model of an active chat and does not change global settings.
- The workflow draws on Antigravity Swarm. Only external tasks require the Antigravity CLI.

[Full instructions](skills/swarm/SKILL.md) · [Workspace isolation and recovery](skills/swarm/references/operations.md) · [Invocation policy](skills/swarm/agents/openai.yaml)
