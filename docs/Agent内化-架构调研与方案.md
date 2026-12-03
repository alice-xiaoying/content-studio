# Content Studio 内化为 Agent：架构调研与方案

> 本轮只做两件事：①搞清 Agent 本身由什么组成、内循环怎么走；②对现有代码彻底摸底。
> **本轮不改底层代码。** 目标是给下一轮改造一份可执行的施工图。

---

## 第一部分：Agent 是什么，内循环怎么转

### 1.1 最关键的一条区分（Anthropic《Building effective agents》）

| | 定义 | 谁决定路径 | 我们的现状 |
|---|---|---|---|
| **Workflow** | LLM 和工具按**预先写死的代码路径**编排 | 代码 | ✅ 我们现在就是 |
| **Agent** | LLM **自己决定**流程和工具使用 | 模型 | ❌ 还没有 |

一句话：**同样的模型、同样的工具，路径由代码定还是由模型定，决定了是工作流还是 Agent。**

我们现在 `routes/ai.py:ai_assemble_article` 是一条写死的流水线：
`选模板 → 生成 → normalize_images → fix_contrast → strip_absolute → typography → retention → geometry → dedupe → wechat_sanitize → ...`
每一步都执行、顺序固定、失败降级也固定。这是**高可靠的工作流**，不是 Agent。

### 1.2 Agent 的六个组成部分

一个能干活的 Agent 不是"接个大模型"，而是六样东西：

| # | 组成 | 作用 | 我们有没有 |
|---|---|---|---|
| 1 | **推理核心（LLM）** | 观察→思考→决定下一步调哪个工具 | 有（ai_service），但只做单次生成 |
| 2 | **工具集（hands & feet）** | 可执行、有明确输入输出的能力 | **散落各处，没注册** |
| 3 | **工具执行器 + 结果回灌** | 执行工具，把结果作为观察送回模型 | 无 |
| 4 | **内循环（agent loop）** | 观察→思考→行动→再观察，直到完成/超限 | 无（`progressive_refine` 是休眠雏形） |
| 5 | **记忆（short/long）** | 当前任务状态 + 跨任务经验 | 无（`Design` 只有 20 行临时累积） |
| 6 | **停止条件与护栏** | 迭代上限、预算、白名单、人工确认点 | 部分（预算有，护栏是硬编码链） |

### 1.3 内循环的标准形态

```
┌──────────────────────────────────────────────┐
│  观察 Observation                            │
│  · 用户指令 + 文章                           │
│  · 工具返回结果（含截图）                    │
│         ↓                                    │
│  思考 Thought                                │
│  · 现在完成了吗？还差什么？                  │
│         ↓                                    │
│  行动 Action（调工具，一次一个/可并行）      │
│  · 搜资料 / 写结构 / 渲染 / 审图 / 改样式    │
│         ↓                                    │
│  环境给回 ground truth                       │
│  · 工具结果、报错、渲染截图                  │
│         ↓                                    │
│  判断：完成？失败？继续？                    │
│  · 完成 → 交付                               │
│  · 未完且未超限 → 回到观察                   │
│  · 超限/卡住 → 停下来问人                    │
└──────────────────────────────────────────────┘
```

三个硬要求（Anthropic 强调）：
1. **每一步都要从环境拿 ground truth**——工具结果或截图，不能靠模型自己脑补进展。
2. **工具要像给模型写的 API**：输入输出清晰、格式贴近自然文本、别让模型数行数/转义大段代码。
3. **要有停止条件和沙箱**：迭代上限、预算、破坏性操作要人确认。

### 1.4 Workflow 与 Agent 不是二选一——我们要的是混合

Anthropic 的重点结论：**别一上来就建最复杂的 Agent**，从简单模式叠加。对我们的启示：

- **确定性高的环节保留工作流**：微信兼容清洗、对比度修复、字号收敛、保真校验——这些是规则，必须确定性执行，不能让模型决定要不要做。
- **需要判断的环节给 Agent**：选版式、看图找问题、决定改哪一块、要不要搜资料。
- 所以目标是：**底层是可靠的工作流工具集，上层是一个能调度这些工具的 Agent**。

### 1.5 这正好对应用户前几轮的诉求

- "多轮迭代、对照、改进" → Agent 内循环 + 审图工具
- "AI 要看见自己做的东西" → 截图工具返回的图片就是 ground truth
- "修改而不是重做" → 工具设计为**增量操作**（改一个 token、换一个块），不是重写整篇
- "编辑器是手脚" → 把编辑器功能注册为工具
- "去掉外置 Agent" → 内循环跑在我们自己的服务里

---

## 第二部分：代码摸底结果

### 2.1 编辑器已有哪些"手脚"（可直接注册为工具）

前端 `Editor.vue`（4497 行）是编辑器外壳，能力已相当完整：

| 能力域 | 位置 | 可作为的工具 |
|---|---|---|
| 文章管理 | `Editor.vue:3542-3742` | `new_article` / `load_article` / `save_article` / `delete_article` |
| 文件夹/批量 | `Editor.vue:1392-1612` | `create_folder` / `move_article` / `batch_delete` |
| HTML 导入 | `Editor.vue:1186-1195, 3018-3173` | `import_html` / `import_from_link` |
| 导出发布 | `Editor.vue:3791-3882` | `preview_html` / `export_html` / `import_to_wechat` |
| 块编辑 | `stores/editor.js:454-1335`, `Section.js:29` | `insert_block` / `move_block` / `delete_block` / `copy_block` |
| 变换 | `TransformPanel.vue:295-369` | `set_rotate` / `toggle_flip` / `set_opacity` |
| 组件库 | `LayoutPanel.vue:54`, `ComponentLibraryPanel.vue:199` | `insert_component` |
| 动画 | `AnimPanel.vue:199-236` | `apply_anim` / `preview_anim` |
| 图片 | `Gallery.vue:291-344` | `upload_image` / `ai_analyze_image` / `edit_image` |
| 快速工具 | `QuickTools.vue:293-538` | `remove_bg` / `compress` / `sam` |

后端已有一批**确定性能力**（天然的 Agent 工具）：
`agent_assembler.py` 的 `normalize_images:687` / `fix_contrast:981` / `wechat_compat_check:1124`；
`typography.normalize:94`；`retention.audit/backfill/dedupe`；`geometry_enforce.enforce:562`；
`style_library.compose_article:616`；`skeleton_build.build:181`；`article_skeleton.render:575`；
`ai_service.generate_image_auto:577` / `edit_image_auto:718` / `upscale_image:763`。

**结论：工具素材已经很丰富，缺的是"注册表 + 执行器 + 让模型调用"这一层。**

### 2.2 AI 调用层现状

`backend/services/ai_service.py`（876 行）：
- `_chat_impl:153-299` 是唯一 HTTP 出口，支持 Anthropic / CowAgent / OpenAI 兼容三种协议。
- **完全没有 function calling / tool calling**：payload 只有 `model/messages/temperature/max_tokens/top_p`，响应只读 `message.content`。全项目 grep `tools` / `tool_choice` / `tool_calls` / `response_format` 零命中。
- 视觉通道已补：`_images:221` → 多模态 content 数组；`chat_with_vision:326` 挑 `supports_vision` 的模型。
- 结构化输出靠**正则从自由文本抠 JSON**：`filter_images:852-876`、`_loads_lenient:53-84`——这是没有 tool calling 的土办法。
- 候选链/降级/超时预算已成熟：`chat_deepseek:374-501`（多 Key 轮换、deadline 硬截断）。

`model_registry.py`：
- 单一配置源 `data/settings.json`；`DEFAULT_FUNCTIONS:17-25` 有 7 个功能绑定。
- **`agent_assistant:21` 这个绑定存在但没有任何后端消费者**——正适合拿来当新 Agent 核心的模型入口。
- `_brief:207-222` 已带出 `supports_vision:219-221`。

### 2.3 编排层与"内循环"现状

调用图：
```
routes/ai.py:ai_assemble_article:368
 ├─ mode=skeleton → agent_assembler.assemble_by_skeleton:1174
 │    ├─ PLAN_PROMPT → chat_deepseek
 │    ├─ skeleton_build.build → article_skeleton.render
 │    └─ refine_loop.refine:93（一次审图，默认关闭）
 └─ mode=free → agent_assembler.assemble:407（两轮提示词）
 后面跟 11 步写死的确定性后处理（routes/ai.py:448-662）
```

