# 龙虾 Skill 拆分图

这个项目里的“龙虾”，本质上可以理解成一组可以复用的 `skill`。

不是一个大而全的单体能力，而是把一件事拆小：

- 哪些负责看数据
- 哪些负责做判断
- 哪些负责发审批
- 哪些负责真执行
- 哪些负责记忆和权限
- 哪些负责接外部消息

这样拆的好处是：

- 逻辑单一，后面更容易维护
- 每个 skill 都能单独替换
- 新增渠道时可以直接复制一套
- 可以先分析，再审批，再执行

## 1. 分析 Skill

这类 skill 的核心作用是“看数据、做分析、给结论”。

对应到当前项目，主要就是 `channels/` 下面的分析龙虾和 `prompts/` 里的提示词。

### 典型分析 Skill

- 展现分析 skill
  - 看曝光、覆盖、频次、拿量
  - 对应：`douyin_impression_analyst_lobster`
- 点击分析 skill
  - 看 CTR、CPC、点击量、点击吸引力
  - 对应：`douyin_click_analyst_lobster`
- 转化分析 skill
  - 看 CVR、CPA、转化链路、落地页承接
  - 对应：`douyin_conversion_analyst_lobster`
- 预算分析 skill
  - 看 ROI、预算利用率、放量空间、止损线
  - 对应：`douyin_budget_analyst_lobster`
- 素材分析 skill
  - 看创意衰减、文案、画面、钩子
  - 对应：`douyin_creative_analyst_lobster`
- 人群分析 skill
  - 看定向质量、低意向流量、人群浪费
  - 对应：`douyin_audience_analyst_lobster`
- 时段分析 skill
  - 看高转化时段、低效时段、预算分配
  - 对应：`douyin_schedule_analyst_lobster`
- 结构分析 skill
  - 看广告组/计划是否重复、内耗、分散
  - 对应：`douyin_structure_analyst_lobster`
- 异常分析 skill
  - 看突降、突涨、审核异常、学习失败
  - 对应：`douyin_anomaly_analyst_lobster`

## 2. 汇总 Skill

这类 skill 的作用是“把多个分析结果压成老板能看懂的一段结论”。

### 主要职责

- 归纳多个分析龙虾的结论
- 统一口径
- 解释冲突结果
- 产出最终摘要

### 对应位置

- `channels/base.py` 里的 `SummaryLobster`
- 各渠道目录里的 `summary_lobster`

## 3. 决策 Skill

这类 skill 的作用是“从分析结论里生成下一步动作建议”。

### 主要职责

- 把问题转成动作
- 把建议转成待执行方案
- 过滤不允许执行的动作
- 输出动作风险等级

### 对应位置

- `channels/base.py` 里的 `OperationLobster`
- 各渠道目录里的 `operation_lobster`

### 常见动作

- 创建广告
- 修改广告
- 调整预算
- 暂停广告
- 恢复广告
- 调整人群
- 替换素材

## 4. 审批 Skill

这类 skill 的作用是“在真正执行前，先让人确认”。

### 主要职责

- 把待执行动作转成审批单
- 保存审批状态
- 支持确认、拒绝、继续执行
- 记录审批审计日志

### 对应位置

- `core/approval.py`
- `core/stores/mysql_memory.py`
- `core/runtime.py`
- `core/langgraph_flow.py`

## 5. 平台执行 Skill

这类 skill 的作用是“真正对接抖音、快手、微信视频号的报表和投放接口”。

### 主要职责

- 拉报表
- 执行创建/修改/暂停/调预算
- 调平台 API
- 回传执行结果

### 对应位置

- `platforms/douyin.py`
- `platforms/kuaishou.py`
- `platforms/wechat_video.py`

### 典型方法

- `fetch_metrics()`
- `apply_action()`

## 6. 记忆 Skill

这类 skill 的作用是“记住这个用户之前聊过什么、偏好什么、上次执行到哪了”。

### 主要职责

- 读取最近消息
- 生成滚动摘要
- 提取结构化事实
- 保留审批记录和执行记录
- 按 `user_id` 维护独立历史

### 对应位置

- `core/stores/mysql_memory.py`
- `core/runtime.py`
- `core/langgraph_flow.py`
- `core/models.py`

### 目前记忆分层

- 最近消息
- 摘要记忆
- 结构化事实

## 7. 权限 Skill

这类 skill 的作用是“决定这个用户能看什么、能做什么”。

### 主要职责

- `openid -> user_id`
- `user_id -> 权限策略`
- 平台可见范围控制
- 动作可执行范围控制
- 审计变更记录

### 对应位置

- `core/stores/mysql_identity.py`
- `core/identity.py`
- `api/access.py`

### 常见权限维度

- 能看抖音 / 快手 / 微信视频号哪些平台
- 能不能创建广告
- 能不能修改广告
- 能不能调预算
- 能不能暂停广告
- 能不能直接执行

## 8. 接入 Skill

这类 skill 的作用是“把微信、飞书、企业微信这些外部消息变成项目内部命令”。

### 主要职责

- 接收回调
- 解析消息
- 提取用户 ID
- 转成统一命令结构
- 把回复发回去

### 对应位置

- `connectors/wechat_official.py`
- `connectors/feishu.py`
- `connectors/wecom.py`
- `api/webhooks/`

## 9. 总调度 Skill

这类 skill 的作用是“把上面所有 skill 串成一条完整链路”。

### 主要职责

- 接用户命令
- 找到对应用户上下文
- 做权限校验
- 路由到渠道 skill
- 等审批
- 继续执行

### 对应位置

- `orchestrators/global_lobster.py`
- `core/runtime.py`
- `core/langgraph_flow.py`

## 一个完整 Skill 流程

```text
用户发消息
-> 接入 skill
-> 身份 skill
-> 权限 skill
-> 记忆 skill
-> 总调度 skill
-> 渠道分析 skill
-> 汇总 skill
-> 决策 skill
-> 审批 skill
-> 平台执行 skill
-> 结果回传 skill
```

## 后面怎么扩展

如果以后要再加新渠道，最稳的拆法就是：

- 给渠道补分析 skill
- 给渠道补汇总 skill
- 给渠道补操作 skill
- 给平台补执行 skill
- 给权限补动作范围
- 给接入补消息回调

这样整个项目就会一直保持“skill 化”，不会越长越乱。

