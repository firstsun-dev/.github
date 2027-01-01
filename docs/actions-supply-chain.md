# GitHub Actions 供應鏈安全標準

本文件定義 `firstsun-dev` 組織的 GitHub Actions 供應鏈安全標準、共用驗證工作流用法、本地工具操作方式，以及各 repo 導入範本。

## 組織政策總覽

| 項目 | 標準做法 | 驗證機制 |
| --- | --- | --- |
| **External Actions（Workflow 內）** | 一律使用**大版號 Tag**（`^v[0-9]+$`，例如 `actions/checkout@v6`、`actions/upload-artifact@v7`、`docker/setup-qemu-action@v4`）＋官方 Lockfile `.github/workflows/actions.lock`；**禁止細版號（如 `@v6.1.0`）、手寫裸 SHA 或浮動分支**（`@main` / `@master`） | `github/gh-actions-lock@verify/v0.5.1`（`--verify`）＋ `$/actions/supply-chain-policy` |
| **無大版號 Tag 之少數特例** | 僅針對上游確實未發布大版號 Tag 的 Action（例如 `github/gh-actions-lock@verify/v0.5.1`、pre-1.0 的 `zizmorcore/zizmor-action@v0.10.0`），可透過 `policy_allow_non_major` 明確 opt-in 指定精確 `owner/repo`（禁止萬用字元；仍必須是版本 Tag 且受 `actions.lock` 鎖定） | `$/actions/supply-chain-policy`（預設嚴格大版號） |
| **Reusable Workflows（`jobs.<id>.uses`）** | 鎖定完整 **40 碼小寫 Commit SHA**，建議加上版本註解（例如 `@<40-char-sha> # v2.10.2`）；**禁止 `@main` / `@master` 或版本 Tag** | `$/actions/supply-chain-policy` ＋ `zizmor`（`unpinned-uses`） |
| **獨立 Composite Actions（`actions/**/action.yml`）** | 內部呼叫外部 Action 時鎖定 **40 碼小寫 Commit SHA**（可帶 `# vX.Y.Z` 註解）；同 repo 呼叫請用 `$/actions/...` | `$/actions/supply-chain-policy` ＋ `zizmor`（`unpinned-uses`） |
| **依賴自動更新** | `.github/dependabot.yml` 啟用 `github-actions` 並設定 `cooldown: default-days: 7` | `zizmor`（`dependabot-cooldown`） |
| **Lockfile 與政策驗證** | 呼叫共用 Reusable Workflow `_workflow-supply-chain.yml` | PR / Push CI Gate |
| **安全靜態稽核** | `zizmor`（`zizmorcore/zizmor-action`），原生支援 `.github/workflows/actions.lock` | `_workflow-supply-chain.yml` |

