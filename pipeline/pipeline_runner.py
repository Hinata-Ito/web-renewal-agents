#!/usr/bin/env python3
"""
Web Renewal Agent — Pipeline Runner v3.0
=========================================
7エージェント構成パイプラインの状態管理・実行支援・リカバリツール。

使い方:
  python pipeline/pipeline_runner.py init --url URL [--brief FILE]
  python pipeline/pipeline_runner.py status
  python pipeline/pipeline_runner.py next
  python pipeline/pipeline_runner.py done --stage STAGE_ID
  python pipeline/pipeline_runner.py validate [--stage STAGE_ID]
  python pipeline/pipeline_runner.py resume        ← トークン上限後のリカバリ
  python pipeline/pipeline_runner.py brief-check
"""

import json
import sys
import shutil
import argparse
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent.parent
OUTPUTS_DIR  = PROJECT_ROOT / "outputs"
CONFIG_FILE  = PROJECT_ROOT / "pipeline" / "pipeline_config.json"
STATE_FILE   = PROJECT_ROOT / "pipeline" / "pipeline_state.json"
BRIEF_FILE   = PROJECT_ROOT / "pipeline" / "design_brief.json"

# 各ステージの出力ファイルの最小正常サイズ（bytes）
# これより小さい場合は「壊れている可能性あり」と判断する
MIN_VALID_SIZE = {
    "01_analysis.json":     1200,   # コンテンツ全文抽出を含むため大きめ
    "01b_ia.json":           500,   # ページ骨格定義
    "02b_inspiration.json":  600,
    "03_design_spec.json":   800,
    "05_site/index.html":   5000,
    "06_review.json":        400,
}


def load_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)

def load_state():
    if STATE_FILE.exists():
        with open(STATE_FILE) as f:
            return json.load(f)
    return {"completed_stages": [], "current_stage": None, "url": "", "has_brief": False}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def load_brief():
    if BRIEF_FILE.exists():
        with open(BRIEF_FILE) as f:
            return json.load(f)
    return None


# ── 出力ファイルの健全性チェック ──────────────────────────

def check_output_health(stage_def) -> dict:
    """出力ファイルの存在・サイズ・JSON妥当性を確認する"""
    out_key  = stage_def["output_file"]
    out_path = OUTPUTS_DIR / out_key
    result   = {"exists": False, "size": 0, "valid": False, "issue": None}

    if not out_path.exists():
        result["issue"] = "ファイルなし"
        return result

    size = out_path.stat().st_size
    result["exists"] = True
    result["size"]   = size

    # サイズチェック
    min_size = MIN_VALID_SIZE.get(out_key, 100)
    if size < min_size:
        result["issue"] = f"サイズ不足（{size}B < 最小{min_size}B）— 途中で止まった可能性"
        return result

    # JSON の場合は構文チェック
    if out_path.suffix == ".json":
        try:
            with open(out_path) as f:
                data = json.load(f)
            # stage フィールドが存在するか
            if "stage" not in data:
                result["issue"] = "stageフィールドなし — 不完全な可能性"
                return result
            result["valid"] = True
        except json.JSONDecodeError as e:
            result["issue"] = f"JSON破損: {e}"
            return result
    elif out_path.suffix == ".html":
        content = out_path.read_text(errors="ignore")
        if "</html>" not in content:
            result["issue"] = "HTMLが閉じられていない — 途中で止まった"
            return result
        result["valid"] = True

    return result


# ── init ──────────────────────────────────────────────────

def cmd_init(url: str, brief_path: str = None):
    OUTPUTS_DIR.mkdir(exist_ok=True)
    (OUTPUTS_DIR / "05_site").mkdir(exist_ok=True)
    (OUTPUTS_DIR / "05_site" / "sections").mkdir(exist_ok=True)  # セクション別保存用

    config    = load_config()
    has_brief = False

    if brief_path:
        src = Path(brief_path)
        if not src.exists():
            print(f"❌ ブリーフファイルが見つかりません: {src}")
            sys.exit(1)
        if src.resolve() != BRIEF_FILE.resolve():
            shutil.copy(src, BRIEF_FILE)
        has_brief = True
        brief = load_brief()
        refs  = brief.get("references", [])
        print(f"   参照サイト数: {len(refs)}件")
        for r in refs:
            print(f"   - {r.get('url')} ({r.get('reason', '')})")
    else:
        if BRIEF_FILE.exists():
            has_brief = True
            print("   既存の design_brief.json を使用します")
        else:
            print("⚠️  design_brief.json が未設定です。")
            print("   cp pipeline/design_brief_template.json pipeline/design_brief.json")
            ans = input("   ブリーフなしで続行しますか？ [y/N]: ")
            if ans.lower() != "y":
                sys.exit(0)

    state = {
        "completed_stages": [],
        "current_stage": config["stages"][0]["id"],
        "url": url,
        "has_brief": has_brief,
        "created_at": datetime.now().isoformat()
    }
    save_state(state)

    print()
    print("=" * 60)
    print(f"✅ パイプライン初期化完了 (v{config['version']})")
    print(f"   対象URL        : {url}")
    print(f"   エージェント数  : {len(config['stages'])}体")
    print(f"   デザインブリーフ: {'あり ✅' if has_brief else 'なし ⚠️'}")
    print()
    print("【ヒント】トークン上限に達した場合:")
    print("  python pipeline/pipeline_runner.py resume")
    print("=" * 60)


