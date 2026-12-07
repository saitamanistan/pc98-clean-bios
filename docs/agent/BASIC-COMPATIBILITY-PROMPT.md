# BASIC compatibility continuation prompt

以下を次のエージェントに渡してください。

---

`pc98-clean-bios` の現在の作業ツリーを引き継ぎ、BASICの本家PC-9821 ROMと
クリーンROMのUnicorn比較で、全コーパスの不一致と実行エラーをゼロにしてください。
元の38件と `edge/` 6件の計44件が現時点の比較範囲です。
作業ツリーはクリーンで、確定コミットはローカルにあります(push・公開は別途指示)。
差分測定とローカル実装を繰り返してください。

## 最初に確認

1. `AGENTS.md`、`HANDOVER.md`、`TASKS.md`、
   `docs/agent/HANDOFF.md`、`MEMORY.md`、`ISSUES.md`、`TODO.md` を
   AGENTS.mdの順序と指定パスで読み、`git status --short` と関連差分を確認する。
2. `spec/basic/unicorn-regressions.md`、該当する機能別SPEC、
   `basic/tests/cases/`、`basic/tests/genuine_diff/corpus/` を照合する。
3. Ubuntu WSLのリポジトリルートで既存の `.venv/bin/python` と
   `ia16-elf-gcc` を使う。Windows側から共有 `.venv` を同期しない。
   Codexの通常実行で `Wsl/E_ACCESSDENIED` が出た場合は、使用承認済みの
   WSLをツールの昇格実行で起動する。参照ROMのファイルはローカルのまま扱う。

## 差分ごとの作業ループ

1. 最新のクリーンROMをビルドし、全件または `--filter` を指定して測定する。
   スクリプトの終了コードだけで判断せず、`Summary` と実出力を見る。
2. 最初の出力差を絞る。複合ケースは短いBASICプログラムに分けて本家ROMを測定し、
   どの構文・値・出力経路で差が発生するか確定する。
3. **SPEC → 回帰テスト → 旧実装で失敗確認 → 実装 → 再検証** の順に進める。
   既存の deferred ケースは該当する実装を入れる段階で有効化する。
   本家ROMはBASICの入力と観測可能な出力の取得に使い、実装コードは参照しない。
   実測していない境界は UNVERIFIED とする。
4. 既存の入力、期待値、比較対象を維持する。出力差を正規化で隠したり、
   既知の差を通過扱いにしたり、コーパス固有の出力をハードコードしたりしない。
5. 標準テストと本家ROM差分結果を確認し、結果・残課題・次の手順を
   引き継ぎ文書に更新する。既存の作業を上書きせず、公開やpushは別途指示に従う。

## 実行コマンド（WSL内）

```sh
make -C basic test
.venv/bin/python tools/unicorn_diff/run_unicorn_diff.py --genuine-dir np21w-0.86-rev107beta9_genuine_rom/bin --filter ed04_string_funcs
.venv/bin/python tools/unicorn_diff/run_unicorn_diff.py --genuine-dir np21w-0.86-rev107beta9_genuine_rom/bin --filter edge/
.venv/bin/python basic/tests/genuine_diff/test_recorded_serial.py
.venv/bin/python tools/unicorn_diff/run_unicorn_diff.py --genuine-dir np21w-0.86-rev107beta9_genuine_rom/bin
git diff --check
```

`test_recorded_serial.py` は元の不一致20件の記録済み出力と比較する。
全件の完了判定には、本家ROMとのライブ比較で **44件一致・0不一致・0エラー** と
標準テストの成功を確認する。既存のテストスキップは別に報告する。

## 現在地

最新の確定基準は **44件中35件一致・9件不一致・0エラー**。
BASIC標準テストはCPUハーネス299件で失敗0・スキップ14
(パッケージROM実行も同水準)。
PRINT USING、倍精度の印字・リテラル型付け(8桁以上→倍精度、
`#`/`D`倍精度、`!`単精度、`%`整数)、微小リテラルのトークナイズ時
フラッシュ(4.0E-39以下→0、4.1E-39以上は生存、境界はUNVERIFIED)
を実装済み。
本家ROMのDRAWは全モードで `Feature not available` を返すため、
DRAWの本家VRAM差分比較は対象が存在しない(SPEC記録済み)。
クリーンROM側のDRAW実装とBASIC_ENABLE_DRAWフラグは削除済み。
残る不一致: `ed01_var_names_arrays`、`mt05_pi`、
`ops_arith_lit`/`ops_arith_mix`/`ops_arith_var`(非2冪の倍精度除算の
最終桁:ROMのMBF 55bit仮数とツリー内の53bit IEEE格納の構造差)、
`st14_type_conv`、`st15_deftype_swap`(DEF型/SWAP実装済みだが
BASIC bank容量超過で確定保留・stash保全。bank 7に約17KB空きが
あるためFARCALLで約950バイト押し出せば解消)、
`st17_on_err_fn`、`st18_matrix_all_types`。
詳細は `docs/agent/HANDOFF.md`。

そのほかの不一致は全件を再計測して確定する。既知の候補は、
変数名の識別と文字列配列、倍精度の型伝播・演算・表示、微小リテラル、
`DEFINT` などの既定型宣言、`DEF FN` とエラー処理、型付き配列と
`ERASE`。微小リテラルは表記によって結果が単調でなかったため、
単一の閾値を仮定せず測定を続ける。