> **為什麼 Reusable Workflows 與 Composite Actions 仍需鎖 40 碼 Full SHA？**
> GitHub 官方 `actions.lock` 目前尚未支援鎖定跨 repo 的 Reusable Workflow 呼叫（[`github/gh-actions-lock#179`](https://github.com/github/gh-actions-lock/issues/179)）以及獨立的 `action.yml` 定義（[`github/gh-actions-lock#183`](https://github.com/github/gh-actions-lock/issues/183)、[`#264`](https://github.com/github/gh-actions-lock/issues/264)）。因此這兩處維持 40 碼 Full SHA，`zizmor` 的 `unpinned-uses` 會自動忽略已受 `actions.lock` 保護的 Workflow External Actions，同時繼續嚴格檢查 Reusable Workflows 與 Composite Actions。

---

## 本機開發者工具：`gh actions-lock`

### 安裝與升級

```bash
gh extension install github/gh-actions-lock
# 升級至最新版
gh extension upgrade actions-lock
```

### 常用指令

```bash
# 首次導入或修改 workflow 的 uses: 後，產生／更新 .github/workflows/actions.lock
# 請務必加上 --no-narrow，以保留大版號 Tag（例如 @v6、@v7），避免被自動改寫為細版號（@v6.1.0）
gh actions-lock --no-narrow

# 唯讀驗證（CI 同等檢查：確認 lockfile 完整、未過期、且上游 commit 可達）
gh actions-lock --verify

# 離線覆蓋率檢查（適合 pre-commit，不驗證上游來源）
gh actions-lock --verify-local

# 主動重新解析已移動的大版號 Tag 至上游最新 commit（僅在確認上游變更安全後使用）
gh actions-lock --relock
```

> **重要原則**：切勿手動編輯或刪除 `.github/workflows/actions.lock`。若發生合併衝突，請先從預設分支還原 lockfile（`git checkout origin/main -- .github/workflows/actions.lock`），再重新執行 `gh actions-lock --no-narrow` 並檢視 diff。

---

## 共用驗證 Workflow：`_workflow-supply-chain.yml`

### Caller Workflow 範本

在目標 repo 新增 `.github/workflows/supply-chain.yml`（請將 `<40-CHAR-SHA>` 換成 `firstsun-dev/.github` 對應 release tag 的完整 40 碼 commit SHA）：

```yaml
name: Supply Chain Check

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

concurrency:
  group: supply-chain-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  supply-chain:
    name: Supply Chain
    uses: firstsun-dev/.github/.github/workflows/_workflow-supply-chain.yml@<40-CHAR-SHA> # v2.x.y
    with:
      # 預設使用組織 self-hosted `linux` runner（fork PR 會自動降級至 `ubuntu-24.04`）
      # 公開 repo 或未掛載 self-hosted runner 的 repo 可改傳 `ubuntu-latest`
      runner: linux
```

> 一般 caller repo 透過 `_workflow-supply-chain.yml` 呼叫即可，**不需要**設定 `policy_allow_non_major`。僅當該 repo 自身的 workflow 直接使用了上游確實無大版號 Tag 的外部 Action 時，才在 `policy_allow_non_major` 以換行或逗號列出精確 `owner/repo`（不接受萬用字元 `*`）：
>
> ```yaml
>     with:
>       runner: linux
>       policy_allow_non_major: |
>         some-org/pre-1-0-action
> ```

若 repo 的 workflow 有引用**其他私人 repo** 的 Action，預設 `GITHUB_TOKEN` 無法讀取該私人 repo，請改傳具 `Contents: read` 權限的 GitHub App token 或 PAT（否則可改用 `lockfile_args: '--verify-local'`）：

```yaml
    secrets:
      LOCKFILE_TOKEN: ${{ secrets.ACTIONS_LOCK_READ_TOKEN }}
```

### Inputs / Secrets 一覽

| 參數 | 類型 | 預設值 | 說明 |
| --- | --- | --- | --- |
| `runner` | string | `linux` | 執行 runner label（相容 `linux` 與 `ubuntu-latest`；fork PR 自動強制改用 `ubuntu-24.04`） |
| `lockfile_args` | string | `--verify` | 傳給 `gh-actions-lock` 的旗標（例如 `--verify` 或 `--verify-local`） |
| `policy_check_actions` | boolean | `true` | 是否同時檢查 `actions/` 與 `.github/actions/` 內的 composite action |
| `policy_allow_non_major` | string | `''` | 可選的 opt-in 清單（換行或逗號分隔之精確 `owner/repo[/subpath]`），僅供上游無大版號 Tag 的少數特例使用；預設嚴格要求 `^v[0-9]+$` |
| `zizmor_inputs` | string | `.` | 傳給 `zizmor` 掃描的路徑 |
| `zizmor_collect` | string | `workflows,actions,dependabot` | `zizmor` 收集範圍（涵蓋 workflows、composite actions 與 dependabot 設定） |
| `zizmor_persona` | string | `regular` | `zizmor` 稽核人格：`regular` / `pedantic` / `auditor` |
| `zizmor_min_severity` | string | `medium` | 觸發失敗的最低嚴重等級：`informational` / `low` / `medium` / `high` |
| `zizmor_min_confidence` | string | `''` | 可選的最低信心等級過濾：`low` / `medium` / `high` |
| `zizmor_online_audits` | boolean | `true` | 是否啟用 `zizmor` 線上稽核（`known-vulnerable-actions`、`archived-uses`、`impostor-commit` 等） |
| `zizmor_config` | string | `''` | 自訂 `zizmor.yml` 路徑；留空時優先使用 caller repo 的 `.github/zizmor.yml`，否則套用組織預設 `zizmor.default.yml` |
| `LOCKFILE_TOKEN` (secret) | secret | `github.token` | 供 `gh-actions-lock` 與 `zizmor` 讀取跨 repo 私人 Action 使用 |

---

## Dependabot 範本（`.github/dependabot.yml`）

每個導入供應鏈標準的 repo 皆應於 `.github/dependabot.yml` 納入 `github-actions` 並設定至少 7 天冷卻期（`cooldown.default-days: 7`）：

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: weekly
      day: monday
      time: "09:00"
      timezone: Asia/Taipei
    cooldown:
      default-days: 7
    commit-message:
      prefix: "ci(deps)"
    labels:
      - dependencies
      - github-actions
    groups:
      github-actions:
        patterns:
          - "*"
```

> Dependabot 更新 `github-actions` 時，會同步更新 workflow 中的版本 Tag（以及 Reusable Workflow 的 40 碼 SHA）與 `.github/workflows/actions.lock`。

---

## `zizmor` 設定與例外處理

組織預設設定位於 [`actions/supply-chain-policy/zizmor.default.yml`](../actions/supply-chain-policy/zizmor.default.yml)：

- 保留 `unpinned-uses` 啟用（`zizmor >= 1.32` 會自動識別 `.github/workflows/actions.lock`，不誤報已鎖定的 External Actions，但仍會抓出未鎖 40 碼 SHA 的 Reusable Workflows 與 Composite Actions）。
- 啟用 `dependabot-cooldown` 並要求至少 `7` 天冷卻期。
- 預設門檻 `min_severity: medium`，攔截 `template-injection`、`excessive-permissions`、`dangerous-triggers`、`unpinned-uses`、`github-env`、`impostor-commit`、`known-vulnerable-actions` 等中高風險問題。

若個別 repo 有經過審查的合理例外，請優先使用行內註解並說明原因，例如：

```yaml
# zizmor: ignore[github-env] -- intentional: parses vetted KEY=VALUE pairs into GITHUB_ENV
```

或於該 repo 新增 `.github/zizmor.yml` 進行精準的 `filename.yml:line` 忽略（`_workflow-supply-chain.yml` 會自動偵測並優先載入）。**禁止在 repo 層級全域關閉 `unpinned-uses`、`template-injection` 或 `excessive-permissions`。**

---

## Phase B 各 Repo Rollout 步驟

1. 確認本 repo（`firstsun-dev/.github`）此標準 PR 已合併並切出新版本 tag（例如 `v2.11.0`），記下該 tag 對應的 40 碼 commit SHA。
2. 在目標 repo：
   - 將所有 Reusable Workflow 呼叫改為 `...@<40-char-sha> # v2.11.0`。
   - 確認所有 External Actions 皆使用**大版號 Tag**（`^v[0-9]+$`，如 `@v6`、`@v7`、`@v4`；移除細版號、手寫裸 SHA 或 `@main`）。
   - 新增 `.github/workflows/supply-chain.yml` 呼叫 `_workflow-supply-chain.yml@<40-char-sha>`。
   - 補齊／更新 `.github/dependabot.yml`（含 `github-actions` 與 `cooldown: default-days: 7`）。
   - 執行 `gh actions-lock --no-narrow` 產生 `.github/workflows/actions.lock`（保留大版號 Tag）。
   - 本機執行 `gh actions-lock --verify` 與 `zizmor --collect=workflows,actions,dependabot --min-severity=medium .` 確認零違規。
3. 開 PR 驗證 `Supply Chain` check 通過，完成後視需要納入 Branch Protection Required Checks。
