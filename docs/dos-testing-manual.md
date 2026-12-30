# PC-98 DOS プログラム テスト・デバッグ総合マニュアル

関連: Issue #336 / PR #337 / Issue #338

このドキュメントは、Clean-Room BIOS + Unicorn PC-98（C バックエンド）上で PC-98 向け FreeDOS(98) アプリケーションを高速にテスト・デバッグするための総合マニュアルです。PR #337 の基本 API に加え、Issue #338 で実施した CI 高速化・特殊キー・成果物回収・スナップショット再利用・リファクタ内容を含みます。

---

## 1. 今回の修正点・拡張点（PR #337 → Issue #338）

| 区分 | 内容 | 効果 / 目的 |
| --- | --- | --- |
| CI 最小構成（デフォルト OFF） | `DosSession` に `gfx_enabled=False`, `audio_enabled=False`, `log_ports=False` を追加し、必要に応じて ON にできる構成へ変更（`CMachine.__init__` にも同等引数を追加し、`gfx_enabled=False` 時はフォント読込もスキップ） | 描画フック・フォント読込・OPNA 音声・ポートログを回避し、CI のオーバーヘッドを削減 |
| スナップショット再利用 | `DosSession.snapshot()` / `DosSession.restore()` と `DosSnapshot` を追加（既存の `pc98_snapshot_capture` / `pc98_snapshot_restore` / `pc98_snapshot_free` を再利用し、一時フロッピー内容と `kbd_rx` も併せて保存・復元） | FreeDOS のコールドブートを 1 回だけにし、複数テストケースを高速に独立実行 |
| スライス拡大 | `DosSession` のデフォルト `slice_instructions` を `250_000` → `1_000_000` に変更（`run_freedos_boot_unicorn.py` と統一） | Python ↔ C 境界越えと画面ポーリング頻度を 1/4 に削減 |
| モジュールキャッシュ | `_module()` に `lru_cache` を導入 | `build_disk()` / `DosSession.__enter__()` ごとの `exec_module` 再実行を削減 |
| `AUTOEXEC.BAT` 上書き | `build_disk(..., autoexec=...)` / `DosSession(..., autoexec=...)` を追加 | 起動直後の自動実行で `type_command()`（400k 命令/文字）を回避 |
| 名前付き特殊キー | `key_sequence()` / `DosSession.press()` を追加（`SHIFT+` / `CTRL+` / `GRPH+` 修飾対応） | ファイラー・エディタ・対話型ツールの自動操作に対応 |
| 成果物回収 | `extract_file()` / `DosSession.disk_bytes()` / `DosSession.read_file(name)` を追加 | 画面出力に出ない生成ファイルや I/O 結果を検証 |
| 失敗時診断 | `wait_for(..., diagnose=...)` を追加し、`DosSession.wait()` の `TimeoutError` に `CS:IP` と `AX/BX/CX/DX` を添付 | CI タイムアウト時の原因特定を迅速化 |
| リファクタ | `DosSession.__enter__` / `__exit__` で `os.environ['PC98_BIOS_BACKEND']` と `sys.path` を復元。`validate_files()` のハードコード上限を `make_image.py` の定数から算出。`make_image.py` の `extract()` から未使用行を削除し、送出例外を `ValueError` に統一（CLI 側で `SystemExit` に変換） | 同一プロセス内テストとの干渉防止、定数の一元化、例外設計の整理 |

> [!NOTE]
> `pc98_render_tvram_ascii()` は TVRAM（`0xA0000`）を直接読むため、`gfx_enabled=False` のままテキスト画面の取得・待機が動作します。また OPNA 音声は C コア側でもデフォルト無効（`pc98_enable_opna` を呼ばない限り未生成）のため、既存の `libunicorn_pc98.so` / `libunicorn_pc98.dll` の再ビルドは不要です。

---

## 2. クイックスタート

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("tests/freedos-boot").resolve()))
from dos_test_harness import DosSession

with DosSession(
    banks="dist/banks",
    image="path/to/freedos98-min.img",   # 外部供給（Git 管理外）
    files={"TEST.COM": Path("build/TEST.COM").read_bytes()},
    # デフォルトで CI 最小構成:
    #   gfx_enabled=False, audio_enabled=False, log_ports=False,
    #   slice_instructions=1_000_000
) as dos:
    dos.wait("A:\\>")
    dos.command("TEST")
    dos.wait("TEST PASSED")
    result = dos.read_file("RESULT.TXT")
    assert b"OK" in result