# ── status ────────────────────────────────────────────────

def cmd_status():
    state  = load_state()
    config = load_config()
    brief  = load_brief()

    print("=" * 60)
    print(f"Pipeline : {config['pipeline_name']} v{config['version']}")
    print(f"URL      : {state.get('url', '未設定')}")
    print(f"Brief    : {'あり ✅' if state.get('has_brief') else 'なし ⚠️'}")
    if brief and brief.get("visual_concept"):
        print(f"Concept  : {brief['visual_concept']}")
    print(f"現Stage  : {state.get('current_stage', '未開始')}")
    print()

    for stage in config["stages"]:
        sid    = stage["id"]
        done   = sid in state["completed_stages"]
        curr   = sid == state.get("current_stage")
        health = check_output_health(stage)

        if done and health["valid"]:
            icon = "✅"
            note = f" ({health['size']//1024}KB)"
        elif done and not health["valid"]:
            icon = "⚠️ "
            note = f" ← 完了記録あるがファイル異常: {health['issue']}"
        elif curr:
            icon = "▶️ "
            note = ""
        else:
            icon = "⬜"
            note = ""

        req_brief  = " ★brief必須" if stage.get("requires_brief") else ""
        skills_str = ", ".join(stage["skills"]) if stage["skills"] else "（直接実装）"

        print(f"  {icon} [{sid}] {stage['name']} / {stage['agent']}{req_brief}{note}")
        print(f"       skills: {skills_str}")

    print("=" * 60)


# ── resume（トークン上限後のリカバリ）────────────────────

def cmd_resume():
    """
    出力ファイルの実際の状態を確認し、パイプライン状態を正しく修正する。
    トークン上限超過後に実行することで、どこから再開すべきかを特定できる。
    """
    config = load_config()
    state  = load_state()

    print("=" * 60)
    print("🔍 リカバリスキャン — 出力ファイルの健全性を確認中...")
    print()

    last_valid_stage = None
    first_invalid_stage = None

    for stage in config["stages"]:
        sid    = stage["id"]
        health = check_output_health(stage)

        if health["valid"]:
            status_icon = "✅"
            status_text = f"正常 ({health['size']:,} bytes)"
            last_valid_stage = sid
        elif health["exists"] and not health["valid"]:
            status_icon = "💥"
            status_text = f"破損: {health['issue']}"
            if first_invalid_stage is None:
                first_invalid_stage = sid
        else:
            status_icon = "⬜"
            status_text = "未実行"
            if first_invalid_stage is None and last_valid_stage is not None:
                first_invalid_stage = sid

        print(f"  {status_icon} [{sid}] {stage['output_file']}")
        print(f"       {status_text}")

    print()

    # リカバリ判定
    if first_invalid_stage is None and last_valid_stage is None:
        print("📋 まだ何も実行されていません。")
        print("   python pipeline/pipeline_runner.py next")
        return

    if first_invalid_stage is None:
        # すべて正常
        stages = [s["id"] for s in config["stages"]]
        idx = stages.index(last_valid_stage)
        if idx + 1 < len(stages):
            next_stage = stages[idx + 1]
            print(f"✅ すべての完了済みファイルは正常です。")
            print(f"▶️  次のステージ: {next_stage}")

            # 状態を修正
            state["completed_stages"] = stages[:idx + 1]
            state["current_stage"] = next_stage
            save_state(state)
            print(f"   状態ファイルを更新しました。")
            print(f"   python pipeline/pipeline_runner.py next")
        else:
            print("🎉 全ステージ完了しています。")
        return

    # 破損ファイルが見つかった場合
    print(f"⚠️  問題が検出されたステージ: {first_invalid_stage}")
    print()

    # 破損ファイルを削除するか確認
    invalid_stage_def = next(s for s in config["stages"] if s["id"] == first_invalid_stage)
    broken_path = OUTPUTS_DIR / invalid_stage_def["output_file"]

    if broken_path.exists():
        health = check_output_health(invalid_stage_def)
        print(f"   破損ファイル: {broken_path}")
        print(f"   問題: {health['issue']}")
        print()
        ans = input("   破損ファイルを削除して再実行できる状態にしますか？ [y/N]: ")
        if ans.lower() == "y":
            broken_path.unlink()
            print(f"   🗑️  削除しました: {broken_path}")

    # 状態を修正: first_invalid_stage から再開
    stages = [s["id"] for s in config["stages"]]
    idx_invalid = stages.index(first_invalid_stage)
    valid_stages = stages[:idx_invalid]
    if last_valid_stage:
        # last_valid_stage より前のものだけを completed にする
        idx_last = stages.index(last_valid_stage)
        valid_stages = stages[:idx_last + 1]

    state["completed_stages"] = valid_stages
    state["current_stage"] = first_invalid_stage
    save_state(state)

    print()
    print(f"✅ 状態をリセットしました。")
    print(f"   再開ステージ: {first_invalid_stage}")
    print()
    print("【新しいセッションで実行する際の注意】")
    print("  トークン上限を避けるため、1ステージ1会話を推奨します。")
    print("  Claude Code の場合は /compact を使うことで")
    print("  会話履歴を圧縮してコンテキストを節約できます。")
    print()
    print(f"   python pipeline/pipeline_runner.py next")
    print("=" * 60)


