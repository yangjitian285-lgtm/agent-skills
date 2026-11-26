# Published Agent Skills

Antigravity / Agent Skills 仕様（`SKILL.md` + `scripts/` + `references/`）に準拠してパッケージ化した公開用スキル集です。
すべてのスキルは **Python 3.10+ 標準ライブラリのみ** で動作し、外部パッケージや有料 API キーを必要としません。

## 収録スキル

| スキル名 | 概要 | 主な前提環境 |
| :--- | :--- | :--- |
| [`windows-pc-diagnostics`](./skills/windows-pc-diagnostics/SKILL.md) | Windows PC の状態診断（CPU・メモリ・ディスク空き/健全性・バッテリー・セキュリティ・更新履歴・GPU・基本情報）を読み取り専用で実行・要約 | Windows 10/11, PowerShell 5.1, Python 3.10+ |
| [`academic-paper-search`](./skills/academic-paper-search/SKILL.md) | Crossref・arXiv・Europe PMC を API キー不要で横断検索し、重複排除・日本語科学用語の英語展開・保守的な著者照合＆OA根拠表示を実行 | Python 3.10+, インターネット接続 |

## 導入方法

### プロジェクト（ワークスペース）で使う
リポジトリ内の `skills/<skill-name>/` フォルダを、対象プロジェクトの `.agents/skills/` 配下にコピーします。

### グローバルで使う（Antigravity）
`skills/<skill-name>/` フォルダを `~/.gemini/config/skills/`（または `.agents/skills/`）配下に配置します。

## セキュリティ・プライバシー方針
- 個人PCの実測ログ（`previous_result.json` 等）、研究室固有の収録リスト・著者エイリアス、認証情報・ローカルDBはすべて除外済みです。
- `windows-pc-diagnostics` は完全ローカル・読み取り専用であり、設定変更・ファイル削除・外部送信を一切行いません。
- `academic-paper-search` は指定した検索語・フィルタ条件のみを公式学術APIへ送信します。
