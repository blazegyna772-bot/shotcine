---
name: shotcine
description: 将中国影视短剧标准剧本或已分镜脚本（storyboard / script）转成结构化分镜、资产清单（assets.json / shots.json / prompts.json），以及适配 Seedream（图片）和 Seedance（视频）的提示词。触发口令：全流程生成、生成资产、生成分镜规划、生成全部提示词。关键词：seedance, seedream, 分镜, 短剧, 视频提示词, shots.json, assets.json, grouped_prompts。
---

# Seedance 分镜提示词引擎

> 将中国影视短剧标准剧本转化为结构化分镜表格，生成适配 Seedream/Seedance 的图片与视频提示词。

---

## 功能说明

| 输入 | 输出 |
|-----|------|
| 中国影视短剧标准剧本文本 / 已有分镜脚本 / 视频脚本 | 资产清单（人物/场景/道具） |
| | 分镜表格（Markdown） |
| | 图片提示词（适配 Seedream） |
| | 视频提示词（适配 Seedance） |
| | JSON 结构化数据（可审核修改） |

---

## 默认约束

本 skill 的交付目标是生成 Seedance 视频，以下约束文件**始终适用**，生成分镜和提示词前必须读取：

| 文件 | 说明 |
|-----|------|
| [constraints/direct-video-generation.md](references/constraints/direct-video-generation.md) | 单镜时长约束、长台词覆盖约束、竖屏 9:16 构图约束、提示词落地提醒 |

说明：该文件原注释"仅在 AI 直接生成视频时启用"——在本 skill 的范围内，这一条件**始终成立**，不需要额外判断。

---

## 使用方式

### 基本用法

```
用户提供输入文本 → 我执行以下流程 → 输出结果

流程：
1. 理解剧本，识别场次结构
2. 提取资产（人物/场景/道具）
3. 拆解分镜
4. 生成图片提示词
5. 生成视频提示词
6. 输出 Markdown 表格 + JSON 文件
```

### 输入模式

说明：
- 当前只支持两种输入模式。
- 这里说的是“输入模式”，不等于下面的 `full / step`“运行模式”。

| 输入模式 | 输入内容 | 默认处理方式 |
|-----|------|------|
| `剧本模式` | 未分镜的标准剧本文本 | 重新提取资产，重新规划镜头，生成 `shots.json` |
| `已分镜脚本模式` | 用户已写好的分镜脚本 / 视频脚本 / 镜头脚本 | 默认沿用用户已有分镜边界与镜头顺序，只做结构化补全、资产提取、提示词生成；除非用户明确要求重拆 |

补充约定：
- 若输入是普通剧本，默认进入 `剧本模式`
- 若输入已经按镜头、镜号、时段、镜头描述等方式写好，默认进入 `已分镜脚本模式`
- `已分镜脚本模式` 的首要目标不是重写用户分镜，而是把用户已有分镜整理成当前交付结构，并补全可直接出图出视频的提示词信息

### 推荐触发口令

说明：
- 以下是实际在对话中使用的触发口令，不是系统级 slash command。
- 优先使用这 4 个口令，不再使用伪 `/command` 写法。

| 口令 | 输入 | 输出 | 适用场景 |
|-----|------|------|---------|
| `全流程生成` | 剧本文本；或已分镜脚本 / 视频脚本 | `assets.json` + `shots.json` + `storyboard.md` + `prompts.json` + `EPxx_grouped_prompts.csv` | 从零完整生成，或沿用已有分镜直接落正式产物；含阶段4，生成 `groups.json` 前必须先读 `spec/grouped-prompts.md` |
| `生成资产` | 剧本文本；或已分镜脚本 / 视频脚本 | `assets.json` | 先抽资产，人工确认角色/场景/道具 |
| `生成分镜规划` | 剧本文本；或已分镜脚本 / 视频脚本；如已有 `assets.json` 则优先沿用 | `shots.json` + `storyboard.md` | 新拆分镜头，或把已有分镜整理成正式结构 |
| `生成全部提示词` | 已确认的 `assets.json` + `shots.json` | `prompts.json` + `EPxx_grouped_prompts.csv` | 分镜确认后再统一生成图片/视频提示词；含阶段4，生成 `groups.json` 前必须先读 `spec/grouped-prompts.md` |