# ── next ──────────────────────────────────────────────────

def _stage_message(stage: dict, url: str) -> str:
    """各ステージのオーケストレーター向け指示文を返す"""
    agent = stage["agent"]
    msgs = {
        "01_analysis":     f"{agent}エージェントで {url} を分析・コンテンツ抽出してください",
        "01b_ia":          f"{agent}エージェントで情報を整理しページ骨格を設計してください"
                           f"（入力: outputs/01_analysis.json）",
        "02b_inspiration": f"{agent}エージェントでデザインインスピレーションを収集してください"
                           f"（入力: pipeline/design_brief.json, outputs/01_analysis.json,"
                           f" outputs/01b_ia.json）",
        "03_design":       f"{agent}エージェントでデザインシステムを定義してください"
                           f"（入力: outputs/01b_ia.json, outputs/02b_inspiration.json）",
        "05_build":        f"{agent}エージェントでHTMLを実装してください"
                           f"（入力: outputs/01_analysis.json, outputs/01b_ia.json,"
                           f" outputs/03_design_spec.json）",
        "06_review":       f"{agent}エージェントで品質レビューを実施してください"
                           f"（入力: outputs/05_site/index.html + 全JSON）",
    }
    return msgs.get(stage["id"], f"{agent}エージェントを実行してください")


def cmd_next():
    state   = load_state()
    config  = load_config()
    current = state.get("current_stage")
    url     = state.get("url", "https://example.com")

    if not current:
        print("🎉 すべてのステージが完了しています。")
        return

    stage = next((s for s in config["stages"] if s["id"] == current), None)
    if not stage:
        print(f"❌ ステージ {current} が見つかりません。")
        return

    if stage.get("requires_brief") and not state.get("has_brief"):
        print("⚠️  このステージは design_brief.json が必要です。")
        print("   python pipeline/pipeline_runner.py brief-check")
        return

    # 並列グループの検出（同じ parallel_group に属するステージをまとめて表示）
    parallel_group = stage.get("parallel_group")
    if parallel_group:
        group_stages = [s for s in config["stages"] if s.get("parallel_group") == parallel_group]
    else:
        group_stages = [stage]

    print()
    print("=" * 60)
    print("【⚡ まず最初にこれを実行してください】")
    print()
    print("  /compact")
    print()
    print("-" * 60)

    if len(group_stages) > 1:
        # 並列実行ステージ
        ids_str   = " + ".join(f"[{s['id']}]" for s in group_stages)
        names_str = " & ".join(s["name"] for s in group_stages)
        print(f"▶️  次のステージ（⚡並列実行）: {ids_str}")
        print(f"   {names_str}")
        print()
        print("【実行方法 — 以下を同時に Task で起動してください】")
        print()
        for s in group_stages:
            skills_str = " + ".join(s["skills"]) if s["skills"] else "（スキルなし）"
            print(f"  Task → {_stage_message(s, url)}")
            print(f"         スキル: {skills_str}")
            print()
        print("  ↓ 両方の完了を確認してから次のコマンドを実行してください")
    else:
        # 単独実行ステージ
        skills_str = " + ".join(stage["skills"]) if stage["skills"] else "（スキルなし）"
        print(f"▶️  次のステージ: [{stage['id']}] {stage['name']}")
        print(f"   エージェント : {stage['agent']}")
        print(f"   使用スキル  : {skills_str}")
        print()
        print("【実行方法】")
        print(f"  {_stage_message(stage, url)}")

    print()
    print("完了後（各ステージごとに実行）:")
    for s in group_stages:
        print(f"  python pipeline/pipeline_runner.py done --stage {s['id']}")
    print()
    print("  ※ トークン上限に達した場合:")
    print("     python pipeline/pipeline_runner.py resume")
    print("=" * 60)


