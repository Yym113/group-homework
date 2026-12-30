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
│   └── export_demo_params.py # 导出离线演示页参数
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

## 数据与隐私合规

- 公开仓库只放脱敏表，不含 bvid、昵称、UID、主页链接或个人联系方式
- 不含 API Key、Cookie、账号密码，不含 `.venv` / `node_modules` / 本地模型权重
- 模型输出仅为历史相似传播信号，不构成因果结论，不替代编辑人工把关