补充约定：
- 当用户只说“做分镜”时，默认按 `生成分镜规划` 处理。
- 当用户说“直接全部跑”时，默认按 `全流程生成` 处理。
- 当用户已经给出中间产物时，优先沿用现有文件，不重复回生成上一步。
- 若用户要求“先确认分镜再出提示词”，或当前场景明显属于长台词/强冲突/高风险拆镜，优先切到“先分镜后提示词”的分步流程。

> **工程工具说明**
> 生成三个 JSON（assets.json / shots.json / prompts.json）后，派生产物可由 `tools/episode.py` 自动生成，无需 LLM 手工转写：
> - `python3 tools/episode.py render --ep EPxx`：shots.json → storyboard.md
> - `python3 tools/episode.py export --ep EPxx`：shots.json + prompts.json → EPxx_grouped_prompts.csv（需先生成 `groups.json`；生成前必须读 `spec/grouped-prompts.md`）
> - `python3 tools/episode.py video-export --ep EPxx`：prompts.json → video_prompts.txt
> - `python3 tools/episode.py validate --ep EPxx`：校验 schema、资产引用、shot/prompts 对齐、prompt 结构、groups 覆盖与顺序
> - `python3 tools/episode.py init --ep EPxx`：初始化集数目录与 episode.json 配置
>
> 若当前目录有 `episode.json`，或当前目录名本身是 `EPxx`，工具可自动推断集数；也可用 `--storyboard-dir` 显式指定集目录根路径。

### 运行模式

| 模式 | 说明 | 适用场景 |
|-----|------|---------|
| `full` | 一次性跑完全流程，但仍应先把 `shots.json` / `storyboard.md` 做对，再派生提示词 | 短剧本（≤20场） |
| `step` | 分步执行；默认先交付 `assets.json` + `shots.json` + `storyboard.md`，等待分镜确认后再生成 `prompts.json` + `EPxx_grouped_prompts.csv` | 长剧本或需要精细控制 |

---

## 输出文件

| 文件 | 内容 | 用途 |
|-----|------|------|
| `assets.json` | 人物/场景/道具资产 | 审核、修改、引用 |
| `shots.json` | 分镜结构数据 | 审核、修改、续跑 |
| `prompts.json` | 图片/视频提示词 | 直接复制使用 |
| `grouped_prompts.csv` | 分组提示词导出 | 按组投喂视频生成工具 |
| `video_prompts.txt` | 视频提示词清爽版 | 单镜头纯文本可选导出 |
| `storyboard.md` | Markdown 分镜表格 | 人读预览 |

命名约定：
- 分组导出文件默认使用集数前缀命名，如 `EP01_grouped_prompts.csv`
- 若当前任务已有明确集数，则替换为对应集数，如 `EP02_grouped_prompts.csv`
- 若当前任务未提供集数信息，默认使用 `EP01_`

当前结构约束：
- `assets.json` -> `schemas/assets.schema.json`
- `shots.json` -> `schemas/shots.schema.json`
- `prompts.json` -> `schemas/prompts.schema.json`
- `groups.json` -> `schemas/groups.schema.json`（export 阶段由 LLM 生成，被 `tools/episode.py export` 消费）
- `grouped_prompts.csv` -> 由 `shots.json` + `prompts.json` + `groups.json` 派生，不单独建 schema
- `video_prompts.txt` -> 由 `prompts.json` 派生，不单独建 schema
- `storyboard.md` -> 受 [spec/shots.md](references/spec/shots.md) 中的 `storyboard.md 固定格式契约` 约束

