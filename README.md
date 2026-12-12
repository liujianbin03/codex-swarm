# Swarm for Codex

**简体中文** · [English](README.en.md)　|　[快速开始](#快速开始) · [工作流程](#工作流程) · [实跑示例](#实跑示例) · [v2.2](https://github.com/liujianbin03/codex-swarm/releases/tag/v2.2)

用 `$swarm` 把一个开发需求拆成可以并行的任务。协调者为每项任务选择模型、划定文件修改范围，再把各项结果放在一起验收。

例如，改三个文件里的按钮文案可以交给 Sol。只改一个函数，但要保证并发重试不重复扣款，就交给 Astra Medium。**Swarm 按每项工作的实际难度选择模型。**

## 快速开始

在支持子智能体的 Codex 环境中，把下面这行发给 Codex，安装 [v2.2](https://github.com/liujianbin03/codex-swarm/tree/v2.2/skills/swarm)。

```text
$skill-installer 请安装 https://github.com/liujianbin03/codex-swarm/tree/v2.2/skills/swarm
```

在项目里新开对话，输入 `$swarm` 和任务。技能仅在显式调用时启用。若未出现在技能列表中，重启 Codex 后再试。

```text
$swarm 修复断线重连后消息重复显示的问题。并行检查日志和消息重放逻辑，
保留旧协议兼容性。安排独立复核，最后列出改动、验证结果和未解决的问题。
```

## 工作流程

```mermaid
flowchart TD
    A(["协调者分配任务和文件"])
    A --> B["Terra<br/>只读检索"]
    A --> C["Sol<br/>常规编码"]
    A --> D["Astra Medium<br/>复杂编码"]
    B --> E["集成改动、测试与复核"]
    C --> E
    D --> E
    E -->|发现问题| F["负责人修复"]
    F --> E
    E -->|验收通过| G(["交付结果和证据"])
    classDef worker fill:#eaf2ff,stroke:#7092c5,color:#17335e
    classDef done fill:#def7ec,stroke:#4b9c80,color:#124735
    class B,C,D worker
    class G done
```

协调者只启动任务需要的角色。独立工作可以并行，同一个文件同一时间只有一名写入者。如果 Sol 在实现中发现复杂约束，协调者会先确认它已停写，再让新的 Astra Medium 执行者接手。

| 角色 | 默认目标模型 | 典型工作 |
| --- | --- | --- |
| 协调与架构 | `gpt-6.3-astra` | 约定接口、拆分任务、处理依赖 |
| 只读检索 | `gpt-6.1-terra` | 定位代码、分析日志、整理时间线 |
| 常规编码 | `gpt-6.2-sol` | 沿用现有模式实现功能、补测试、修复局部问题 |
| 复杂编码 | `gpt-6.3-astra` · **Medium** | 处理并发、幂等、协议迁移和跨模块一致性 |
| 独立复核 | `gpt-6.3-astra` | 复现缺陷，检查边界条件，复验修复 |

**独立复核何时介入？** 当你明确要求复核，或任务累计有三名及以上执行者时，由未参与实现的智能体独立验收。发现问题后，负责人修复，复核者重跑本次任务的完整验收集。

## 实跑示例

两次演练都在临时 Python 项目中使用 Codex CLI `0.177.1` 完成。第一个示例来自 v2.1，第二个来自 v2.2。下方提示词经过精简，模型和思考档位已与运行记录核对。

### 1. 并行查日志和写代码

将下面五行保存为 `trace.log`，在同一目录创建空的 `errors.py`。

```text
12:01 r1 500
12:02 r2 200
12:03 r1 502
12:04 r3 404
12:05 r4 503
```

```text
$swarm 一人只读 trace.log，找出全部 HTTP 5xx 请求及时间。
另一人同时在 errors.py 实现 failed_ids(lines)，按首次出现 5xx 的顺序
返回去重的请求 ID，忽略无效行。完成后让独立复核者对照日志检查结果。
```

| 实际分工 | 运行结果 |
| --- | --- |
| Terra 检索日志 | 第 1、3、5 行命中。`r1` 出现两次，`r4` 出现一次。 |
| Sol 实现函数 | `failed_ids(lines)` 返回 `['r1', 'r4']`。 |
| Astra 独立复核 | 对照原始日志复验，检查了状态码边界、重复 ID、空输入和异常行，全部通过。 |

### 2. 同一个文件从 Sol 交给 Astra Medium

在 `store.py` 中准备一行 `LABELS = {'new': '新建'}`。把追加需求保存为 `next.txt`，让协调者在第一阶段结束后才看到它。

```text
在 store.py 中保留标签并实现线程安全的 Store。
put(key, version, value) 只接受更新的版本，写入成功返回 True。
旧版本和同版本同值的重放返回 False，同版本不同值抛出 ValueError。
get(key) 返回最新的 (version, value)，键不存在时返回 None。
```

然后在 Codex 中运行以下任务。

```text
$swarm 先让一名作者在 store.py 的 LABELS 中新增 'ok': '成功' 并验证。
验证后仅由该作者读取 next.txt，回报追加需求并停写。
协调者收到回报后再分配下一阶段工作，最后验证并发读写和原有标签。
```

| 相对时间 | 实际发生的事 |
| --- | --- |
| 0 秒 | Sol 开始修改标签。 |
| 约 21 秒 | Sol 验证两个标签并停止写入。 |
| 约 33 秒 | 协调者重新分级，新的 Astra Medium 执行者开始修改同一文件。 |
| 约 55 秒 | Astra 保留了两个标签，版本冲突、重放和 8 线程并发读写检查均通过。 |

时间从第一位作者开始执行算起，仅代表这次运行。两位作者的写入没有重叠。

## 环境与配置

- 可用模型、并发数量和思考档位取决于客户端与账号。可以在请求里指定备选模型。技能不会切换已运行的主会话模型，也不会改动全局配置。
- 工作流程借鉴了 Antigravity Swarm，使用 Codex 原生子智能体和消息工具。无需安装 Antigravity，不包含其专属消息板或常驻监控界面。

[完整分工规则](skills/swarm/SKILL.md) · [工作区隔离与阻塞恢复](skills/swarm/references/operations.md) · [调用策略](skills/swarm/agents/openai.yaml)