- `refine_loop.py` **不是循环**：只审一次，建议只写进 `rep["refine"]`，不执行。
- `progressive_refine.py` **是唯一真循环**（`run:196-270`：build→审图→design.merge→下一轮），但**没有接进任何生产路由**——只有 `_run_riemann.py` 和 `_test_progressive.py` 在调。
- 前端 `AiWorkflow.vue` 是确定性 DAG 执行器（`runNode:772` / `runAll:1039`），没有 AI 重新规划。
- **判定：生产环境里没有 Agent 循环，只有固定流水线 + 一次批判。**

### 2.4 外置 Agent / 插件是什么

**外置 Agent = CowAgent**：
- 压缩包 `agent/CowAgent-master.zip`（3.6MB），自带规划循环、三层记忆、技能、工具（bash/browser）、MCP、子 Agent。
- 独立跑在 **9899 端口**：`frontend/src/App.vue:92-96` 的 `http://127.0.0.1:9899/chat` 悬浮聊天按钮。
- 后端有 provider `model_registry.py:73-75` 和调用分支 `ai_service.py:199-211`（`POST /api/chat`）。
- `agent_assistant` 绑定在配置里但无人消费；`routes/settings.py` 的 `agent_model`/`agent_base_url` 也无消费者。
- **文档矛盾**：CHANGELOG 说 v2.1.0 已因 `/api/chat` 404 移除 CowAgent 调度，但工作树里代码还在。

另一个嵌入式插件是 **ContentCraft**（iframe 3001，`routes/contentcraft.py:25`），与 Agent 话题无关但同属"外置依赖"。

**结论：用户说的"给它装的外置 Agent"就是 CowAgent。内化的目标 = 用它做参考，把能力搬进 `backend/services/agent_core/`，然后摘掉 9899 的调用。**

### 2.5 数据与持久化

- SQLite `data/content_studio.db`：`Article.content:46` 存扁平化块 HTML；另有 Folder/Image/Tag/Template/AiGenerationHistory。
- JSON 文件：`settings.json`（XOR 混淆 key）、`user_settings.json`、`components_generated.json`、`ai_usage.jsonl`、`style_profiles/`、`workflows/`。
- **没有面向 Agent 的领域级工具接口**，也没有会话/记忆表。Agent 要动数据得包一层 wrapper。

### 2.6 扩展点与风险

**最佳接入点**：`routes/ai.py:ai_assemble_article:368`——它已握有预算、降级路径和响应结构，把固定工具链改成"Agent 调度工具"最顺。

**风险清单（改造时必须处理）**：
1. **依赖环**：`ai_service.py:16` 和 `model_registry.py:10` 都 import `routes.settings`，而 routes 又 import services。现有代码用**函数内 lazy import** 规避，新服务必须照做。
2. **同步/异步混用**：`routes/article.py` 是同步 SQLAlchemy，`ai_service` 全异步。Agent 循环里直接调同步 CRUD 会阻塞事件循环。
3. **Key 混淆**：`routes/settings.py:41-56` 是 XOR+base64（`ContentStudio#2026@pack`），`mask_matches:106` 防止把掩码写回。Agent 改配置必须遵守。
4. **微信约束**：`wechat_sanitize.py:2-13` 会剥 `<style>/<script>/id/xlink:href`，只认内联 style 和 SMIL。**绝不能让 Agent 直接产出 HTML**——必须经确定性工具链。
5. **预算叠加**：`ASSEMBLE_BUDGET=420s`，路由 440s，前端 470s。多轮 Agent 循环必须自带 round cap 和 deadline。
6. **失败当数据**：`FAIL_PREFIX:122` 让错误信息长得像正文，Agent 观察时要能区分。
7. **模型能力不齐**：本地 Ollama 等常不支持 tool calling，需要保留"JSON 提示词"降级路径（`filter_images:851-876` 的现状）。
8. **工作树不稳定**：VERSION.txt=3.0.0 但 CHANGELOG 停在 2.1.0，大量未提交改动，有文件被删（`routes/templates.py`、`services/template_service.py`）。施工前先确认基线。

---

## 第三部分：建议的架构（下一轮施工图）

### 3.1 分层

```
┌─────────────────────────────────────────────┐
│  用户/前端                                  │
│  AiWorkflow.vue（节点画布 + 审批点）        │
│  App.vue 的对话面板 → 改成 Agent 控制台     │
└───────────────────┬─────────────────────────┘
                    │  SSE 流式事件（思考/工具调用/结果）
┌───────────────────▼─────────────────────────┐
│  Agent 核心  backend/services/agent_core/   │
│  ├─ planner      观察→决策（调哪个工具）    │
│  ├─ tool_registry 工具注册表（名称/schema） │
│  ├─ executor     执行 + 结果回灌 + 并行     │
│  ├─ memory       任务状态 + 长期经验        │
│  └─ guard        轮次/预算/白名单/人工确认  │
└───────────────────┬─────────────────────────┘
                    │  工具调用
┌───────────────────▼─────────────────────────┐
│  工具层（现有能力包一层）                    │
│  · 内容：plan/build/render/skeleton         │
│  · 视觉：screenshot + chat_with_vision      │
│  · 编辑：insert_block/set_style/...         │
│  · 资料：web_search/gather                  │
│  · 确定性闸门：fix_contrast/wechat_sanitize │
└───────────────────┬─────────────────────────┘
                    │
┌───────────────────▼─────────────────────────┐
│  模型层 ai_service + model_registry         │
│  · 加 tools/tool_choice（有能力的模型）     │
│  · 无能力时降级 JSON 工具调用               │
│  · agent_assistant 绑定 → Agent 核心        │
└─────────────────────────────────────────────┘
```

### 3.2 内循环落地（最小可用版）

1. 用户给题目 → Agent 观察，决定先 `gather_references`（搜资料）还是直接 `plan_article`。
2. `plan_article` 出结构 JSON → `render_article` 出 HTML → `screenshot` 出图。
3. `review_visual` 把截图喂给视觉模型，得到问题列表。
4. Agent 决定 `patch_style`（一次一个键，**增量不重做**）。
5. 回第 2 步，直到 `review_visual` 说没问题、或达到轮次上限、或预算耗尽。
6. 过确定性闸门（微信兼容、对比度、保真）→ 交付。

这正好把前几轮做的 `progressive_refine` + 视觉通道变成 Agent 的一个可复用子流程，而不是一次性脚本。

### 3.3 去掉外置 Agent 的步骤

1. 在 `model_registry.DEFAULT_FUNCTIONS` 里让 `agent_assistant` 指向我们自己的 Agent 核心（复用现有绑定，不新增配置）。
2. 把 `agent_core/` 注册进 `main.py:301-353`。
3. 前端 `App.vue:92-130` 的悬浮聊天按钮从 `9999/9899` 改连自家 Agent 端点。
4. 摘掉 `ai_service.py:199-211` 的 CowAgent 调用分支（保留 provider 定义做兼容，避免配置破坏）。
5. 长期记忆/知识库参考 CowAgent zip 的 `agent/memory/` 结构，但数据落在 `data/` 下（升级不覆盖区）。

### 3.4 分阶段施工（每阶段可独立验收）

| 阶段 | 做什么 | 验收 |
|---|---|---|
| P0 | 工具注册表 + 执行器（先注册已有的确定性工具） | 能用统一接口列工具、执行工具、返回结构化结果 |
| P1 | 模型层加 tool calling + JSON 降级 | 模型能输出 tool_call，执行器能回灌结果继续 |
| P2 | Agent 内循环（planner + guard + memory 最小版） | 能跑通"写文章→审图→改→再审"闭环 |
| P3 | 前端控制台 + SSE 事件 | 能看到 Agent 思考、调工具、暂停确认 |
| P4 | 迁移外置能力，摘掉 CowAgent | 9899 不再被需要，功能不回退 |

### 3.5 一个必须先拍板的点

**工具调用用原生 function calling，还是继续用 JSON 提示词？**
- 原生：dsv4.1/TokenPlan 大概率支持，但要实测；本地模型可能不支持。
- JSON 提示词：项目已有成熟降级（`filter_images`、`_loads_lenient`），稳但啰嗦。
- 建议：**双轨**——有 tool calling 能力走原生，没有走 JSON，工具注册表同时产出两种 schema。

