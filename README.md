# macro-data · 精算看板宏观数据自动更新

每工作日 20:00（北京时间）自动抓取并提交 `macro.json`：

| 数据 | 来源 | 内容 |
|---|---|---|
| 10Y/30Y 国债到期收益率 | 中国债券信息网（中债估值） | 近 25 个月末值 + 最新交易日 |
| 750 日移动平均国债即期曲线 | 中国债券信息网（保险业接口） | 上年末 vs 最新，1–50 年全期限 |
| 上证指数 / 沪深300 / 中证500 | 东方财富 | 本年初至今日线收盘 |

看板 HTML 打开时通过 `raw.githubusercontent.com`（CORS 放行）读取最新 `macro.json`，
取不到时自动回退到文件内嵌的静态快照，邮件分发的单文件两种方式都能正常打开。

## 一次性部署步骤（约 5 分钟）

1. **注册 GitHub**：打开 <https://github.com> → Sign up，用邮箱注册免费账号。
2. **建仓库**：右上角 `+` → `New repository`：
   - 名字随意，例如 `macro-data`
   - 选 **Public**（raw 直链需要公开仓库；数据本身全是公开市场数据，无敏感信息）
   - 勾选 `Add a README file` → `Create repository`
3. **上传 4 个文件**（仓库页 → `Add file` → `Upload files`，把整个文件夹内容拖进去）：
   - `fetch_macro.py` — 抓取脚本
   - `macro.json` — 首份数据（已本地生成）
   - `README.md` — 本文件
   - `.github/workflows/macro.yml` — 定时任务（拖入时保留文件夹结构）
4. **手动跑一次验证**：仓库页 → `Actions` 标签 → 左侧选「更新宏观数据」→
   右侧 `Run workflow` → 等约 1 分钟出现绿色对勾，说明自动更新链路通了。
5. **把 raw 地址发给 WorkBuddy**：地址格式如下（替换成你的用户名和仓库名）：
   `https://raw.githubusercontent.com/你的用户名/macro-data/main/macro.json`
   WorkBuddy 会把它写进看板 HTML，实时化即完成。

之后无需任何操作：每个工作日自动更新；连续失败时会沿用最后一次成功的数据，看板不会空窗。

## 手动本地更新（可选）

```bash
python fetch_macro.py macro.json   # 零第三方依赖，Python 3.9+
```
