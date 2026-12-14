# 模型兼容性实测汇总

| 厂商 | 模型名称 / 版本 | 实测日期 | 结果 | 复现命令 |
|---|---|---|---|---|
| Agnes API Hub（OpenAI 兼容网关） | `Agnes-3.0-Pro` / `agnes-3.0-pro` | 2026-12-14 | PASS | `python scripts/model_compat.py --provider agnes` |
| DeepSeek 官方 API | `DeepSeek-V4-Pro` / `deepseek-v4-pro` | 2026-12-14 | PASS | `python scripts/model_compat.py --provider deepseek` |