---

## 总结

- Agent = 推理核心 + 工具 + 执行回灌 + 内循环 + 记忆 + 护栏；我们缺的是后四个。
- 编辑器和后端已有大量可当"手脚"的能力，只是没注册。
- 外置 Agent 是 CowAgent（9899），而 `agent_assistant` 绑定正好空着可用。
- 最佳接入点是 `routes/ai.py:ai_assemble_article`。
- 要保持"底层确定性工作流、上层 Agent 调度"的混合架构，**绝不让 Agent 直接写 HTML**。

---

## 第四部分：P0–P2 已落地（本轮施工）

用户拍板走双轨，并要求：循环要做好、系统记忆要做好、要能省模型调用成本、先看开源代码。
本轮完成 P0–P2，**未接生产路由**（保持老流程不受影响，下轮再接）。

### 借鉴的开源实现（CowAgent-master.zip）
解包 `docs/refs/agent_ref/` 细读：
- `agent_stream.py`：核心 while 循环、`max_turns=50`；防死循环三条硬规则——
  **同工具同参数连调 5 次停**、**连败 3 次停**、**同工具连败 8 次整体中止**。
- `memory/manager.py`：向量+关键词双检索、**30 天半衰期时间衰减**、对话摘要 flush。
- 我们照抄了防循环规则和时间衰减，但长期记忆用轻量 JSON（不引向量库）。

### 新增代码 `backend/services/agent_core/`
| 文件 | 职责 |
|---|---|
| `tools.py` | 工具注册表。`Tool` 同时产出 `openai_schema()` 和 `prompt_line()` —— **双轨的落地点**。执行器统一处理同步/异步/JSON 字符串。 |
| `builtin_tools.py` | 6 个内置工具：`build_plan`/`render_article`/`quality_gate`/`audit_layout`/`screenshot`/`list_articles`。全是薄包装，不重写业务逻辑。 |
| `dual_call.py` | 双轨分流：原生 `tool_calls` 优先，失败/不支持自动降 JSON 提示词；`extract_json_tool()` 兼容 ```json 包裹。 |
| `memory.py` | `TaskMemory`（短期状态+步骤轨迹+压缩摘要）+ `LongMemory`（JSON 持久化、30 天衰减、命中增强、同 key 覆盖）。 |
| `guard.py` | 护栏：轮次/预算/deadline + 开源三条防循环 + 成本上限 + 成功结果缓存。 |
| `loop.py` | `AgentCore.run()`：观察→思考→行动→回灌。标准四步（结构/渲染/闸门/看图）由代码强推 —— **实测模型会随机选 done 或反复调 build_plan，不能靠提示词自觉**。四步之后才把控制权交给模型看图改稿。 |

### 成本优化（用户明确要求）
1. **缓存**：相同工具+参数命中直接回灌，不再花钱；幂等工具（build_plan/quality_gate/render_article）按工具名缓存，换参数也不重复调。
2. **预算护栏**：默认单次任务 2 元，超额前拦下。
3. **达标短路**：闸门/审计是确定性工具，cost=0。
4. **摘要投喂**：只给模型任务状态+最近 6 步，不喂全部历史。
5. **原生优先**：原生 tool call 比 JSON 提示词省 token。

### 验收（`_test_agent.py`）
- 护栏单测：预算超限拦下、缓存命中 ✓
- 记忆单测：短期摘要、长期 recall + 衰减 ✓
- 双轨实测（`_test_dual.py`）：dsv4.1 原生返回 `tool_calls`；force_json 走降级也正确解析 ✓
- Agent 端到端：**build_plan → render_article → quality_gate → screenshot → done**，
  产出 13781 字符 HTML，**只花 0.5 元、缓存命中 4 次** ✓
- 全回归：四老路径 + 五皮肤 + 对比度全绿 ✓

### 施工中踩的坑（已进 pitfalls）
- `agent_assistant` 绑定是空的 → Agent 拿不到模型，把失败当 done；已绑到 dsv4.1。
- 同步 CRUD 在 async 循环里会阻塞 → 执行器丢线程池。
- lambda 包 async 函数拿到 coroutine → 统一 `inspect.isawaitable` 再 await。
- 工具返回 json.dumps 字符串被双重包装 → 执行器统一解开；`absorb` 兼容摊平/包装两种形态。
- 模型随机选 done/重复工具 → 标准四步由代码强制，不靠提示词。

### 下一步（未做）
- 把 `AgentCore` 接进 `routes/ai.py:ai_assemble_article`（生产路由，本轮没接）。
- 前端控制台 + SSE 事件流。
- 摘掉 CowAgent（9899）调用分支。

---

## 第五部分：第 78 批 —— 抄 DeepSeek Harness + 小循环跑通

用户："参考 DeepSeek Harness 或别的开源 Agent 代码，再抄一抄改一改；把小循环先建起来，至少先能用起来。"

### 从 DeepSeek Harness 学到的（一手源码 agent.ts）
- **一切皆插件**：模型/工具/循环/调度/UI 全是 Cordis 插件，配置层组合，不改源码。
- **append-only 事件日志**：模型看到的一切（系统提示、工具调用、结果、注入）写同一份日志；
  恢复/分叉/回放共享它。循环本体只是"写日志的状态机"。
- **Inbox 双队列**：`next-turn`（新任务）vs `next-step`（本轮注入）；
  第一步取 next-turn，后续步取 next-step。
- **Phase 三态**：idle / maintenance / running。
- **sticky 停止原因**：`max-tokens` 一旦触发，后续正常步不能覆盖。
- **工具调用流水线**：Hook → 审批 → 权限 → 沙箱 → 超时 → 执行 → 结果改写/记录。

### 抄进来的三样
1. `services/agent_core/session.py`：轻量 append-only 事件日志（seq + 时间 + kind），
   `stop_with()` 实现 sticky 停止原因，`save/load` 可回放。接入 loop 的每一步。
2. 观察里明确区分"已具备/待做"（✓/✗ 进度行），相当于 next-step 注入的轻量版。
3. 循环终止原因写进 `turn/end` + `agent/stop`，不再只有 trace。

### 新增能力：联网搜资料
- `builtin_tools._web_search()`：抓 Bing 结果页，抽外部链接+锚文本+摘要（不依赖 b_algo 类，
  它改版频繁）。中英文查询都实测可用；代理偶发 502，Agent 自己重试成功。
- 注册为 `web_search` 工具，cost=0。

### 运行入口（用户要的"能用起来"）
`backend/agent_run.py`：一条命令跑完整任务。
```
python agent_run.py --goal "..." --article <文字文件> --budget 2.0 --turns 14 --out <目录>
```
只给题目+文字（可选图片），Agent 自己搜→出结构→渲染→过闸门→截图→审计→交付。

### 实测（`docs/refs/agent_runs/riemann_live2/`）
- 第一次跑：11 步、66.5s、37989 字符 HTML、0.5 元；模型前四步一直想选 web_search，
  被代码强推覆盖 → 优化 SYSTEM prompt，明确"前四步代码强推，看进度行选工具"。
- 第二次跑：**7 步、61.3s、27968 字符 HTML、0.5 元、缓存命中 5 次**。
  轨迹：build_plan(forced) → render → gate → screenshot → **audit_layout(模型自选)** → done。
- 事件日志 22 条，每一步的 decide/call/result 都有序号，可回放。
- 截图确认：无破图、章头统一、白卡层次正常，是能用的成品。
- 四老路径 + `_test_agent.py` 回归全绿。

### 下一步（未做）
- 接生产路由（现在是 CLI 入口，老流程仍不受影响）。
- 前端 SSE 时间线（session 事件流已经具备数据源）。
- 摘掉 CowAgent 9899。
- 更多工具：编辑器 CRUD 工具、图片工具、子 Agent（DeepSeek 的 Spawn/Fork）。

---

## 第六部分：第 78 批 P3 —— Agent 接进产品（生产路由 + 前端时间线）

用户："继续" —— 接着把小循环从 CLI 接成产品里能用的。

### 后端
- `routes/ai.py:AssembleRequest` 加 `mode="agent"`、`agent_budget`、`agent_turns`。
  `mode=agent` 分支跑 `AgentCore.run()`，产出 HTML **继续走原来的确定性出厂链**
  （对比度/保真/微信兼容一条都不跳过）。
- 老流程（skeleton/free）包在 `if mode != "agent":` 里，一行逻辑没改 —— 实测 skeleton 仍正常。
- 会话日志写到 `data/agent_runs/<时间戳>/`（升级不覆盖区），每次任务一个目录，不互相覆盖。
- 新增两个只读端点：
  - `GET /api/ai/agent-sessions` —— 会话列表
  - `GET /api/ai/agent-session/{id}` —— 完整事件流（append-only，可回放；id 用时间戳格式校验防穿越）

### 前端
- `WorkflowNode.vue` 装配节点加「驱动」单选：骨架（稳定·快）/ Agent 内循环（会看图·自己搜）；
  Agent 模式显示预算输入 + 事件时间线（最多 14 条，含步数和花费）。
- `AiWorkflow.vue` 请求体传 `mode/agent_budget/agent_turns`，结果存 `skeletonInfo`。
- build + `_sync_dist.py` 已同步到三个 dist 目录。

### 验收（真实 HTTP，不是直接调函数）
- `mode=agent`：39.5s / 7 步 / 15635 字符 HTML / 0.5 元 / 16 条事件；
  日志落 `data/agent_runs/20261130-123203/`，两个端点都能读到。
- `mode=skeleton`：17315 字符 HTML，老流程零影响。
- 四老路径 + 五皮肤 + 对比度 + 前端构建全绿。

### 踩坑
- `routes/ai.py` 里 `json` 是函数内 import，模块级端点用 `json.load` 会 NameError → 模块级加 `_json`。
- 批量删 pyc 触发安全策略（≥50 个）→ 不删，uvicorn 按时间戳重载即可。
- Python 脚本包 try/except 块改缩进极易错 → 回退后用整块脚本处理，别手工改。

### 现状
P0（工具注册表）✅ P1（双轨）✅ P2（内循环/记忆/护栏）✅ P3（生产路由/前端时间线）✅
P4（摘 CowAgent 9899、迁移深度工具）未做。

---

## 第七部分：P4 已落地（第 79 批）—— 摘掉 CowAgent，助手住进产品里

用户原话："整个工作室可以自己内部做一个 agent，而不是用外接的那个插件。"
P3 只是把 Agent 接进了装配节点；P4 把外接的 CowAgent（9899 iframe）也换成了自家的。

### 7.1 摘掉外接 Agent
- `App.vue`：删除 `chatUrl = http://127.0.0.1:9899/chat` 与那个 `<iframe>`，
  悬浮面板里换成 `components/AgentConsole.vue`。面板 380×560 → 440×620（要放输入+预览）。
