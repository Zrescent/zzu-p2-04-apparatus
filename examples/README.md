# 最小调用示例（合成，非正式案例）

本目录是**示意**输入与输出，用来证明接口和完整流程可用，**不冒充平台正式案例结果**。

在 `submission/` 根目录执行：

```bash
python scripts/run.py \
  --case examples/case.json \
  --model examples/model.json \
  --workdir examples/work \
  --outdir examples/out
```

预期产出（`examples/out/`）：

- `apparatus.svg` —— 分层可编辑 SVG（连接/部件/端口/步骤/图例）
- `apparatus.png` —— 真实 PNG 预览
- `apparatus.pdf` —— 真实 PDF
- `correspondence.md` —— 部件/端口/连接/步骤/流向/出处对应表
- `result.json` —— `status=completed`、零校验 error、保留 case_id 与 output_contract

`examples/out/` 与 `examples/work/` 是运行产物，提交时为空或仅作示意；正式评测不读取它们。
