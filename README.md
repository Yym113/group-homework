# B站短视频标题爆款预测分类器

《大数据与人工智能》课程核心实践《分类器建模与严谨评测实操》· 3 人组

> **在线作品集与交互演示**：https://yym113.github.io/group-homework/ （作品集首页，内含发布前初筛试算、评测简报与完整审计报告）

- 袁玉明（Yym113）：数据采集与口径统筹、统一总表、零泄漏核验、岗位调研、DATA_CARD、本人标注（#1）
- 刘晓燕（robin01-sw）：三档阶梯对照、指标与阈值、MODEL_CARD、评测脚本与演示页（#2）
- 郭櫻（koi-gy）：分组误差审计、20 条纯人工盲测、边界清单、评测与审计报告（#3）

## 选题与边界

- **分析单元**：1 条 B站公开短视频稿件（1 行 = 1 个标题）
- **目标**：发布前预测该条表现是否高于同账号常态（爆 / 普通）
- **对标岗位**：新媒体运营岗（真实招聘来源见 `岗位调研.md`）
- **零目标泄漏（课程口径）**：`X` 只含发布前拿得到的信息——标题、三维标签（内容赛道 / 目标受众 / 情绪钩子）、时段、时长、分区，**以及账号此前历史中位数 `acct_hist_median_eng`**（课程明确列为合法 X，"仅上下文基线"即含账号历史中位数）；它同时是相对倍率的分母，属"分母同源"而非发布后结果泄漏，须在分组审计中核查账号体量偏差。播放量、点赞、投币、收藏、评论、转发等发布后结果仅用于相对打标（`y`），严禁入模。若只有一条标题、拿不到账号历史，可退化为仅上下文档使用；本次正式评测未单独设置"仅标题"档
- **相对打标**：`ratio = eng_7d / (账号此前最近 20 条互动中位数 + ε)`，`ratio ≥ 2.0` 判爆；剔除发布不满 7 天的新内容
- **样本**：1071 条有效样本（292 正例，27.3%），14 个公开账号，脱敏后入库

## 目录结构

```
├── DATA_CARD.md              # 数据集说明卡（字段表 + 获取时间点 + 相对打标口径）
├── MODEL_CARD.md             # 模型说明卡（阶梯对照 + 分组审计 + 盲测）
├── 岗位调研.md               # 对标运营岗 + 真实招聘来源 + 阈值取舍依据
├── annotation/
│   ├── 标注表_袁玉明.csv       # 358 条人工复核终表
│   ├── 标注表_刘晓燕.csv       # 357 条人工复核终表
│   ├── 标注表_郭櫻.csv         # 356 条人工复核终表
│   └── 标注说明.md            # 三维标签口径与复核规则
├── data/clean/
│   └── analysis_table.csv    # 1071 条统一脱敏分析表
├── scripts/
│   ├── audit_dataset.py      # 数据集核验：零泄漏 / 观察窗 / 去重 / 标签复算
│   ├── build_dataset.py      # 清洗、去重、相对打标
│   ├── split_annotation.py   # 按正负比例 + 账号打散拆三份盲标注表
│   ├── auto_tag.py           # 三维标签规则预标
│   ├── run_eval.py           # 一键复现三档对照与指标
│   ├── export_demo_params.py # 导出离线演示页参数
│   └── predict.py            # 用 Python 给新样本打分（命令行，与演示页同公式）
└── results/
    ├── eval_summary.csv / cv_dev_folds.csv / threshold_scan.csv / feature_importance.csv
    ├── audit_group_fairness.csv / audit_error_cases.csv
    ├── blindtest/            # 20 条纯人工 vs 模型辅助打分表与原始凭证
    ├── eval_brief.html       # 评测简报（含阈值试算器）
    ├── demo_estimator.html   # 离线实机演示页（发布前初筛试算）
    └── 评测与审计报告_郭櫻.pdf # 完整评测与审计报告
```

## 一键复现命令

```bash
py -3.12 scripts/run_eval.py
```