- `env_check.py`：不再检查 `plugins/cowagent`，改成一行"工作室助手 = 内置 Agent 内核（不依赖 9899）"。
- 启动器仓库（content-studio-v2）全库 grep 无 9899/cowagent 引用，不需要改。

### 7.2 循环支持两种模式
`AgentCore(mode=...)`：
- `article`：把文章做成推文。前四步（结构/渲染/闸门/截图）仍由代码强推。
- `auto`：通用助手。路径全交给模型；工具结果全字段回灌；终点是 `answer` 工具。

为了"auto 一定能给出人话"，加了两道保险：
①同工具连撞两次缓存 → `agent/stall` 跳出；②还没 answer 就补一次不给工具的纯文本总结。

### 7.3 新增四个工具（深度手脚）
| 工具 | 作用 | 组 |
|---|---|---|
| `get_article(id)` | 读一篇文章标题+正文（默认剥 HTML） | editor |
| `deco_pick(cat,hue,n,seed)` | 按色相从素材库挑花纹/分隔线 | editor |
| `vision_review(html)` | 截图+视觉模型审稿，返回 ≤3 条具体问题（0.2 元） | vision |
| `answer(text)` | 交出给人看的结论，循环收束 | chat |

`vision_review` 是 `screenshot` + `chat_with_vision` 的合并，Agent 一步就能"看图说话"，
不用先截一次再自己读路径。审图 prompt 明说"分屏交界处被截断不算缺陷"。

### 7.4 边跑边看（不用等 80 秒才知道在干嘛）
- `Session` 支持路径：每条事件 `tmp+replace` 原子落盘，读的人不会读到半个 JSON。
- `POST /api/ai/agent-chat` 接受前端生成的 `session_id`（`\d{8}-\d{6}`），
  用同一个目录名建工作区；前端每 1.2s 轮询 `GET /api/ai/agent-session/{id}` 刷新时间线。
- `Session.timeline()` 补上 tool/choice/chars/cached/fallback 字段（以前只有 kind，时间线是空的）。

### 7.5 验收（真实 HTTP + 真浏览器）
| 场景 | 结果 |
|---|---|
| 通用模式（巡检） | 5 步 / 0.053 元 / 17 事件；答出"20 篇里只有 141 值得重排，142 是同组稿" |
| 通用模式（破图检查） | 3 步 / 0.026 元；答出 142 里有未插图位（"点击插入图片"+图注）、头图是内嵌 SVG 不会破 |
| 做推文模式（4748 字） | 8 步 / 85s / 64505 字符 HTML / 0.754 元 / 保真 0.99 / 字号 4 档 |
| 装配节点 mode=agent | 见下表，老链路继续走确定性出厂 |
| 装配节点 mode=skeleton | 50905 字符 / 52s / 保真 0.99，老流程零影响 |
| 浏览器实测 | 浮球→面板→输入→运行，3 秒内出现事件流；结论 241 字正常显示（`docs/refs/agent_panel.png`） |

### 7.6 没做的（明确留白）
- **子 Agent（Spawn/Fork）**：暂不接。当前没有必须委派的场景，加了只会让花费翻倍；
  等"一次任务要同时做三件独立的事"出现再加，护栏（深度=1、预算切分）已想清楚。
- **编辑器写操作**（插入块/改文字）：属于破坏性工具，要配 `confirm=True` + 前端确认弹窗，
  单独一批做，不和读工具混在一起上。

---

## 第八部分：界面 / 工具覆盖 / 应急预案 / 记忆（第 79 批下半）

用户三问：界面太简陋（要参考别的 Agent）、工具是否覆盖全应用、循环坏了有没有自救、记忆系统怎么样。
这一节逐条回答，改动都已在代码里。

### 8.1 界面：从"输入框 + 事件列表"改成对话式

参考的四个现成做法：
- **Claude / ChatGPT**：消息流分左右（用户气泡右、助手正文左），成品单独一块（Artifact），不把工具日志塞进正文。
- **Cursor / Copilot**：工具调用是一行行"动作"，带状态与耗时，默认折叠、点开看细节。
- **Manus**：一条"执行过程（N 步）"汇总行，跑的时候实时展开，跑完自动收起。
- **DeepSeek Harness 的 Inbox**：步骤状态（running / ok / fail）用统一标记，不靠文字猜。

落地（`components/AgentConsole.vue` 全量重写）：
| 区域 | 做法 |
|---|---|
| 顶部 | 历史（带条数）/ 新对话 / 记忆条数（hover 看最近任务） |
| 消息流 | 用户气泡 + 助手区；助手区 = 执行过程 + 结论 + 成品卡 |
| 执行过程 | 汇总行「执行过程 · N 步 · ¥x」，展开后每行 ✓/✗/! + 图标 + 名称 + 参数 + 耗时（用事件时间戳算，不用后端 `_ms`——它常是 0） |
| 结论 | 轻量排版（只认 `**粗体**` 和 `` `代码` ``，先转义再替换，绝不 v-html 原始模型输出） |
| 成品卡 | 预览（640 宽按 0.62 缩放塞进面板）/ 复制 / **存草稿**（直接进文章库） |
| 中断 | 运行中"发送"变"停止"；中断后给"从检查点继续跑" |
| 历史 | 列最近 20 次（目标 / 步数 / 花费 / 时间），点开回放事件流 |
| 输入区 | 自适应高度，Enter 发送、Shift+Enter 换行；"贴正文"折起来不占地方，发送后自动收起 |

