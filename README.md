macro-data

公开市场宏观数据，每工作日自动更新并提交 `macro.json`：

| 数据 | 来源 | 内容 |
|---|---|---|
| 10Y/30Y 国债到期收益率 | 中国债券信息网 | 近 25 个月末值 + 最新交易日 |
| 750 日移动平均国债即期曲线 | 中国债券信息网 | 上年末 vs 最新，1–50 年全期限 |
| 上证指数 / 沪深300 / 中证500 | 东方财富 | 本年初至今日线收盘 |

全部为公开行情数据，供下游页面通过 raw 直链读取（CORS 放行）。

## 运行方式

- `.github/workflows/macro.yml`：每工作日 20:00（北京时间）运行 `fetch_macro.py`，
  有变化则自动 commit；也可在 Actions 页手动触发。
- `fetch_macro.py` 零第三方依赖（Python 3.9+），可本地手动执行：
  ```bash
  python fetch_macro.py macro.json
  ```
- 单一数据源失败时自动沿用上一次成功的数据，不会清空输出。

## 重新部署记录（备查）

1. Public 仓库，根目录四个文件：`fetch_macro.py`、`macro.json`、`README.md`、
   `.github/workflows/macro.yml`（GitHub 拖拽上传会跳过 `.` 开头目录，
   workflow 文件须用 `Add file → Create new file` 按路径创建）。
2. workflow 的 `contents: write` 权限是自动提交的前提，字段勿改。
3. 数据使用方读取地址：`https://raw.githubusercontent.com/<owner>/<repo>/main/macro.json`。
