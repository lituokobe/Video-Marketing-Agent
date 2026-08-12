# 规则模板说明

这份文档说明 `core/rulesets/` 里的规则怎么写、怎么扩展、模型怎么使用这些规则。

## 设计目标

规则层的目标不是替代大模型，而是给大模型一份明确的“硬约束”和“优先级锚点”。

流程是：

1. 先跑平台专属单维规则。
2. 再跑平台通用单维规则。
3. 再跑平台专属交叉规则。
4. 再跑平台通用交叉规则。
5. 把命中的规则、优先级、阈值、建议动作整理成 `rulebook_context`。
6. 再把 `rulebook_context` 连同指标、历史、画像一起交给大模型。
7. 大模型优先遵守规则，规则没有覆盖的地方再补自己的理解。

## 目录结构

每个平台一个文件夹，每个文件夹固定 4 个 JSON：

```text
src/lobster_orchestrator/core/rulesets/
  douyin/
    common_single_rules.json
    platform_single_rules.json
    common_cross_rules.json
    platform_cross_rules.json
  kuaishou/
    common_single_rules.json
    platform_single_rules.json
    common_cross_rules.json
    platform_cross_rules.json
  wechat_video/
    common_single_rules.json
    platform_single_rules.json
    common_cross_rules.json
    platform_cross_rules.json
  common.py
  __init__.py
```

## 优先级顺序

每个平台的规则加载顺序建议按这个顺序理解：

1. 平台专属单维规则。
2. 平台通用单维规则。
3. 平台专属交叉规则。
4. 平台通用交叉规则。

实际执行时：

- 平台专属规则优先于通用规则。
- `priority` 数值越小越优先。
- 如果优先级相同，平台专属先于通用。

## JSON 文件结构

每个 JSON 文件都遵循相同的基础结构：

```json
{
  "platform": "douyin",
  "scope": "platform",
  "kind": "single",
  "thresholds": {
    "target_ctr": 0.025,
    "target_cpc": 3.2
  },
  "rules": []
}
```

字段说明：

- `platform`：平台名，例如 `douyin`、`kuaishou`、`wechat_video`。
- `scope`：`platform` 或 `common`。
- `kind`：`single` 或 `cross`。
- `thresholds`：这个文件里维护的阈值，平台会话时会合并成最终目标值。
- `rules`：规则列表。

## 单维规则模板

单维规则适合处理“一项指标本身不达标”的情况。

常见判断：

- `CTR` 低
- `CPC` 高
- `CVR` 低
- `CPA` 高
- `ROI` 低
- `预算吃满但转化达标`
- `频次过高`
- `展现低于目标`

### 单维规则示例

```json
{
  "rule_id": "douyin.click.3s_hook_low_ctr",
  "dimension": "click",
  "priority": 1,
  "description": "抖音点击低时优先看前三秒钩子和封面",
  "summary_template": "抖音点击率偏低，优先检查前三秒钩子、封面和标题是否足够强。",
  "action": {
    "action_type": "refresh_creative",
    "title": "优先刷新抖音前三秒钩子",
    "payload": {
      "focus": ["hook_3s", "cover", "title"]
    },
    "risk": "low",
    "why": "抖音流量里前三秒和封面影响点击最明显。"
  },
  "matcher": {
    "field": "ctr",
    "op": "lt",
    "value_ref": "target_ctr"
  },
  "priority_dimensions": ["click"],
  "action_priority_types": ["refresh_creative"]
}
```

### 单维规则建议

- 一条规则只解决一个维度的问题。
- 文案要短，结论要明确。
- `priority` 数值越小越优先。
- `action_type` 要稳定，不要随便改名。
- `payload` 里尽量放结构化参数，不要放长篇描述。
- 阈值放到 JSON 里的 `thresholds`，不要写死在 Python 里。

## 交叉规则模板

交叉规则处理“多个维度一起看才有意义”的情况。

常见组合：

- 点击成本低，但转化率低
- CTR 不差，但 CPA 高
- ROI 低，但预算利用率高
- 结构重叠 + 人群质量差
- 低效时段消耗高 + 预算浪费
- 展现不足 + 频次过高