关于输出位置与 `storyboard/` 目录：
- 所有产物必须写入**用户项目目录**，不得写入 skill 安装目录
- 默认路径：`<用户 cwd>/storyboard/EPxx/`（由 `python tools/episode.py init --ep EPxx` 创建骨架）
- 若当前 cwd 就是 `EPxx` 目录或包含 `episode.json`，则产物直接落在 cwd
- 可通过 `--storyboard-dir <path>` 或环境变量 `SEEDANCE_STORYBOARD_DIR` 显式指定根目录
- skill 安装目录本身**不包含** `storyboard/`，首次使用前需运行 `init`

分组导出参考样例：
- `references/examples/grouped-prompts-template.csv`

### 文件依赖关系

说明：
- 五个文件不是并列平行生成，而是存在主依赖和派生关系。
- 当前正式口径如下。

#### 1. `assets.json`

定位：
- 资产基线文件。
- 负责定义人物、场景、道具及其固定资产 ID。

主输入：
- 剧本文本，或用户提供的已分镜脚本 / 视频脚本

下游影响：
- 供 `shots.json` 引用资产 ID
- 供 `prompts.json` 展开资产名称、外观、服装、场景、道具信息

#### 2. `shots.json`

定位：
- 全流程的结构主文件。
- 负责定义镜头编号、时段、镜头类型、景别、运镜、资产引用、画面动作、台词、时长。
- 其中 `scene_id` 是场次结构标识（如 `SC01`），`assets` 中的 `场景1/场景2` 是可视资产引用，二者不可混用。

主输入：
- 剧本文本，或用户提供的已分镜脚本 / 视频脚本
- 已确认的 `assets.json`

下游影响：
- 供 `storyboard.md` 直接转写成人读分镜表
- 供 `prompts.json` 生成每镜的图片提示词与视频提示词

#### 3. `storyboard.md`

定位：
- `shots.json` 的人读投影视图。
- 用于人工审核分镜规划，不作为底层生成真源。

主输入：
- `shots.json`

与 `assets.json` 的关系：
- 当前默认不直接依赖 `assets.json`
- 因为当前分镜表不输出资产列，主要展示的是镜头结构和台词
- 如果未来分镜表加入资产列，再评估是否改成显式依赖 `assets.json`

与 `prompts.json` 的关系：
- 无直接依赖
- 不由 `prompts.json` 反推生成

#### 4. `prompts.json`

定位：
- 最终提示词文件。
- 每镜输出图片提示词和视频提示词。

主输入：
- 已确认的 `assets.json`
- 已确认的 `shots.json`

与 `storyboard.md` 的关系：
- 无直接依赖
- 不应从 `storyboard.md` 反推生成
- 但它与 `storyboard.md` 共享同一上游 `shots.json`

#### 5. `grouped_prompts.csv`

定位：
- 分组提示词导出文件。
- 按连续镜头分组导出，供视频生成工具按组使用。
- 正式文件名默认带集数前缀，如 `EP01_grouped_prompts.csv`

主输入：
- 已确认的 `shots.json`
- 已确认的 `prompts.json`
- LLM 生成的 `groups.json`（export 阶段专属，不在 prompts 生成阶段产出）

分组流程：
- 分组是独立的 export 子流程，不在 assets / shots / prompts 生成阶段介入
- LLM 读取 `shots.json` 和 `prompts.json`，综合判断后生成 `groups.json`
- `tools/episode.py export` 读取 `groups.json`，导出 `grouped_prompts.csv`
- 不反向修改 `assets.json` / `shots.json` / `prompts.json`

分组判断规则（LLM 执行）：
- 优先保证人物、空间、道具、状态连续
- 不为凑时长强行分组
- 15 秒以内优先
- 15–17 秒可保留为一组
- 单镜头若自身超过 15 秒，不拆分、不改动，按单镜头输出，交由人工处理
- 同一空间内的连续动作链、连续情绪推进、同一道具主线持续推进，优先同组
- 场景切换、动作链完成后进入新的稳定段落，优先断组

