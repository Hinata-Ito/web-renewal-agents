# Web Renewal Agent — Orchestrator v3.1

Webサイトを**デザインのみ**高品質にリニューアルする
**6エージェント構成パイプライン**です。

> コンテンツ（テキスト）はリニューアル前の原文をそのまま使用します。
> SEO対策・コンテンツ追加・マーケティング施策は行いません。

## プロジェクト構造

```
web-renewal-agents/
├── CLAUDE.md
├── .claude/agents/
│   ├── 01-site-researcher.md       [sonnet]  分析 + コンテンツ全文抽出
│   ├── 01b-ia-director.md          [sonnet]  情報整理・重要度付け・骨格設計
│   ├── 02b-design-inspiration.md   [haiku]   デザイン参照収集
│   ├── 03-design-director.md       [sonnet]  デザインシステム定義
│   ├── 05-html-engineer.md         [sonnet]  HTML実装（セクション別保存）
│   └── 06-qa-reviewer.md           [haiku]   品質レビュー
├── pipeline/
│   ├── pipeline_config.json
│   ├── pipeline_runner.py
│   ├── design_brief_template.json
│   └── design_brief.json           ← ★実行前に編集すること
└── outputs/
    ├── 01_analysis.json            ← コンテンツ原文 + デザイン分析
    ├── 01b_ia.json                 ← 情報整理・重要度・ページ骨格
    ├── 02b_inspiration.json
    ├── 03_design_spec.json
    ├── 05_site/
    │   ├── index.html
    │   └── sections/               ← 中間保存（トークン上限対策）
    └── 06_review.json
```

---

## パイプライン起動手順

### 1. ブリーフを準備する（★必須）

```bash
cp pipeline/design_brief_template.json pipeline/design_brief.json
# references・brand_personality・avoid を編集する
```

### 2. パイプラインを初期化する

```bash
python pipeline/pipeline_runner.py init \
  --url https://example.com \
  --brief pipeline/design_brief.json
```

### 3. エージェントを実行する

各ステージを起動する**直前**に必ず `/compact` を実行してください。

```
/compact
Step 1: site-researcherエージェントで [URL] を分析・コンテンツ抽出してください
         ↓ 完了を確認したら

/compact
Step 2: ia-directorエージェントで情報を整理しページ骨格を設計してください
         ↓ 完了を確認したら

/compact
Step 3: design-inspirationエージェントでインスピレーションを収集してください
         ↓ 完了を確認したら

/compact
Step 4: design-directorエージェントでデザインシステムを定義してください
         ↓ 完了を確認したら

/compact
Step 5: html-engineerエージェントでHTMLを実装してください
         ↓ 完了を確認したら

/compact
Step 6: qa-reviewerエージェントで品質レビューを実施してください
```

各ステップ後：
```bash
python pipeline/pipeline_runner.py done --stage [stage_id]
python pipeline/pipeline_runner.py next
```

---

## ステージの入出力と実行モデル

| ステージ | エージェント | モデル | 入力 | 出力 |
|---|---|---|---|---|
| 1 | site-researcher | sonnet | URL | 01_analysis.json（コンテンツ原文含む） |
| 2 | ia-director | sonnet | 01_analysis.json | 01b_ia.json（重要度・骨格） |
| 3 | design-inspiration | **haiku** | design_brief.json + 01_analysis.json + 01b_ia.json | 02b_inspiration.json |
| 4 | design-director | sonnet | 01b_ia.json + 02b_inspiration.json | 03_design_spec.json |
| 5 | html-engineer | sonnet | 01_analysis.json + 01b_ia.json + 03_design_spec.json | 05_site/index.html |
| 6 | qa-reviewer | **haiku** | 全ファイル | 06_review.json |

---

## 各エージェントの役割

| エージェント | 役割 |
|---|---|
| site-researcher | 既存サイトのデザイン分析 + コンテンツ全文抽出 |
| **ia-director** | 既存コンテンツの重要度付け・情報の再整理・ページ骨格（セクション順序・構造）の定義 |
| design-inspiration | 参照サイトのデザインパターン収集・ビジュアルコンセプト定義 |
| design-director | Tailwindデザインシステム・カラー・タイポグラフィ・コンポーネントの定義 |
| html-engineer | 骨格とデザイン仕様に基づく単一HTMLファイルの実装 |
| qa-reviewer | アクセシビリティ・デザイン品質のレビューと修正 |

---

## コンテンツポリシー

| 項目 | 方針 |
|---|---|
| テキスト | 原文のまま（意訳・省略・追記 禁止） |
| 見出し・キャッチコピー | 原文のまま |
| CTAボタンラベル | 原文のまま |
| フォームのラベル・プレースホルダー | 原文のまま |
| title・meta description | 原文のまま |
| セクションの順序 | ia-director が最適化（コンテンツは変更しない） |
| SEOキーワード追加 | 禁止 |
| コンテンツ量の変更 | 禁止 |

---

## 品質基準

- **デザイン個性**: ビジュアルコンセプトが全セクションに貫通している
- **AIっぽさ排除**: 禁止パターンリストに抵触しない
- **アクセシビリティ**: WCAG 2.1 AA 準拠
- **レスポンシブ**: モバイルファースト（sm/md/lg）
- **実装**: 単一HTMLファイル（Tailwind CDN + Google Fonts のみ外部）

---

## エラー時の対応

```bash
# トークン上限で止まった場合
python pipeline/pipeline_runner.py resume

# ファイルの健全性を確認
python pipeline/pipeline_runner.py validate

# qa-reviewerが rejected の場合
# → 対象エージェントを再スポーンして修正

# design-inspirationの出力が平凡な場合
# → design_brief.json の references を見直す
```
