# BASIC 本家ROM / クリーンROM Unicorn比較

実施日 2026-12-07。基点は `c0f4891`、BASIC起動修正を含む作業ツリーで実施。

全38件で **18一致、20不一致、比較ランナーのエラー0件**（23.73秒）。共有された前回結果から、一致ケースおよび不一致ケースの分類に変化はなかった。終了コードは1。本家ROMの起動確認では0.191秒で `Ok` に到達し、`PRINT 1+2` が `3` を表示した。

| コーパス | 一致 | 不一致 |
| --- | ---: | ---: |
| math | 8 | 3 |
| ops | 4 | 5 |
| structural | 6 | 12 |

WSLで `make -B -C basic` を実行後、共有 `.venv/bin/python` から `tools/unicorn_diff/run_unicorn_diff.py --genuine-dir <参照ROMディレクトリ>` をフィルタなしで実行。参照は指定のPC-9821用ROMセット。起動確認には同じコマンドに `--boot-check` を追加した。

コーパスはCOM1の出力を比較する。クリーン側はCPUハーネスの実行入口を使うため、今回修正した起動時の識別子やファイル数プロンプトの検証は、別途BASICの標準テストが担う。出力差1件が実装上の不具合1件に対応するかは、この比較だけでは確定できない。

## 不一致の最初の出力差

行番号は0始まり。EOFはその位置に出力がないことを示す。

| ケース | 行 | クリーンROM | 本家ROM |
| --- | ---: | --- | --- |
| `math/mt05_pi.bas` | 4 | `PI 49 : 3.1216` | `PI 49 : 3.12159` |
| `math/mt09_poly.bas` | 0 | `<EOF>` | `P .5 :-2  4 -5` |
| `math/mt10_digits.bas` | 6 | `?SN` | `BIN:11111111` |
| `ops/ops_arith_lit.bas` | 12 | `SS+2: 1.67772E+07` | `SS+2: 16777217` |
| `ops/ops_arith_mix.bas` | 11 | `ID/1: 4.66667` | `ID/1: 4.666666666666667` |
| `ops/ops_arith_var.bas` | 11 | `DD/V: .666667` | `DD/V: .6666666666666667` |
| `ops/ops_convert.bas` | 8 | `CV D1: 1.67772E+07` | `CV D1: 16777217` |
| `ops/ops_funcs.bas` | 13 | `FN COS1: .540269` | `FN COS1: .540302` |
| `structural/st01_for_next.bas` | 12 | `F06:NEVER` | `F07:DONE` |
| `structural/st03_gosub.bas` | 4 | `?RG` | `RETURN without GOSUB in 100` |
| `structural/st04_if.bas` | 4 | `<EOF>` | `I05:EQ` |
| `structural/st05_strings.bas` | 0 | `?SN` | `S01:HELLO WORLD` |
| `structural/st07_option_base.bas` | 0 | `?SN` | `B01: 11  33` |
| `structural/st11_divzero_real.bas` | 2 | `Z03: 1.70141E+38` | `Z03:-1.70141E+38` |
| `structural/st13_underflow.bas` | 1 | `U02: 3E-39` | `U02: 0` |
| `structural/st14_type_conv.bas` | 1 | `CDBL1:` | `CDBL1: 1.5` |
| `structural/st15_deftype_swap.bas` | 0 | `?SN` | `DEF1: 3 -4  .3333333333333333 ABC` |
| `structural/st16_logic_bits.bas` | 4 | `POW1: 512 -8  1` | `POW1: 64 -8  1` |
| `structural/st17_on_err_fn.bas` | 0 | `<EOF>` | `FN1: 17  10` |
| `structural/st18_matrix_all_types.bas` | 0 | `<EOF>` | `INTM: 3 -3  4` |

差分は、構文・型・入出力の途中終了またはエラー表示9件、数値精度・表示6件、制御構造・演算子・例外処理5件に整理できる。最初の出力差に基づく分類で、原因の切り分けは [TASKS.md の P3](../TASKS.md) で追跡する。