# ── done ──────────────────────────────────────────────────

def cmd_done(stage_id: str):
    state  = load_state()
    config = load_config()
    stages = [s["id"] for s in config["stages"]]

    stage_def = next((s for s in config["stages"] if s["id"] == stage_id), None)
    if stage_def:
        health = check_output_health(stage_def)
        if not health["valid"]:
            print(f"⚠️  出力ファイルに問題があります: {health.get('issue', '不明')}")
            ans = input("   それでも完了としますか？ [y/N]: ")
            if ans.lower() != "y":
                print("   resume コマンドで状態を確認することを推奨します。")
                return

    if stage_id not in state["completed_stages"]:
        state["completed_stages"].append(stage_id)

    idx = stages.index(stage_id) if stage_id in stages else -1
    if idx + 1 < len(stages):
        state["current_stage"] = stages[idx + 1]
        next_agent = config["stages"][idx + 1]["agent"]
        print(f"✅ [{stage_id}] 完了を記録しました")
        print(f"▶️  次: {stages[idx + 1]} / agent: {next_agent}")
        print(f"   python pipeline/pipeline_runner.py next")
    else:
        state["current_stage"] = None
        print("🎉 全ステージ完了！")
        print(f"   最終成果物: {OUTPUTS_DIR}/05_site/index.html")

    save_state(state)


# ── validate ──────────────────────────────────────────────

def cmd_validate(stage_id: str = None):
    config = load_config()
    stages = config["stages"] if stage_id is None else [
        s for s in config["stages"] if s["id"] == stage_id
    ]

    print("=" * 60)
    print("検証結果:")
    all_ok = True
    for stage in stages:
        health = check_output_health(stage)
        icon = "✅" if health["valid"] else ("⚠️ " if health["exists"] else "⬜")
        issue = f" → {health['issue']}" if health.get("issue") else ""
        size  = f" ({health['size']:,}B)" if health["exists"] else ""
        print(f"  {icon} [{stage['id']}] {stage['output_file']}{size}{issue}")
        if not health["valid"] and health["exists"]:
            all_ok = False

    if not all_ok:
        print()
        print("⚠️  問題が検出されました。")
        print("   python pipeline/pipeline_runner.py resume  で修復してください。")
    print("=" * 60)


# ── brief-check ───────────────────────────────────────────

def cmd_brief_check():
    if not BRIEF_FILE.exists():
        print("❌ design_brief.json が存在しません")
        print("   cp pipeline/design_brief_template.json pipeline/design_brief.json")
        return
    brief = load_brief()
    print("=" * 60)
    print("design_brief.json:")
    print(f"  ブランド個性: {', '.join(brief.get('brand_personality', []))}")
    print(f"  業種        : {brief.get('industry', '未設定')}")
    refs = brief.get("references", [])
    print(f"  参照サイト  : {len(refs)}件")
    for r in refs:
        print(f"    - {r.get('url')} … {r.get('reason', '')}")
    avoid = brief.get("avoid", [])
    print(f"  禁止パターン: {len(avoid)}件")
    vc = brief.get("visual_concept", "")
    print(f"  Conceptの事前設定: {'「' + vc + '」' if vc else '未設定（自動生成）'}")
    print("=" * 60)


# ── main ──────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(
        description="Web Renewal Agent Pipeline Runner v3.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
コマンド一覧:
  init         パイプラインを初期化する
  status       進捗状況を表示する
  next         次のステージの実行方法を表示する
  done         ステージ完了を記録する
  validate     出力ファイルの健全性を検証する
  resume       トークン上限後のリカバリ（出力を再スキャンして状態を修正）
  brief-check  design_brief.json の内容を確認する
        """
    )
    sub = p.add_subparsers(dest="command")

    pi = sub.add_parser("init")
    pi.add_argument("--url",   required=True)
    pi.add_argument("--brief", default=None)

    sub.add_parser("status")
    sub.add_parser("next")
    sub.add_parser("resume")
    sub.add_parser("brief-check")

    pd = sub.add_parser("done")
    pd.add_argument("--stage", required=True)

    pv = sub.add_parser("validate")
    pv.add_argument("--stage", default=None)

    args = p.parse_args()

    if   args.command == "init":        cmd_init(args.url, args.brief)
    elif args.command == "status":      cmd_status()
    elif args.command == "next":        cmd_next()
    elif args.command == "resume":      cmd_resume()
    elif args.command == "brief-check": cmd_brief_check()
    elif args.command == "done":        cmd_done(args.stage)
    elif args.command == "validate":    cmd_validate(args.stage)
    else: p.print_help()

if __name__ == "__main__":
    main()