CSV 列规则：
- 列顺序固定为：`序号,图片提示词,视频提示词,首帧提示词,尾帧提示词,文案`
- `序号`：按自然数递增
- `图片提示词`：组内镜头资产统一前置，去重后按 `人物 → 场景 → 道具` 顺序写在头部；每个镜头正文前保留 `shot01`、`shot02` 这类 `shot_id` 标记；组内镜头对应的 `image_prompt` 按镜头顺序串联；去掉风格标签与负面提示；镜头正文中自然出现的角色名、场景名正常保留
- `视频提示词`：保留组名与组时长标题，如 `第01组（0-13s）`；组内每个镜头正文前保留 `shot01`、`shot02` 这类 `shot_id` 标记；组内镜头对应的 `video_prompt` 按镜头顺序串联；去掉每镜开头的资产引用说明；不写每个 `shot` 的单镜时长；去掉所有 `【摄影指令】`
- `首帧提示词`：留空
- `尾帧提示词`：留空
- `文案`：使用资产 `name`，不使用资产 ID；字段写法固定为 `[]` 包裹，不使用冒号；组内镜头按顺序串联；使用 `[时间]`、`[资产]`、`[画面描述]`；台词按 `speech` 输出为 `[台词]角色名说:"原文"`；`type=os` 时输出为 `[OS]角色名V.O.:"原文"`
- 图片提示词中的风格标签与负面提示，仅在 `grouped_prompts.csv` 导出时剔除；不得回写或修改 `prompts.json`

#### 6. `video_prompts.txt`

定位：
- 视频提示词清爽版导出文件。
- 单镜头纯文本可选导出。

主输入：
- 已确认的 `prompts.json`

内容规则：
- 只导出 `prompts.json.prompts[].video_prompt`
- 按镜头顺序拼接
- 镜头之间使用空行分隔
- 不补充解释文字
- 不包含图片提示词
- 不额外包裹 JSON、Markdown 列表或说明段落

#### 一句话关系图

```text
剧本
 ├─> assets.json
 └─> shots.json（优先沿用 assets.json 的资产 ID）

shots.json ──> storyboard.md
assets.json + shots.json ──> prompts.json
shots.json + prompts.json ──> grouped_prompts.csv
prompts.json ──> video_prompts.txt（可选导出）
```

#### 当前执行原则

- `shots.json` 是结构真源
- `storyboard.md` 是 `shots.json` 的展示层，不反向驱动结构
- `prompts.json` 必须基于 `assets.json` + `shots.json` 生成
- `grouped_prompts.csv` 与 `video_prompts.txt` 并列导出，互不依赖
- `grouped_prompts.csv` 必须由 `shots.json` + `prompts.json` 派生，不能跳过上游单独手写
- `video_prompts.txt` 必须由 `prompts.json` 派生，不能跳过上游单独手写
- `prompts.json` 与 `storyboard.md` 可以有内容重合，但不互相作为输入
- 如果 `storyboard.md` 被人工改动，默认应回改 `shots.json`，而不是只改 Markdown 成品
- 如果在 `prompts.json` 中发现上游问题（资产、分镜、台词归属等），处理方式不是局部无损回推，而是回到对应真源修改后重新跑下游
- 只要改动涉及上游语义，就重新生成对应下游产物；旧版结果如需保留，由用户自行保存
- `@...` 标记只属于提示词层；非提示词文件和中间处理过程原则上不使用 `@...`
- 生成质量优先级为：戏眼与镜头覆盖正确 > `shots.json` / `storyboard.md` 稳定 > `prompts.json` 派生完整 > `grouped_prompts.csv` 导出 > `video_prompts.txt` 可选导出
- 不得为了“一次性把所有正式产物都交齐”而压坏分镜；若分镜仍不稳，优先停在分镜阶段等待确认

---

## 分阶段读取路由

每个阶段强制读取对应文件，按需读取辅助文件。

> 以下约束文件在所有阶段始终生效，无需重复列出：[constraints/direct-video-generation.md](references/constraints/direct-video-generation.md)

### 阶段 1：资产提取