```

グラフィクス描画・OPNA 音声・ポートログが必要なテストだけ明示的に有効化します。

```python
with DosSession(
    banks="dist/banks",
    image="path/to/freedos98-min.img",
    files={"APP.EXE": app_bytes},
    gfx_enabled=True,
    audio_enabled=True,
    log_ports=True,
) as dos:
    ...
```

---

## 3. CI 高速化パターン（推奨）

### パターン A: プロンプト到達後のスナップショット再利用（最速）

FreeDOS の起動を 1 回だけ行い、`A:\>` 到達時点で `snapshot()` を取得します。各テストケース前に `restore()` を呼ぶだけで、メモリ・CPU レジスタ・PIC/DMAC/FDC 状態・キーボードキュー・一時フロッピー内容がすべてクリーンな初期状態に戻ります。

```python
with DosSession(banks, image, {"TEST1.COM": t1, "TEST2.COM": t2}) as dos:
    dos.wait("A:\\>")
    clean_prompt = dos.snapshot()
    try:
        for cmd, expected in [("TEST1", "PASS 1"), ("TEST2", "PASS 2")]:
            dos.restore(clean_prompt)
            dos.command(cmd)
            dos.wait(expected, budget=20_000_000)
    finally:
        clean_prompt.close()
```

### パターン B: `AUTOEXEC.BAT` 自動実行 + 成果物回収

キー入力の固定ウェイト（1 文字あたり 400k 命令）を避けたい場合は、`autoexec` に実行コマンドを渡して起動直後に実行させます。

```python
with DosSession(
    banks,
    image,
    {"TEST.COM": test_bin},
    autoexec=b"@ECHO OFF\r\nTEST.COM\r\nECHO __DONE__\r\n\x1a",
) as dos:
    dos.wait("__DONE__")
    assert dos.read_file("RESULT.TXT").strip() == b"OK"
