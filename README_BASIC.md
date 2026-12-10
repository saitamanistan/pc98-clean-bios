# README_BASIC — `n86basic` で N88-BASIC をコマンドラインから実行する

Copyright (C) 2026 Kazuhiko Hotta (@saitamanistan)
SPDX-License-Identifier: GPL-2.0-or-later

## 概要

`n86basic` は、このリポジトリのクリーンルーム N88-BASIC(86) に
番号付き BASIC リスティング（`.bas` ファイル）を渡して実行する
コマンドです（旧名 `pc98-run` から改名）。

- 実行は Unicorn 上の CPU ハーネス（`basic/tools/run_basic.py`）で行います。
  実機や QEMU ではなく、テストスイートと同じ実行系です。
- **画面テキスト**は標準出力に出ます（PRINT の出力がそのままテキストで得られます）。
- **画面イメージ**は `--screenshot` で PNG ファイルに保存できます。

入力（INPUT や INPUT #1）はバッチ式です。実行前に標準入力などから
全部与えてください。実機のキー待ちや行エディタは再現しません。

## 前提と準備

リポジトリのルートで作業します。Python 環境（`.venv`）が未作成なら
先に `uv sync` してください。`n86basic` は `.venv` を自動で選びます。

### 1. ハーネスとバンク一式をビルドする

```sh
make -C basic basic_harness.bin basic_cold.bin
make -C src banks IA16_BIN=$HOME/tools/ia16/root/usr/bin \
  IA16_LIB=$HOME/tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib
```

`src/Makefile` はツールチェインを `PATH` または `IA16_BIN` / `IA16_LIB`
から取ります。上はこのマシン（VM1、`~/tools/ia16/` に gcc-ia16 を配置、
詳細は `basic/STATUS.md`）での値です。

### 2. 実行用 ROM ディレクトリを組み立てる

```sh
mkdir -p build/basic-run
cp basic/basic_harness.bin basic/basic_harness.map \
   basic/basic_cold.bin build/banks/pc98bank6.bin build/basic-run/
```

`--rom-dir` には `basic_harness.bin` と `basic_harness.map`、
補助バンク（`basic_gfx_ext.bin` か `pc98bank6.bin`）、コールドバンク
（`basic_cold.bin` か `pc98bank7.bin`）が揃ったディレクトリを渡します。

> **現在の制約**: 現行ブランチでは `basic_gfx_ext.bin` のリンクが
> 容量超過で失敗します。そのため既定の ROM ディレクトリ（`basic/`）の
> ままでは「missing BASIC helper ROM」エラーになり、上記のように
> バンク一式（`build/banks/pc98bank6.bin`）から組み立てる手順が
> 現在の正規の経路です。

### 3. スクリーンショット用のフォント

画面イメージのテキスト合成にはフォントイメージ
`build/font/pc98font.bin` が必要です（`make -C font` で生成、
`--rom-dir` 内か `build/font` から自動検出されます）。
グラフィックスだけの画像（`--screenshot-view graphics`）には不要です。

## 使い方

基本形:

```sh
basic/tools/n86basic --rom-dir build/basic-run PROGRAM.bas
```

### 画面テキストを得る

標準出力がそのまま画面テキストです。ファイルに残すならリダイレクトします。

```sh
basic/tools/n86basic --rom-dir build/basic-run basic/examples/hello.bas > hello.txt
```

### 画面イメージを得る

```sh
basic/tools/n86basic --rom-dir build/basic-run \
  --screenshot build/graphics_demo.png basic/examples/graphics_demo.bas
```

- 既定（`--screenshot-view screen`）はテキストをグラフィックスに合成した
  640×400 の PNG です。
- `--screenshot-view graphics` はグラフィックス面だけを保存します。

### 入力を与える

- キーボード入力（INPUT / INPUT$）は標準入力から与えます。
- COM1 入力（INPUT #1）も、プログラムが片方のチャネルだけを読む場合は
  標準入力が自動で振り分けられます。両方読むプログラムでは
  `--serial-input FILE` で COM1 側を分けてください
  （`--serial-input -` は標準入力を COM1 専用にします）。
