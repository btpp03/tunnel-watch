# tunnel-watch

监视 CF 隧道面板 `panel.btppone.hidns.vip` 的隧道状态，掉线/恢复时推 Telegram。

## 逻辑
- 每次登录面板拉 `/api/list`，对比 `state.json`
- 只推 **新掉线**（up→down）和 **恢复**（down→up）；历史已 down 的 29 条不刷
- 首次运行写基线，之后按变化推送

## 触发
cron-job.org 外部腿触发 GA `workflow_dispatch`（本账号 GA 原生 schedule 不 fire）。
手动：Actions → tunnel-watch → Run workflow，source 填 `manual` 推当前全量汇总。

## secrets
- `TUNNEL_PW` 面板访问密码
- `TG_BOT_TOKEN` / `TG_CHAT_ID` Telegram
- `TG_THREAD_ID`（可选）话题 id

## 数据
`state.json` 存所有隧道的 up/down 快照，GA 每次 commit 回去（contents: write）。
