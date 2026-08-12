# 上下文记忆策略

这份文档说明龙虾项目是怎么处理“长历史对话”的。

核心原则只有一句话：

> 数据可以长期保存，但喂给模型的上下文必须分层压缩。

如果把所有历史消息一次性塞给模型，成本会越来越高，速度会越来越慢，回答也更容易跑偏。
所以现在采用的是四层记忆结构。

## 四层记忆

### 1. 最近消息

只保留最近几轮对话给模型看。

当前默认在代码里是 `history_limit=8`，也就是最近 8 条消息左右。

用途：

- 让模型看到最近的上下文
- 保留用户刚刚说过的目标
- 保留当前这次分析需要的直接信息

代码落点：

- [src/lobster_orchestrator/core/stores/mysql_memory.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/mysql_memory.py)
- [src/lobster_orchestrator/core/runtime.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/runtime.py)
- [src/lobster_orchestrator/core/langgraph_flow.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/langgraph_flow.py)

### 2. 摘要记忆

把更早的历史压缩成一段滚动摘要。

当前实现不是把所有历史都重新总结一遍，而是采用“滚动追加”的方式：

- 用户发新消息，就把这条消息压成一句摘要
- 系统回复、审批结果、执行结果，也会压成摘要
- 摘要只保留最近几条重点内容

用途：

- 保留长期目标
- 保留上次分析结论
- 保留用户的偏好和操作习惯

代码落点：

- [src/lobster_orchestrator/core/stores/mysql_memory.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/mysql_memory.py)

### 3. 结构化事实

把关键事实单独提出来，变成模型更容易理解的结构化信息。

当前会记录的事实包括：

- 用户请求的平台
- 允许的平台范围
- 允许的动作范围
- 是否允许执行
- 是否需要审批
- 方案编号
- 审批单编号
- 执行单编号
- 常见关键词，比如“抖音 / 快手 / 视频号 / 创建 / 修改 / 暂停 / 调价 / 确认”

用途：

- 让模型少猜
- 让规则更稳定
- 让不同轮次对话里的关键条件不丢失

代码落点：

- [src/lobster_orchestrator/core/stores/mysql_memory.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/mysql_memory.py)
- [src/lobster_orchestrator/channels/base.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/channels/base.py)

### 4. 画像与相关历史

这是最近新增的一层，用来进一步提高“记忆感”和“召回质量”。

- `memory_profile`：从最近消息、摘要和事实里提炼出来的用户画像，包含常看平台、常用动作、主要分析维度、审批倾向等。
- `related_history`：从历史消息里按关键词召回的相关旧对话，避免把所有历史都塞给模型，但又能把最相关的过去经验带回来。

用途：

- 模型不只看到“最近发生了什么”
- 还能看到“这个用户通常怎么用系统”
- 还可以把和当前问题最相关的旧历史拉回来一起判断

代码落点：

- [src/lobster_orchestrator/core/stores/mysql_memory.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/mysql_memory.py)
- [src/lobster_orchestrator/core/stores/relations/memory_relation.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/stores/relations/memory_relation.py)
- [src/lobster_orchestrator/core/langgraph_flow.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/langgraph_flow.py)

## 实际给模型看的内容

模型不会拿到全部历史，而是拿到下面这些内容：

```text
最近消息
摘要记忆
结构化事实
用户画像
相关历史
当前指令文本
当前渠道分析结果
```

这样做的好处是：

- 上下文不会无限膨胀
- 同一个用户的长期偏好能保留
- 审批和执行链路不会丢状态
- 后面接真数据库时也好扩展

## 当前代码里怎么传

现在 `UserCommand` 里已经有这几个字段：

- `history`
- `memory_summary`
- `memory_facts`
- `memory_snapshot`

在实际流转里：

1. 用户消息先写入存储层
2. 存储层更新摘要和事实
3. 运行时读取最近消息 + 摘要 + 事实 + 画像 + 相关历史
4. `LangGraph` 先 hydrate 上下文，再编排分析和执行流程
5. 渠道龙虾分析时一并传给 AI

相关代码：

- [src/lobster_orchestrator/core/models.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/models.py)
- [src/lobster_orchestrator/core/runtime.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/runtime.py)
- [src/lobster_orchestrator/core/langgraph_flow.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/core/langgraph_flow.py)
- [src/lobster_orchestrator/channels/base.py](D:/php/lobster-orchestrator/src/lobster_orchestrator/channels/base.py)

## 可调参数

现在这套记忆策略有几个容易调的参数：

- `history_limit=8`：最近消息窗口
- `fact_limit=12`：结构化事实最多保留多少条
- `summary_lines=6`：摘要里保留多少行滚动结论

如果以后觉得：

- 上下文太短，就把 `history_limit` 调大
- 摘要太长，就把 `summary_lines` 调小
- 事实太多，就把 `fact_limit` 调小
- 画像太杂，就收紧相关历史的召回关键词

## 未来怎么升级

现在这套是“轻量记忆”，后面可以继续升级成：

- 长期摘要定时重写
- 语义检索召回历史相关片段
- 用户偏好单独建结构化表
- 真 MySQL / 向量数据库持久化

但即使不升级，这一版也已经够支持：

- 同一个 `user_id` 的长历史对话
- 审批前后连续执行
- 多渠道分析场景
- 后续接真数据库的平滑迁移