```

### パターン C: GitHub Actions での構成指針

1. **高速な単体テスト（エミュレーション不要・1 秒未満）を毎回実行**:
   ```sh
   python -m unittest tests/freedos-boot/test_dos_test_harness.py
   ```
2. **ビルド成果物をキャッシュ**:
   - `unicorn-harness/core/libunicorn_pc98.so` と `dist/banks`（Clean-Room BIOS）は変更がない限り再利用する。
3. **FreeDOS 統合テストは対象変更時または並列 matrix で実行**:
   - 外部の FreeDOS(98) イメージ・ROM はリポジトリに含めず、CI シークレット外／許可された取得手順またはランナーキャッシュで供給する。

---

## 4. API リファレンス

### `DosSession(banks, image, files, *, slice_instructions=1_000_000, autoexec=None, gfx_enabled=False, audio_enabled=False, log_ports=False)`

| メソッド / プロパティ | 説明 |
| --- | --- |
| `screen() -> str` | TVRAM（`0xA0000`）の ASCII 文字列を返す（`gfx_enabled=False` でも動作） |
| `wait(expected, *, budget=200_000_000) -> int` | `expected`（文字列または文字列タプル）が画面に現れるまで実行。失敗時は `CS:IP` / `AX-DX` と最終画面を含む `TimeoutError` を送出 |
| `command(text)` | ASCII 文字列＋Enter を BIOS キーボード割込経由で送信 |
| `press(key_spec, *, step_instructions=100_000, settle_instructions=300_000)` | 名前付き特殊キーまたは修飾キー結合（例: `'ENTER'`, `'UP'`, `'F1'`, `'CTRL+C'`, `'SHIFT+TAB'`）を送信 |
| `disk_bytes() -> bytes` | 一時フロッピー上の最新イメージバイト列を返す（C 側 dirty 内容をフラッシュ） |
| `read_file(name) -> bytes` | 一時フロッピーのルートディレクトリからファイルを読み出す |
| `snapshot() -> DosSnapshot` | 現在の CPU・メモリ・デバイス・キーボードキュー・一時フロッピー状態を保存 |
| `restore(snap)` | `snapshot()` で保存した状態を再起動なしで復元 |

### ユーティリティ関数

- `validate_files(files)`: 8.3 形式・重複・予約名・容量（`make_image.py` の定数から算出）を検証
- `build_disk(source, files, *, autoexec=None) -> bytes`: 入力イメージを変更せず、新しい FAT12 2HD イメージバイト列を返す
- `extract_file(image_bytes, name) -> bytes`: FAT12 イメージバイト列からルート直下のファイルを取り出す
- `key_sequence(spec) -> list[int]`: キー指定文字列を PC-98 make/break コード列に変換
- `wait_for(read_screen, run_slice, expected, limit, step, *, diagnose=None) -> int`: 任意の画面読出し・スライス実行関数に対する汎用待機ループ

---

## 5. 名前付き特殊キー・修飾キー一覧

PC-98 make/break コード（`bios/src/bios/keyboard.c` および `unicorn-harness/gui/back_console.py` 準拠）。

| 名前（大文字小文字不問） | 別名 | make コード |
| --- | --- | --- |
| `ESC` | `ESCAPE` | `0x00` |
| `BS` | `BACKSPACE` | `0x0E` |
| `TAB` | - | `0x0F` |
| `ENTER` | `RETURN` | `0x1C` |
| `SPACE` | - | `0x34` |
| `ROLLUP` | `PAGEDOWN` | `0x36` |
| `ROLLDOWN` | `PAGEUP` | `0x37` |
| `INS` | `INSERT` | `0x38` |
| `DEL` | `DELETE` | `0x39` |
| `UP` / `LEFT` / `RIGHT` / `DOWN` | - | `0x3A` / `0x3B` / `0x3C` / `0x3D` |
| `HOME` | `CLR` | `0x3E` |
| `HELP` | - | `0x3F` |
| `F1` – `F10` | - | `0x62` – `0x6B` |

修飾キー（`+` で連結、単一文字または上記特殊キーと併用可）:

| 修飾キー | make | break |
| --- | --- | --- |
| `SHIFT` | `0x70` | `0xF0` |
| `GRPH` | `0x73` | `0xF3` |
| `CTRL` | `0x74` | `0xF4` |

---

## 6. GUI + MCP を使った対話的デバッグ連携

ハング・不正ジャンプ・描画崩れなど、ヘッドレスのテキスト検証だけで原因が分からない場合は、ローカル GUI（Back Console）と MCP サーバー（`pc98-back-console`）を組み合わせて調査します。

| 目的 | MCP ツール |
| --- | --- |
| CPU レジスタ・停止理由確認 | `pc98_get_state` |
| 実行ブレークポイント / メモリウォッチポイント | `pc98_bp` / `pc98_wp` |
| 直近の命令トレース取得 | `pc98_trace` |
| 指定アドレスの逆アセンブル | `pc98_disassemble` |
| TVRAM / 物理メモリ読出し | `pc98_read_tvram` / `pc98_read_memory` |
| GDC / CRT 状態・スクリーンショット | `pc98_get_gdc_state` / `pc98_get_crt_info` / `pc98_screenshot` |
| キー送信・メディア差し替え・実行制御 | `pc98_send_key` / `pc98_swap_media` / `pc98_control` |

推奨フロー:
1. ヘッドレスの `DosSession.wait()` で失敗時の `CS:IP` / `AX-DX` と最終画面を確認する。
2. 同じ複製イメージ（原本は絶対に使わない）を GUI にマウントし、該当アドレスに `pc98_bp` や `pc98_wp` を設定する。
3. `pc98_trace` と `pc98_disassemble` で到達経路を特定し、修正後に `DosSession` の回帰テストへ落とし込む。

---

## 7. 検証状態と既知の制約

- **単体テスト確認済み**: `tests/freedos-boot/test_dos_test_harness.py`（12 件合格）。
- **未検証**: 本拡張（`gfx_enabled=False` / `snapshot()` / `restore()` / `press()` / `autoexec`）を使った実 FreeDOS(98) イメージ上での統合実行（本環境に外部 FreeDOS イメージ・BIOS banks が配置されていないため未実施）。
- **非対象**: ROM・DOS・ディスクイメージの同梱、実機 PC-98 検証、FreeDOS 以外の DOS バージョン検証、サブディレクトリを含む大容量ディスク生成（現状は 2HD ルート直下のみ）。
- **ディスク安全原則**: テスト・デバッグは常に複製イメージまたは `DosSession` の一時ディスクで行い、原本イメージへの書き込みや `FORMAT` 実行は行わないこと。
