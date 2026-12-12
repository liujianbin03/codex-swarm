# Swarm for Codex

[简体中文](README.md) · **English**　|　[Quick start](#quick-start) · [Workflow](#workflow) · [Example runs](#example-runs) · [v2.2](https://github.com/liujianbin03/codex-swarm/releases/tag/v2.2)

Use `$swarm` to split a development task across Codex agents. The coordinator picks a model for each assignment, gives each file one writer, and checks that the pieces work together.

Updating button labels in three files can go to Sol. Changing a single function to prevent double charges during concurrent retries calls for Astra Medium. **Swarm chooses a model based on what each change needs to get right.**

## Quick start

In a Codex client that supports subagents, send this prompt to install [v2.2](https://github.com/liujianbin03/codex-swarm/tree/v2.2/skills/swarm).

```text
$skill-installer Install https://github.com/liujianbin03/codex-swarm/tree/v2.2/skills/swarm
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
    A(["Assign tasks and file owners"])
    A --> B["Terra<br/>Read-only search"]
    A --> C["Sol<br/>Routine code"]
    A --> D["Astra Medium<br/>Complex code"]
    B --> E["Integrate, test, and review"]
    C --> E
    D --> E
    E -->|Defect| F["Owner fixes the issue"]
    F --> E
    E -->|Pass| G(["Report results and evidence"])
    classDef worker fill:#eaf2ff,stroke:#7092c5,color:#17335e
    classDef done fill:#def7ec,stroke:#4b9c80,color:#124735
    class B,C,D worker
    class G done
```

The coordinator starts only the roles a task needs. Independent assignments can run in parallel, but only one agent writes to a given file at a time. If Sol uncovers a more complex constraint, the coordinator confirms Sol has stopped editing before a new Astra Medium agent takes over.

| Role | Target model | Typical work |
| --- | --- | --- |
| Coordination and architecture | `gpt-6.3-astra` | Define interfaces, split work, and resolve dependencies |
| Read-only search | `gpt-6.1-terra` | Locate code, analyze logs, and reconstruct timelines |
| Routine coding | `gpt-6.2-sol` | Follow existing patterns, add tests, and fix local defects |
| Complex coding | `gpt-6.3-astra` · **Medium** | Handle concurrency, idempotency, migrations, and consistency across modules |
| Independent review | `gpt-6.3-astra` | Reproduce bugs, probe edge cases, and verify fixes |

**When does a reviewer join?** If you request independent review or the task uses three or more workers across all stages, an agent who didn't implement the change verifies it. The owner fixes any defects, and the reviewer reruns the full set of acceptance checks for the task.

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
- Inspired by Antigravity Swarm, this skill uses native Codex subagents and messaging. It requires no Antigravity installation and does not include its message board or background monitor.

[Full instructions](skills/swarm/SKILL.md) · [Workspace isolation and recovery](skills/swarm/references/operations.md) · [Invocation policy](skills/swarm/agents/openai.yaml)