| 类型 | 文件 |
|-----|------|
| 强制读 | [spec/assets.md](references/spec/assets.md) |
| 剧本模式额外读 | [methods/short-drama-storyboarding.md](references/methods/short-drama-storyboarding.md)（第一步，了解戏眼判断方法） |

### 阶段 2：分镜规划

| 类型 | 文件 |
|-----|------|
| 强制读 | [spec/shots.md](references/spec/shots.md) |
| 强制读 | [constraints/direct-video-generation.md](references/constraints/direct-video-generation.md) |
| 剧本模式强制读 | [methods/short-drama-storyboarding.md](references/methods/short-drama-storyboarding.md) |
| 按需读 | [fields/shot-type.md](references/fields/shot-type.md)（shot_type 判定有疑问时） |
| 按需读 | [fields/camera-move.md](references/fields/camera-move.md)（运镜选择有疑问时） |
| 按需读 | [fields/shot-size.md](references/fields/shot-size.md)（景别选择有疑问时） |

### 阶段 3：提示词生成

| 类型 | 文件 |
|-----|------|
| 强制读 | [spec/prompts.md](references/spec/prompts.md) |
| 强制读 | [templates/image-prompt.md](references/templates/image-prompt.md) |
| 强制读 | [templates/video-prompt.md](references/templates/video-prompt.md) |
| 按需读 | [fields/visual-style.md](references/fields/visual-style.md) |

### 阶段 4：export 分组导出

> **触发条件**：生成 `groups.json` 前必须先读 `spec/grouped-prompts.md`，不读不写。

| 类型 | 文件 |
|-----|------|
| 强制读 | [spec/grouped-prompts.md](references/spec/grouped-prompts.md) |

### 质量对齐（首集或有疑问时）

| 文件 | 说明 |
|-----|------|
| [examples/example-script.md](references/examples/example-script.md) | 示例剧本输入 |
| [examples/example-output.md](references/examples/example-output.md) | 完整端到端输出，是产物质量的对齐标准 |
| [examples/example-shots.json](references/examples/example-shots.json) | 示例 shots.json |
| [examples/example-hospital-production-snippets.md](references/examples/example-hospital-production-snippets.md) | 更贴近医院/家属冲突/通知单/OS/临时角色的生产型片段示例 |

---

## 核心规则摘要

细则已下放到 `references/spec/`，此处只保留判断结论。

| 规则 | 摘要 | 细则 |
|-----|------|------|
| 台词锁定 | 台词必须逐字锁定原文，不允许改写、润色、缩写、意译 | [spec/prompts.md](references/spec/prompts.md) |
| shot_type | 按镜头主负载判定，不按关键词；先判断"主要让观众看什么" | [fields/shot-type.md](references/fields/shot-type.md) |
| duration | 必须逐镜估算；中文台词按 3.5-4.5 字/秒；长台词优先做镜头组覆盖 | [spec/shots.md](references/spec/shots.md) |
| scene_id / screen_text | `scene_id` 必填且固定为 `SCxx`；`screen_text` 必须显式存在，无画面文字时写 `null` | [spec/shots.md](references/spec/shots.md) |
| assets | 每镜必须包含场景资产；`[]` 只写稳定视觉变更，不写表情动作 | [spec/assets.md](references/spec/assets.md) |
| 图片提示词格式 | 自然短句，禁用 `【】` 字段格式；按 shot_type 选对应模板变体 | [templates/image-prompt.md](references/templates/image-prompt.md) |
| 视频提示词格式 | 结构化 `【字段名】` 格式，禁止退化为段落；`【空间关系】`与`【画面动作】`职责分明；运镜与动作合并；使用叙事连接词 | [templates/video-prompt.md](references/templates/video-prompt.md) |
| 分组导出 | 分组在 export 阶段由 LLM 生成 `groups.json`，工具读取后导出；不在 prompts 生成阶段介入 | [spec/grouped-prompts.md](references/spec/grouped-prompts.md) |
| 执行优先级 | 戏眼与镜头覆盖正确 > shots.json 稳定 > prompts.json 完整 > 导出 | — |
| 不得为交齐产物压坏分镜 | 若分镜仍不稳，优先停在分镜阶段等待确认，不强行派生提示词 | — |