### 交叉规则示例

```json
{
  "rule_id": "douyin.cross.click_low_conversion_low_priority",
  "priority": 1,
  "description": "抖音点击便宜但转化差，优先修承接而不是放量",
  "summary_template": "抖音点击成本不高，但转化率偏低，优先修复承接链路，不要因为 CPC 低就直接放量。",
  "actions": [
    {
      "action_type": "improve_conversion",
      "title": "先修复抖音转化承接",
      "payload": {
        "focus": ["landing_page", "form_path", "lead_path"]
      },
      "risk": "medium",
      "why": "点击便宜但转化差，先修承接。"
    }
  ],
  "matcher": {
    "all": [
      {
        "field": "cpc",
        "op": "lte",
        "value_ref": "target_cpc"
      },
      {
        "field": "conversion_rate",
        "op": "lt",
        "value_ref": "target_conversion_rate"
      }
    ]
  },
  "priority_dimensions": ["conversion", "budget"],
  "action_priority_types": ["improve_conversion"]
}
```

### 交叉规则建议

- 先定义“什么组合才算有问题”。
- 再定义“问题主因是什么”。
- 最后定义“优先动作顺序”。
- `summary_template` 要给出整体判断，不要复述所有单项。

## 阈值怎么维护

阈值优先放在平台目录里的 JSON 文件中。

推荐方式：

- `common_single_rules.json`：放通用默认阈值。
- `platform_single_rules.json`：放平台自己的阈值覆盖。
- `common_cross_rules.json` / `platform_cross_rules.json`：如果某些交叉规则需要单独阈值，也可以放。

运行时会把同一平台下的 4 个 JSON 合并，后面的阈值会覆盖前面的阈值。

## 大模型怎么用这些规则

模型的输入里会带一个 `rulebook_context`，主要包含：

- `thresholds`：当前平台合并后的阈值。
- `single_rules`：当前平台有哪些单维规则。
- `cross_rules`：当前平台有哪些交叉规则。
- `matched_single_rules`：本次命中的单维规则。
- `matched_cross_rules`：本次命中的交叉规则。
- `priority_dimensions`：优先处理的维度顺序。
- `action_priority_types`：优先动作顺序。
- `combined_findings`：规则引擎已经总结出的交叉结论。

模型输出时要遵守这条原则：

- 规则覆盖到的地方，优先按规则说。
- 规则没有覆盖的地方，再用模型自己的理解补充。
- 如果模型判断和规则冲突，以规则为准。

## 新增规则怎么做

### 新增单维规则

1. 打开对应平台目录下的 `platform_single_rules.json` 或 `common_single_rules.json`。
2. 判断这条规则是不是平台专属：
   - 如果是，就放进 `platform_single_rules.json`
   - 如果是通用规则，就放进 `common_single_rules.json`
3. 新增一条规则对象。
4. 设置：
   - `rule_id`
   - `dimension`
   - `priority`
   - `description`
   - `summary_template`
   - `action`
   - `matcher`
   - `priority_dimensions`
   - `action_priority_types`

### 新增交叉规则

1. 打开对应平台目录下的 `platform_cross_rules.json` 或 `common_cross_rules.json`。
2. 判断这条规则是不是平台专属：
   - 如果是，就放进 `platform_cross_rules.json`
   - 如果是通用规则，就放进 `common_cross_rules.json`
3. 新增一条规则对象。
4. 设置：
   - `rule_id`
   - `priority`
   - `description`
   - `summary_template`
   - `actions`
   - `matcher`
   - `priority_dimensions`
   - `action_priority_types`

## 实际建议

- 规则文件只放规则，不放业务流程。
- 业务流程放 `channels/base.py`、`core/rules.py`。
- 新规则先写在对应平台目录，再由 `core/rules.py` 自动加载。
- 后面如果规则越来越多，可以再把 JSON 拆成更细的维度文件，但目前这 4 份 JSON 一个平台已经够清楚。