与 `MODEL_CARD.md` 保持一致；Linux/macOS 或已激活对应环境时可用 `python scripts/run_eval.py`。运行前需安装 `pandas`、`numpy`、`scikit-learn`（种子固定 42，输出阶梯对照表、混淆矩阵具体条数、Precision / Recall / Macro-F1 / AUC 等），并确认 `data/clean/analysis_table.csv` 与 `annotation/标注表_*.csv` 已就位。

## 用 Python 给新样本打分（命令行）

`results/demo_estimator.html` 不是静态页面：改标题、历史中位、时段、时长或任一标签，分数会按模型公式实时重算（内嵌的模型参数即 `results/demo_params.json`，由 Python 训练导出）。若需要用 Python 直接打分，可用 `scripts/predict.py`——只依赖标准库，读取同一份参数，结果与网页完全一致：

```bash
# 跑 3 条内置示例
py -3.12 scripts/predict.py
# 一条新样本（title 与 --hist 必填，其余有默认值）
py -3.12 scripts/predict.py --title "《楚门的世界》结尾那扇门到底意味着什么？" --hist 1165 --duration 240 --hour 18 --category 182 --track 影视解说 --audience 影迷剧粉 --emotion 好奇
# 批量：CSV（列名同 analysis_table.csv，可只留用到的列）
py -3.12 scripts/predict.py --csv 新样本.csv
```

输出包含：分数、是否过阈值 0.60、贡献最大的前 4 项、体量档位及对应的复核风险提示。已验证：用该脚本对 `results/test_set_214.csv` 的 214 条逐条复算，与 `results/test_predictions.csv` 中 `score_context_lr` 最大误差 2.2e-16，阈值判定 214/214 一致。`scripts/run_eval.py` 负责训练与全部评测，`scripts/predict.py` 负责对新样本出分，两者共用同一套参数口径。


## 加分项：Python 实时演算演示（答辩后修订）

线上静态页 `results/demo_estimator.html` 是纯前端离线版（浏览器本地算，便于 GitHub Pages 直接看）。答辩后老师要求“每次输入都用 Python 现算”，因此补了一套本地 Python 服务，与离线演示页同一模型公式、同一份参数（`results/demo_params.json`），页面与计算彻底分开：

- `serve_demo.py` —— 本机 Python HTTP 服务（默认 `127.0.0.1:8765`）：`GET /` 返回网页，`POST /api/predict` 现算分数 / 判定 / 贡献项 / 风险提示，并在控制台逐次打印 `#N Python 实时计算 score=...`。
- `predict_demo.py` —— 纯 Python 打分引擎（标准库，参数取自开发集 857 条训练结果，与离线页逐位一致）。
- `results/demo_estimator_py.html` —— 与离线页同一套“剪报手记版 + 动效”样式，但只负责收集输入并 `fetch("/api/predict")`，分数全部由 Python 返回；页面状态条显示 `⚡ Python 实时计算 · 第 N 次 · 耗时 · 时间`；连不上服务时红字提示并退回本地兜底（仅断连兜底）。
- `serve_demo.bat` —— Windows 一键启动（`%~dp0` 相对路径、自动找本机 `py`/`python`，不写死路径）。
- `实时计算_验证说明.md` —— 验证步骤与“怎么证明不是网页自己算”的 checklist。

```bash
# Windows：双击 serve_demo.bat；或在本目录命令行
python serve_demo.py
# 浏览器自动打开 http://127.0.0.1:8765/ ，每改一次输入就向 Python 现算一次
```

验证时对照 `http://127.0.0.1:8765/api/predict` 的返回值、页面状态条与命令行输出三者数值一致（例如示例 A 返回 `score=0.9801, hit=true`）。

## 数据与隐私合规

- 公开仓库只放脱敏表，不含 bvid、昵称、UID、主页链接或个人联系方式
- 不含 API Key、Cookie、账号密码，不含 `.venv` / `node_modules` / 本地模型权重
- 模型输出仅为历史相似传播信号，不构成因果结论，不替代编辑人工把关