---

## 参考文件

| 文件 | 说明 |
|-----|------|
| [templates/image-prompt.md](references/templates/image-prompt.md) | 图片提示词模板详解 |
| [templates/video-prompt.md](references/templates/video-prompt.md) | 视频提示词模板详解 |
| [methods/short-drama-storyboarding.md](references/methods/short-drama-storyboarding.md) | 短剧爆点导向分镜方法论 |
| [constraints/direct-video-generation.md](references/constraints/direct-video-generation.md) | 本 skill 默认生效的 AI 直接生成视频约束，尤其针对 `9:16` 竖屏短剧 |
| [fields/shot-size.md](references/fields/shot-size.md) | 景别枚举与使用指南 |
| [fields/camera-move.md](references/fields/camera-move.md) | 运镜枚举与使用指南 |
| [fields/shot-type.md](references/fields/shot-type.md) | 镜头类型判定规则 |
| [fields/visual-style.md](references/fields/visual-style.md) | 视觉风格预设（辅助图片提示词风格行，不新增视频字段） |
| [examples/example-script.md](references/examples/example-script.md) | 示例剧本（咖啡馆分手场景），用于理解输入格式 |
| [examples/example-output.md](references/examples/example-output.md) | 完整端到端输出示例，包含资产清单、14 镜分镜表、图片提示词、视频提示词，是产物质量的对齐标准 |
| [examples/example-assets.json](references/examples/example-assets.json) | 示例 assets.json，对应 example-script.md |
| [examples/example-shots.json](references/examples/example-shots.json) | 示例 shots.json，对应 example-script.md |

---

## 各阶段前置规则

每个阶段生成前，必须确认以下条件已满足再执行。

### 阶段 1：资产提取前

- 已判定输入模式（`剧本模式` / `已分镜脚本模式`），并按该模式读取对应参考文件
- 服装/长久外貌变化必须建独立人物资产；场景 `visual_elements` 必填

### 阶段 2：分镜规划前

- 每镜 `scene_id`（`SCxx`）必填，`screen_text` 无则写 `null`
- `start_sec`/`end_sec` 必须连续衔接，`duration = end_sec - start_sec`
- `shot_type` / 运镜 / 景别必须按画面主体判定，不得机械默认"固定"
- 台词逐字锁定原文，不得改写；长台词优先做镜头组覆盖而非压语速
- 分镜未稳时停在 `shots.json` 阶段，不得为一次交齐全部产物而压坏分镜

### 阶段 3：提示词生成前

- 图片提示词必须符合 `templates/image-prompt.md`（自然短句，禁 `【】` 字段格式）
- 视频提示词必须符合 `templates/video-prompt.md`（4 字段结构；运镜+动作合一；叙事连接词；空镜有动态）
- `prompts.json` 必须基于 `assets.json` + `shots.json` 生成，不从 `storyboard.md` 反推

### 阶段 4：分组导出前

- 必须先生成 `groups.json`（生成前读 `spec/grouped-prompts.md`）
- `grouped_prompts.csv` 由 `shots.json` + `prompts.json` + `groups.json` 派生，`video_prompts.txt` 由 `prompts.json` 派生
- 所有派生产物（`storyboard.md` / `grouped_prompts.csv` / `video_prompts.txt`）交由 `tools/episode.py` 生成，不手工转写

### 运行时

- 若目录含 `episode.json`，启动时已读取，不依赖对话传参
- 所有产物写入**用户项目目录**（`<cwd>/storyboard/EPxx/` 或由 `episode.json`/`--storyboard-dir` 指定），不得落到 skill 安装目录

---

## 版本

- **版本**: 2.4.0
- **更新日期**: 2026-04-27
- **适配模型**: Seedream（图片）、Seedance（视频）