顺手修掉的两个隐性问题：
- 浮球容器的 `mousedown.preventDefault()` 会让面板里的输入框永远拿不到焦点（见 pitfalls 79-1）。
- 直接把 `push` 进数组的原始对象改字段，Vue 不重渲染 —— 必须拿数组里的代理对象再改（79-8）。

### 8.2 工具覆盖：11 → 15，能覆盖到的与刻意不做的

应用侧能力（`routes/` 共 24 个文件、`services/` 45 个模块）归成 7 类，对照如下：

| 能力域 | 应用里有什么 | Agent 工具 | 覆盖 |
|---|---|---|---|
| 文章 | 增删改查/回收站/发布/HTML 导入 | `list_articles` `get_article` `save_article` | ✅ 读+建；**改/删刻意不给**（破坏性） |
| 排版生产线 | 骨架/皮肤/组件/图组/框纸/轮播 | `build_plan` `render_article` `quality_gate` `audit_layout` `wechat_check` | ✅ 全链 |
| 视觉 | 渲染截图、视觉模型 | `screenshot` `vision_review` | ✅ |
| 素材 | 素材库 1585 张、花纹/分割线 | `list_images` `deco_pick` | ✅ 查+挑；上传/裁剪不做 |
| 采集 | 抓网页图片、解析 HTML | `fetch_article` | ✅ 正文+配图 |
| 研究 | —— | `web_search` | ✅ |
| 图片处理 | 裁剪/旋转/加水印/SAM 抠图/ComfyUI 生图 | 无 | ❌ 刻意：这些要有"人看图"的闭环，Agent 盲调只会烧钱 |
| 系统 | 模型配置/备份/文件夹/标签 | 无 | ❌ 配置类不该让 Agent 碰 |

判断标准：**能确定性复现、结果可自动校验的才做成工具**；要人眼判断的（修图/生图）留给人。
`wechat_check` 这次补强了：除了原有的 div/style/语义标签，还查 `position:absolute`、`clip-path`、
flex `gap`、`data:` 图片、SMIL 动画数量 —— 这几条是真发出去会变形的。

### 8.3 紧急预案：坏了怎么自救（六层，都有实测）

| 层 | 机制 | 触发条件 | 效果 |
|---|---|---|---|
| 1 | **单工具看门狗** | 任一工具执行超过 `timeout`（AI 类 240–300s，截图 120s） | 该步标失败、循环继续，不会整条卡死 |
| 2 | **模型抖动重试** | `ask()` 返回无工具且带 error | 立刻重问一次；仍失败则 `stop_with("model_failed")`，带着已有产物退出 |
| 3 | **渲染自愈** | `render_article` 失败（结构 JSON 不可用） | 清掉 `raw_plan`、重出一次结构再渲染（只许一次） |
| 4 | **熔断** | 不同工具连续失败 3 次 | 立即停（环境问题再试只是烧钱），错误写进事件流 |
| 5 | **检查点续跑** | 每步写 `state.json`（mem 快照 + 护栏状态）；`POST /api/ai/agent-resume` | 从断点接着跑，**不重花已经花过的钱** |
| 6 | **崩溃兜底** | 循环里任何未捕获异常 | `AgentCore.run` 外壳从 `state.json` 把 html/answer 捞回来，返回半成品 + 错误 |

实测证据：
- **续跑**：手工造一个"只有结构、没有 HTML"的会话 → `agent-resume` → render/闸门/截图/结论全线走完，
  **只花 0.038 元**（结构复用，没有重新出结构）。
- **自愈**：把 `raw_plan` 改成非法 JSON → 事件流出现 `agent/self_heal` → 重新出结构 → 渲染成功 →
  最终 HTML 14437 字符，Agent 在结论里自己写"第一次解析失败，已自动 heal"（花 0.557 元，主要是重出结构的钱）。
- 这轮还真的抓到两个致命 bug：`stop_with("blocked", reason=why)` 与形参撞名 → 整个请求 500（79-6）；
  续跑时旧的 `_done_tools` 缓存会让"坏结构"看起来渲染成功，自愈测试必须先清缓存（79-7）。

### 8.4 记忆系统：现在有什么、缺什么

| 层 | 实现 | 生命周期 | 现状 |
|---|---|---|---|
| 任务记忆 | `TaskMemory`：状态 + 轨迹 + 工具历史；每步落 `state.json` | 单次任务 | ✅ 可快照/恢复（续跑的地基） |
| 会话日志 | `Session`：append-only 事件，边跑边落盘 | 单次任务，可回放 | ✅ 前端时间线、历史回放都吃它 |
| 跨任务记忆 | `LongMemory`：`data/agent_memory.json`，30 天半衰期、命中加成 | 长期 | ✅ 这轮补上 `remember_run()`：目标/模式/步数/花费/成败/用过的工具；`GET /api/ai/agent-memory` 可读 |
| 版式经验 | `LongMemory.remember("layout", …)` | 长期 | ⚠️ 只有渐进迭代写 `design_state`，主链路几乎不写 —— **是缺口** |
| 用户偏好 | `user_settings.json`（浮球位置等） | 长期 | ⚠️ 与 Agent 记忆不互通 |

明确的三个缺口（按优先级）：
1. **版式经验没沉淀**：跑成功的皮肤/章头/图组没写进记忆，下次还是从零挑。
   → 下一步在 `render_article` 成功后记一条 `(主题色, 皮肤, head, frame, 图组)`，装配时作为先验。
2. **没有语义检索**：现在是"最近 N 条"，不是"和这次任务相关的 N 条"。语料小（<500 条）时够用，
   上千条后要换向量或关键词倒排 —— 现在不值得引库。
3. **编辑操作不记**：用户在编辑器里改了什么（字号、框、图）没回流给 Agent。
   `opLog` 已经在记，缺一条"把 opLog 归并成偏好"的管线。

一句话总结：**短期记忆（当前任务）够用且能续跑；长期记忆有骨架但只喂了半张嘴** ——
跑过的任务会记，学到的版式还没记。

---

## 第九部分：大记忆与会话管理（第 80 批）

用户四问：
1. 是不是还缺"大记忆"（存到硬盘里的）？
2. 会话管理呢？
3. 一次对话里的记忆能不能长期留存？
4. 重启电脑后还在不在？

**第 79 批的真实状态是：三条都答不上。** 前端 `messages` 是内存里的 `ref`，刷新就没；
每轮都新开一个 `agent_runs/<ts>/` 目录，同一次对话的多轮串不起来；模型每轮只看前端传的
"最近 8 条"，前端一刷新就归零。`agent_memory.json` 里确实有东西，但只有任务流水 + 一条
几乎不写的 `design_state`，模型自己看不到。

### 9.1 先看 DSH 是怎么做的（一手材料）

DSH 的会话在 `~/.dsh/sessions/<cwd 编码>/session-<uuid>/session.jsonl.zstd`：
- **append-only JSONL**，逐行一个事件；写入后再按 zstd 分帧压缩（`session.v4.jsonl.zstd` 是升级格式）。
- **头一行是元数据**：`cwd / origin / delegationDepth / parentSession / title`
  （`read-session-headers.mjs` 专门为了读这一行写了个"二分找第一个 zstd 帧"的解压器）。
- 事件类型（真机直方图）：`session`（头）、`session/title-llm-request`（**自动起标题**）、
  `step/start`、`tool/call`、`approval/asked`、`assistant/chunk`、`text-chunks`、`reasoning-chunks`、`session/end-seed`。
- 另有 `workspace.json` 注册表（会话列表的来源）、`dsh-session-archive`（归档）、`dsh-usage`（用量）。
- 压缩相关的 `compaction / summarize / prune / truncate / continuation / preseed` 事件类型在代码里留着，
  最新那个会话里没触发（短会话不必压）。

对照下来我们缺的是：**会话身份、会话列表、对话落盘、跨轮上下文、压缩、归档/删除**。
zstd 分帧、父子会话（subagent）、workspace 注册表这三样**刻意不做**：
我们一次对话几十条消息，纯 JSON 够快；没有子 Agent 就没有父子关系；会话数量级 < 1000，扫目录够。

### 9.2 落地：`services/agent_core/thread.py`

    data/agent_threads/<id>/thread.json     元数据 + 消息（不含 HTML 正文）
    data/agent_threads/<id>/msg-<n>.html    第 n 条助手消息的成品（大文本单独放）

