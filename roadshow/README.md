# 上线评估路演文稿（8 页 · 12-31 现场初稿）

面向主编 / 业务主管的决策简报：1 上线结论、2 工作流改造、3 两条硬证据、4 失效案例与止损、5 适用范围与禁区、6 运行成本与回退、7 成员贡献、8 现场修订记录。

## 文件

- `上线评估路演_8页初稿.pdf`：当前导出版本（16:9，正好 8 页）
- `roadshow_8pages.html`：源文件（浏览器可直接打开；改完用下方命令重新导出 PDF）

## 当前状态（2026-12-30 初稿）

- 第 1–6 页内容已齐；第 1 页上线结论暂定「**仅限小范围试用**」，请组长确认。
- 第 7 页三位成员的一句话贡献与「关键决策」为初稿，**请袁玉明、郭櫻本人确认或直接修改措辞**。
- 第 8 页「现场修订记录」为 12-31 现场评审后填写，1 月 1 日 18:00 前更新终版。
- 所有数字与 `MODEL_CARD.md`、`results/eval_summary.csv`、`results/audit_group_fairness.csv` 一致；改动数字前请先核对 `results/`。

## 重新导出 PDF

改完 `roadshow_8pages.html` 后在仓库根目录执行（Edge 路径按本机实际位置）：

```bash
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless --disable-gpu \
  --no-pdf-header-footer \
  --print-to-pdf="roadshow/上线评估路演_8页初稿.pdf" \
  "file:///<仓库绝对路径>/roadshow/roadshow_8pages.html"
```

导出后核对仍为 8 页（`/Count 8`）。
