# 模型兼容性验证记录：Agnes API Hub（OpenAI 兼容网关）

- 模型：`Agnes-3.0-Pro`（API 模型 ID：`agnes-3.0-pro`）
- 接入方式：MCP stdio（`python -m audioboard_copilot mcp`）+ OpenAI 兼容 function calling
- API 主机：`apihub.agnes-ai.com`
- 时间：2026-12-14 19:47:41
- 耗时：16.1 s
- 结论：**通过**

## 工具调用

1. `check_project`({"path": "fixtures/eprj3/555呼吸灯板"}) → 返回 4840 字符
2. `check_project`({"path": "artifacts/model_compat/555_broken"}) → 返回 5085 字符

## 模型最终输出

```json
{"good_status":"PASS","good_pass_count":31,"broken_status":"FAIL","broken_fail_rules":["P18"],"broken_measured_mm":0.076,"broken_limit_mm":0.150}
```

## 判分

| 检查项 | 结果 |
|---|---|
| 调用了 check_project | PASS |
| good_status PASS | PASS |
| good_pass_count 31 | PASS |
| broken_status FAIL | PASS |
| broken_fail_rules 仅 P18 | PASS |
| 实测值 0.076 mm | PASS |
| 阈值 0.15 mm | PASS |

用量：`{"completion_tokens": 285, "prompt_tokens": 5359, "total_tokens": 5644, "completion_tokens_details": {"reasoning_tokens": 236, "text_tokens": 49}, "prompt_tokens_details": {"cached_tokens": 128}}`