- **id 与 run 目录同构**（`YYYYMMDD-HHMMSS`），但目录分开：`agent_threads/` 是对话，
  `agent_runs/` 是单次执行（事件流 + 检查点）。一条 thread 里多轮，每轮 `run` 字段指回它的事件流。
- **成品不进 json**：14KB 的 HTML 塞进 thread.json，几十轮就变几百 KB，列表页读一次就要全解。
  改成 `msg-<n>.html`，前端点"预览/复制/存草稿"时才按需拉。
- **原子写**：`thread.json.tmp` → `os.replace`，读的人不会读到半个 JSON。
- **压缩**：≤12 条原文全给；超过就把最早那批压成"用户原话 + 助手结论"的规则摘要，
  `summary_upto` 记住压到第几条（**幂等**，重复调用不会二次压缩）。
  DSH 用 LLM 摘要，我们对话短、且用户反复强调省成本 —— 规则摘要足够，`summarize_with_llm` 留了钩子没开。
- **搜索**：`list_threads(q=)` 同时命中标题、摘要、最近 40 条正文。
- **归档/置顶/重命名/删除**：`archived / pinned / title`，删除是整目录（含成品）。

### 9.3 端点

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/ai/agent-threads?q=&archived=&limit=` | 会话列表（置顶优先、按更新时间倒序）+ 全库统计 |
| GET | `/api/ai/agent-threads/{id}` | 一个会话的完整消息（刷新恢复靠它） |
| GET | `/api/ai/agent-threads/{id}/html/{n}` | 第 n 条消息的成品 HTML（按需） |
| PATCH | `/api/ai/agent-threads/{id}` | 重命名 / 归档 / 置顶 |
| DELETE | `/api/ai/agent-threads/{id}` | 删除 |
| POST | `/api/ai/agent-forget` | 忘掉一条长期记忆 |
| GET | `/api/ai/agent-memory` | 任务流水 + 版式经验 + 事实 + 会话统计 |

`POST /api/ai/agent-chat` 多了 `thread_id`：不传就按本轮 `session_id` 新建，返回里带 `thread_id` 与 `thread_title`。
**上下文从磁盘取**（`Thread.context()`），不再依赖前端传的 `history` —— 这是"刷新之后还能接着聊"的关键。

### 9.4 长期记忆：从"有骨架"到"模型真能看到"

| 层 | 落在哪 | 谁写 | 谁读 |
|---|---|---|---|
| 任务记忆 TaskMemory | 内存 + `state.json` | 每步自动 | 循环自己（+ 续跑） |
| 会话消息 | `agent_threads/<id>/thread.json` | 每轮 append | `Thread.context()` → 观察开头 |
| 会话摘要 | 同上 `summary` 字段 | `compact()` | 同上 |
| 任务流水 run | `agent_memory.json` | 收尾自动 | 记忆面板 / 提示 |
| 版式经验 layout | `agent_memory.json` | **render 成功后自动**（这轮补上的） | 观察开头（article 模式） |
| 事实/偏好 fact/pref | `agent_memory.json` | 用户说"记住/以后/每次…" | 观察开头（两种模式都给） |

三个真改动：
1. **`prompt_hint` 支持多 kind + 预算**：以前只喂 `layout`，而 layout 只有渐进迭代才写 ——
   等于模型什么都看不到。现在 `["fact","pref","layout"]` 一起给，总长 ≤320 字，只读一次磁盘。
2. **版式经验真的开始沉淀**：`render_article` 成功就记 `(主题/皮肤 → 章数/保真/一致性)`。
   实测跑完一篇 4 章短文后：`排版经验：默认风格: sections 4、fidelity 1.0、consistency 1.8`。
3. **事实记忆**：用户说"记住：以后排版都用暗色底"，收尾时存成 fact，下一轮观察里就有。
   实测第二轮（不带任何 history）回答："你让我记住的排版偏好有两条：排版一律用暗色底、标题不超过三行。"

### 9.5 前端：会话侧栏 + 记忆面板

- 顶栏：「会话 N」开关、「新对话」、当前会话标题（超长省略号）。
- 会话侧栏：搜索框（300ms 防抖）、每行标题 + `消息数 · 花费 · 更新时间`、hover 出 `✎ 重命名 / ★ 置顶 / × 删除`。
  删除要**点两下**（第一下变"确定?"，3 秒后复位）。
- 记忆面板：点「记忆 N」展开 —— 记住的事实（可逐条 ×）、做过的任务、版式经验。
- `localStorage` **只存一个 `cs_agent_thread`**（上次在哪个会话）。消息本体一律从后端拉。
  这样换浏览器、清缓存、换设备都还能读到；会话被删了也不会崩（404 → 静默回空态并清 key）。

### 9.6 验收（真 HTTP + 真浏览器）

| 场景 | 结果 |
|---|---|
| 两轮对话（只给 thread_id，不给 history） | 第 1 轮 2 步 / ¥0.018；第 2 轮 **1 步 / ¥0.008**，直接答出上一轮内容 —— 上下文来自磁盘，且省了一次工具调用 |
| 刷新页面（`reload`） | 消息 2 条 + 上一轮结论原样恢复 |
| **杀进程重启后端** | `GET /agent-threads/20261130-141727` 仍返回 4 条消息、标题、累计花费 |
| 长期记忆闭环 | 第 1 轮"记住：暗色底+标题不超三行" → 第 2 轮问"我让你记住什么" → 答对两条 |
| 会话列表 / 搜索 | 2 条列表正常；搜"文章" 2 条，搜"zzz无人区" 0 条并给空态文案 |
| 删掉的会话被 localStorage 指着 | 打开面板静默回空态，无报错，key 自动清 |
| 记忆面板 | 三个分区 + 空态文案正确；事实可单条忘掉 |
| 版式经验 | 短文装配后写入 `默认风格 {sections:4, fidelity:1.0}` |
| 回归 | 短文 `mode=agent` 6 步 / 19527 字符 / ¥0.548 / 37.8s，老链路未动 |

### 9.7 还缺什么（明确留白）

1. **语义检索**：现在是子串匹配 + "最近 N 条"。几百条以内够用，上千条要换倒排/向量 —— 不值得现在引库。
2. **跨设备**：会话在 `data/` 下，跟机器绑定。要跨设备得同步目录（网盘/对象存储），不是当前需求。
3. **编辑操作回流**：用户在编辑器里改字号/框/图，`opLog` 有记，但没有"归并成偏好"的管线 —— 这是下一个真缺口。
4. **会话自动归档**：现在要手动归档；90 天没动的可以自动归档（数据量小，不着急）。
5. **标题用 LLM 起**（DSH 有 `session/title-llm-request`）：我们用首句截断，零成本。真需要再开。

## 第十部分：计费后置 / 图片 / 文件 / 思考等级（第 81 批）

用户的四个问题，逐条落到代码：

| 问题 | 结论 | 落地位置 |
|---|---|---|
| 计费能不能不显示在每段对话上 | 能，已搬走 | 面板里删掉所有 `¥`；新增 `GET /api/ai/agent-usage` + 设置 →「工作室助手」页签 |
| 能不能发图片 | 能，且是真"看见" | `POST /api/ai/agent-upload` + 控制台粘贴/拖拽/选图 + `see_image` 工具 |
| 能不能读电脑文件 | 能，有白名单 | `read_file` / `list_dir` / `find_files` + `fsguard` 可读目录 |
| 能不能改电脑文件 | 能，但只写授权目录 | `write_file` + 沙箱默认 + 覆盖前 `.bak` + 敏感目录黑名单 |
| 有没有思考推理等级 | 有，三档 | 控制台右下角 / 设置里的默认值；后端 `EFFORT` → 温度/token/轮次/预算 |

### 10.1 计费为什么必须搬到后台

原来每个助手气泡的"执行过程"右边挂 `¥0.75`，会话列表也带金额。用户的原话：
**"计费另算，不用显示到每段对话上，可放到设置之类的后台统计中。"**

- 界面：`AgentConsole.vue` 里 4 处 `¥` 全删（步骤头 / 会话行 / 记忆面板 / 记忆抬头）。
- 统计：`services/agent_core/usage.py`，两个来源**按 run id 去重**——
  会话里每轮的 `cost/steps/mode/tools`，以及**没有对话线程**的装配节点运行
  （`data/agent_runs/*/state.json` 的 `guard.spent`）。只读一处会少算，两处相加会重算。
- 呈现：6 个数字卡（累计/轮次/会话/每轮均价/每轮步数/总步数）+ 近 N 天柱状图
  + 按模式 + 工具榜 + 最近 20 轮。柱状图是纯 div，不引图表库（离线包要能跑）。

### 10.2 图片：不是"传上去"就算，得真看见

链路上有三个必须打通的点，缺一个就会退化成"模型假装看见了"：

1. **上传**：`/agent-upload` 用 PIL `verify()` 验真图（不信后缀），落
   `data/uploads/agent/<日期>/<sha1>.png`，返回 `/uploads/...`。
2. **站内地址 vs 文件路径**：视觉通道按**文件**读图，`/uploads/x.png` 在它眼里不存在，
   会被静默丢掉（模型只会说"没看到图"）。`_see_image` 先把 `/uploads/...` 翻成
   `UPLOAD_DIR` 下的绝对路径，找不到就如实报错。
3. **让它先看再答**：obs 里写明"附了 N 张图 + 地址 + 还没看过图"，
   `CHAT_SYSTEM` 第 8 条要求先 `see_image`。端到端实测：只发一张图，
   工具序列 `['see_image']`，答"暖棕色纯色块"（原图 `(200,120,40)`）✅。

图片同时进 `render_article` 的 `image_urls` —— 发图+正文 = 直接当配图。

### 10.3 文件：给手脚，但把边界写死在代码里

`services/agent_core/fsguard.py` 是唯一入口，四条规则：

1. 两个圈：可读（程序目录/数据目录/桌面/文档/下载）、可写（`data/agent_workspace`，其余要用户加）。
2. `realpath` 归一后判圈内；相对路径一律落沙箱（不猜 CWD）。
3. 黑名单：`.ssh/.gnupg/AppData/Windows/Program Files/node_modules/.git`、
   `id_rsa/*.pem/*.key/.env/*.db` 一律拒，哪怕被加进根目录。
4. 写前备份：覆盖已有文件先写 `<name>.bak-<时间戳>`；不支持删除文件（不给模型删除权限）。

`read_file` 支持文本类与 `.docx`（zip + 正则取 `word/document.xml`，不装 python-docx）；
PDF/Excel 明确报"暂不支持，先转 txt/md"，不假装能读。

### 10.4 思考等级：改的是"想多久"，不是流程

| 档 | 问答（预算/轮次） | 做推文 | 温度 | 单步 token |
|---|---|---|---|---|
| 快 | 0.6 元 / 6 轮 | 1.5 / 10 | 0.5 | 900 |
| 标准 | 1.0 / 8 | 2.0 / 12 | 0.3 | 1200 |
| 深 | 2.0 / 14 | 3.0 / 16 | 0.2 | 2048（+先列计划的 system 前缀） |

前端只传 `effort`，预算/轮次由后端 `_effort_limits` 定（以前前端自己拍 `budget/turns`，
和后端默认值两套数）。做推文的"结构→渲染→闸门→看图"四步**不受档位影响** ——
档位只管想多久，不管流程（用户要的是可控，不是每次都换做法）。

### 10.5 验收

| 项 | 结果 |
|---|---|
| `_test_p81.py`（接口/工具/档位/附件注入） | 7 组全绿；工具 20 个 |
| 上传 | 48×32 PNG → `w/h` 正确；伪造图片 400 |
| 越界写 | `D:/content-studio/backend/_hack.txt` → 拒，并指路"设置 → 工作室助手" |
| 敏感读 | `C:/Windows/win.ini`、`.ssh/id_rsa` → 拒 |
| 覆盖写 | 不带 `overwrite` 拒；带上则生成 `.bak-时间戳` |
| 真模型看图 | `see_image` 正确描述颜色（¥0.072 / 2 步） |
| 面板 | 截图确认：无任何 `¥`；「图片」按钮、档位按钮、粘贴/拖拽提示在位 |
| 设置页 | 4 张卡（用量/权限/档位/能力边界）结构完整，30 天柱状图标签隔 5 天一个不重叠 |

### 10.6 仍留白

1. **PDF/Excel 读不了**（没装 pypdf/openpyxl）——需要时再引依赖，别硬编。
2. **写操作没有"人点头"环节**：现在靠"只能写授权目录 + 自动备份"兜底；
   要真正逐次确认，得做一个 pending-approval 的 UI 回路（DSH 的 `approval/asked`）。
3. **图片只进不出**：助手能看图，但不能生成/改图（生图是另一条链路）。
4. 装配节点里的 Agent 仍自带 `agent_budget` 参数，没接 `effort` —— 那是给批量流水线的，暂不动。

## 第十一部分：文档 / 面板 / 三档权限 / 截图 / 自升级（第 82 批）

用户的五个诉求，逐条落地：

| 问题 | 结论 | 落地位置 |
|---|---|---|
| 能读 Word/PDF 吗 | 能：docx/pdf/xlsx/pptx + 文本 | `fsguard.read_text` + `/agent-upload-doc` |
| 对话框太小、功能不全 | 620×780 起，可拖拽改尺寸并记住；空态四张能力卡 | `App.vue` / `AgentConsole.vue` |
| 升级链路要应急预案 | 暂存→校验→快照→哨兵，起不来自动回滚 | `services/selfupgrade.py` |
| 权限分三档 | 仅阅读 / 授权文件夹 / 完全权限（带警告） | `fsguard` + 设置页 |
| 截图 / 读公众号细节 | `shot_page` + `wechat_inspect` | `builtin_tools.py` |

### 11.1 文档：解析放在服务端，模型只拿正文

- `.docx`：zip + 正则取 `word/document.xml`（不引 python-docx）
- `.pptx`：`ppt/slides/slideN.xml` 里的 `<a:t>`，按页码拼
- `.xlsx`：openpyxl `read_only + data_only`，每表最多 400 行
- `.pdf`：pypdf 前 60 页 **只取文本层**
- `.doc/.xls/.ppt`：老二进制格式一律提示"另存为新格式"，不硬解

**扫描版 PDF 的判定**：不是"字数少"，而是"抽出来是空串"。一页封面可能只有十几个字，
按字数判会把正常 PDF 误报成扫描件（这批真踩了）。

上传链路：浏览器选文件/拖入 → `POST /api/ai/agent-upload-doc` → 存原件到
`data/uploads/agent/docs/<日期>/` → 解析 → 返回 `{name,kind,chars,text}`。
前端只把 `text` 放进请求，正文**不进会话文件**（几万字会把 `thread.json` 撑爆，
`add_user` 只记名字与字数）。

排版场景：文档 + "排成推文" → 后端把文档正文当 `article`，直接走四步强推。

### 11.2 面板：从 480×640 到"能干活"

- 默认 **620×780**，右下角斜纹手柄可拖拽改大小；尺寸存 `user_settings.json`
  的 `chatPanelSize`（换电脑也跟着走），窗口缩小时重新钳回视口。
- 空态从"一行示例句"换成 **四张能力卡**：读文档 / 拆公众号 / 看页面 / 排推文。
- 输入区三个附件入口：贴正文 / 图片 / **文档**；文档 chip 显示文件名与字数，可单条移除。
- 拖拽进来时按类型分流：图片走 `/agent-upload`，文档走 `/agent-upload-doc`。

### 11.3 三档权限：把"能做什么"做成用户能理解的开关

| 档 | 读 | 写 | 典型用途 |
|---|---|---|---|
| 仅阅读 | 授权目录 | **全拒**（连沙箱也不给） | 让它看稿子但不许动文件 |
| 授权文件夹（默认） | 授权目录 | 仅"可写"目录（默认沙箱） | 日常 |
| 完全权限（带警告） | 全盘 | 全盘（覆盖前备份） | 明确知道自己在干什么 |

**完全权限也不放开**：Windows/System32/Program Files/AppData/.ssh/.gnupg、
`id_rsa`、`*.pem/*.key`、`.env` —— 这些不是"能力"，是事故。界面上选 full 会立刻
出现红色警告条，保存才生效。

### 11.4 截图与公众号细节

- `shot_page(url|article_id, width, selector, full)`：无头 Edge 打开**真实页面**截图，
  返回绝对路径，再用 `see_image` 看。用于"编辑器有没有错位/图有没有加载"，
  和 `screenshot`（把一段 HTML 渲染成图）分工不同。
- `wechat_inspect(url)`：返回标题/公众号/作者/发布时间/字数/段落数/图数/视频音频/
  表格/SVG/动画数、字号分布、颜色分布、结构小标题、图文字比。模仿排版前先看这份，
  比 `fetch_article` 的"标题+正文+图"细一层。

### 11.5 自升级：四道闸 + 启动哨兵

```
upgrade_begin  → 清空暂存，写 meta
upgrade_write  → 只写 data/upgrades/stage/files/<rel>（backend/、frontend/src/、VERSION.txt）
upgrade_validate → 暂存里的 .py 逐个 py_compile；.js 逐个 node --check；
                   改了前端可顺带 npm run build --outDir dist_up_xxx
upgrade_apply  → 先快照（snap-<id>，含被覆盖文件原件 + dist/index.html）
                 → 覆盖线上 → 挂 pending.json(state=booting, boots=0) → 清暂存
重启          → main.py 在 **import routes 之前** boot_check：
                 起得来 → startup 事件 confirm_boot → state=ok
                 起不来（第二次启动仍是 booting）→ 自动 rollback 后继续启动
```

为什么哨兵必须在 import 之前：上一次升级若让某个模块 import 就崩，进程会在导入
阶段退出；哨兵放在最前面才能在下一次启动时先把文件还原，再让后面的 import 读到旧代码。

**仍然存在的边界**：如果 `main.py` 自身被改成语法错误，进程连哨兵都进不去。
所以 validate 会对 `main.py` 也做 py_compile；并且 apply 之前必须校验通过，
`force` 只留给明确知道原因的人。

`data/upgrades/` 与 `data/agent_perm.json` 都在数据目录，升级与换机器都不会被覆盖。

### 11.6 验收

| 项 | 结果 |
|---|---|
| `_test_p82.py` | 4 组 24 项全绿（docx/pptx/xlsx/pdf、老格式、分段读、三档权限、升级回滚、工具面） |
| `_test_p81.py` 回归 | 全绿（新增权限档不影响老接口） |
| 文档上传 | 319B docx → 解析 30 字正文，返回 kind/chars/url ✅ |
| 文档问答 | 真模型 1 步回答（不发工具调用，直接用注入的正文）✅ |
| shot_page | 无头 Edge 截 8001 首页，1280×900，3.7s ✅ |
| 升级 HTTP | 坏代码 validate 失败且 apply 被拒；好代码 apply 落盘 + PENDING；rollback 删除新增文件 ✅ |
| 面板 | 620×780 → 拖拽到 690×830，`user_settings.json` 记住 ✅ |
| 截图 | `p82_settings.png` / `p82_upgrade.png` / `p82_chat.png` / `p82_chat_panel.png` |

### 11.7 仍留白

1. 扫描版 PDF 仍要 OCR（工具只如实说读不了，不硬编）。
2. 升级后需要**用户重启**才生效，界面上还没做"一键重启"。
3. 升级只能改代码，不能改数据模型 / 依赖（加依赖仍需人工 pip / requirements）。
4. `wechat_inspect` 目前解析的是服务端拿到的 HTML；JS 动态渲染的号可能取不到正文。

## 第十二部分：文档"像人一样看"（第 83 批）

用户的原话是这件事的判据：

> 读 PDF 和读 Word，他们根本和你不一样嘛。你不也是截图、截完图再读的吗？
> 你就把他设计得和你一样就可以。

上一批（82）做的是"抽文本层"：pypdf 抽 PDF、zip+正则抽 docx。那条路对正常文件够用，
但它只是**解析字节**，不是**看文件**。扫描件、图片版合同、靠版式说话的 PPT、
图文混排的报表，在字节层面就是"空的"，于是助手只能说"读不了"——而人（和模型）
读这些的方式是：**把页面变成图，然后看图**。

### 12.1 链路

```
Word/PPT/Excel ──[本机 Office COM]──→ PDF ──[pymupdf]──→ PNG 页图 ──[视觉通道]──→ 文字
PDF ─────────────────────────────────→ PDF ──[pymupdf]──→ PNG 页图 ──[视觉通道]──→ 文字
图片 ───────────────────────────────────────────────────→ 本身就是一页
```

- `services/agent_core/docvision.py`：`ensure_pdf`（Office→PDF，带缓存）、
  `render`（PDF→PNG，`parse_pages` 支持 `1-3,5`）、`read_vision`（一页一次视觉调用）、
  `cleanup`（启动清 7 天前的页图）。
- Word/PPT/Excel 走 `DispatchEx`（另起一个进程），不抢用户已打开的文档；
  用完 `Quit` 自己那个实例。没有 Office 的机器退到 LibreOffice（`soffice --convert-to pdf`）。
- 转换结果按「路径+大小+修改时间」缓存成 `data/agent_doc_pages/_cache/<key>.pdf`：
  Word 转 PDF 要几秒，同一份文件看第二页不该再转一遍。

### 12.2 两条路怎么选（这是关键设计）

| 场景 | 走哪条 | 为什么 |
|---|---|---|
| 正常 PDF / docx / pptx / xlsx | `read_text` 抽文本 | 快（毫秒）、准（原字不丢）、不花钱 |
| 抽出来是空串（扫描件/图片版） | **自动**改 `read_vision` | 字节里没字，只能看页面 |
| 有文本层，但要看版式/表格/图注 | `see_doc` 指定页码 | 文本层拿不到"哪块更大、哪列对齐" |
| 老 `.doc/.xls/.ppt` | 先转 PDF 再抽文本 | 别把"另存为"这种活推回给用户 |

`read_file` 拿到的结果里带 `source: "text" | "vision"`，模型和用户都能看出这一条是
"读出来的"还是"看出来的"。前端文档 chip 上会多一个黄色小标签 `看图 Np`。

### 12.3 成本与边界

- 一页一次视觉调用（约 ¥0.01~0.03/页，取决于视觉模型）。所以：
  `read_file` 自动看图**默认只读前 3 页**；`see_doc` 默认 3 页、硬上限 8 页；
  上传附件自动 OCR **最多 6 页**。要更多得显式给 `pages`。
- 页图 DPI=150（A4 → 1241×1754），够认字，也不至于把图撑到几 MB。
- 一页读出的文字截到 5000 字，避免一页表格把上下文吃光。
- 第 82 批记的"扫描版 PDF 要 OCR"这条留白，这一批就补掉了 —— OCR 不是引一个新引擎，
  而是复用已有的视觉通道。

### 12.4 验收

| 项 | 结果 |
|---|---|
| `_test_p83.py` | 19 项全绿（渲染/need_vision/真模型读扫描件 3600 元/工具降级/Office 转换/权限/工具面） |
| 扫描件识别 | 造一份"只有图没有文本层"的 PDF → `read_file` 自动 `source=vision`，读出 `INVOICE 2026-11 / To: Content Studio / Total: 3,600 CNY` |
| 真对话 | 只给路径问"这份 PDF 写了什么" → 2 步 5.6s，答出合同首页、甲方、12,800 元，并主动提示"条款正文可能不在这页" |
| docx/pptx/xlsx 页图 | 三份都由 Word/PPT/Excel 转 PDF 再渲染，视觉读出的文字与原文一致；xlsx 表格转成 Markdown 表 |
| 老 `.doc` | COM 转 PDF → 抽文本，`kind=doc`，不再要求用户另存 |
| 上传接口 | 扫描件 `POST /agent-upload-doc` → `source=vision, ocr_pages=1`，正文 59 字 |
| 界面 | 文档 chip 显示 `51 字 · 看图 1p`；能力边界卡片文案已更新（截图 `p83_caps.png`、`p83_chat_ocr.png`） |

### 12.5 仍留白

1. 手写体/极低分辨率扫描件仍会读错字——工具会标 `[?]`，但不保证。
2. 一张 A4 摊两页（书页扫描）不会自动切分，读出来会混在一起。
3. 页数很多的 PDF（>20 页）目前要分次 `see_doc`，没有做"整本一次读完"。
4. 视觉读表格靠模型，复杂合并单元格可能失真；要精确数字仍应走 openpyxl。