- COM1 への出力（PRINT #1）は `--serial-output FILE` で別ファイルに
  保存できます。
- 長く動くプログラムは `--instructions N` で実行命令数の上限
  （既定 4,000,000）を引き上げます。

## サンプル

いずれも `basic/examples/` にあります。出力は実際に実行して得たものです。

### 1. hello.bas — PRINT の挨拶

```basic
10 REM HELLO -- PRINT GREETING AND A SMALL CALCULATION
20 PRINT "HELLO, N88-BASIC(86)!"
30 PRINT "KONNICHIWA FROM THE CLEAN-ROOM BASIC"
40 A=6:B=7
50 PRINT "6 * 7 =";A*B
60 END
```

```sh
basic/tools/n86basic --rom-dir build/basic-run basic/examples/hello.bas
```

出力:

```
HELLO, N88-BASIC(86)!
KONNICHIWA FROM THE CLEAN-ROOM BASIC
6 * 7 = 42 
```

### 2. for_loop.bas — FOR / NEXT ループ

```basic
10 REM FOR LOOP -- MULTIPLICATION TABLE OF 3 AND A TRIANGLE OF STARS
20 FOR I=1 TO 9
30 PRINT "3 *";I;"=";3*I
40 NEXT I
50 FOR J=1 TO 5
60 PRINT STRING$(J,"*")
70 NEXT J
80 END
```

```sh
basic/tools/n86basic --rom-dir build/basic-run basic/examples/for_loop.bas
```

出力:

```
3 * 1 = 3 
3 * 2 = 6 
3 * 3 = 9 
3 * 4 = 12 
3 * 5 = 15 
3 * 6 = 18 
3 * 7 = 21 
3 * 8 = 24 
3 * 9 = 27 
*
**
***
****
*****
```

### 3. sum_squares.bas — INPUT で値を読む

1 から N までの二乗和をループと公式で計算して比べるプログラムです。
`INPUT` の答えは標準入力から与えます。

```sh
printf '100\n' | basic/tools/n86basic --rom-dir build/basic-run \
  basic/examples/sum_squares.bas
```

出力:

```
Limit? 100
Loop sum of squares
 338350 
Formula sum of squares
 338350 
Difference (should be zero)
 0 
```

### 4. graphics_demo.bas — グラフィックスと画面イメージ

`SCREEN 3` の 640×400 グラフィックス（枠・十字線・同心円）に
テキストを合成した画面を PNG で保存します。

```sh
basic/tools/n86basic --rom-dir build/basic-run \
  --screenshot build/graphics_demo.png basic/examples/graphics_demo.bas
```

標準出力にはテキスト分が出ます:

```
PC-98 BASIC SDL SCREENSHOT
COMPOSITED TEXT AND 640X400 GRAPHICS
```

`build/graphics_demo.png`（640×400）には、タイトル文字列と
枠・赤と緑の十字線・3 つの同心円が描かれた画面が保存されます。

### 5. serial_echo.bas — COM1 から 1 行読む

```sh
printf 'HELLO\n' | basic/tools/n86basic --rom-dir build/basic-run \
  basic/examples/serial_echo.bas
```

出力:

```
Received bytes: HELLO
```

## 制限・注意

- 実行系は Unicorn ハーネスです。実機のキーボード待ち・行エディタは
  再現されません（空のキーボードバッファは Return として扱われます）。
  対話操作そのものを試す用途ではなく、入力が決まっているプログラムの
  バッチ実行用です。
- 現行ブランチでは `basic_gfx_ext.bin` がリンクできないため、
  「前提と準備」2 の ROM ディレクトリ組み立てが必要です（上記参照）。
- `n86basic --rom` は本物の N88-BASIC(86) ROM で同じリスティングを
  実行する経路ですが、ローカルに配置した本物 ROM が必要で、
  現行ブランチでは `--rom --boot-check` が失敗することを確認しています
  （2026-12-11）。この README の手順は自前 BASIC の経路です。
- 対応する言語サブセットの範囲は `spec/basic/` と `basic/STATUS.md` を
  見てください。未実装の命令はエラーになります。
