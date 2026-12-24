# Clean-Room DISK-BASIC

100% Clean-Room な PC-98 2HD (1.25 MB) ブータブル DISK-BASIC フロッピーイメージ（`.fdi`）のソースとビルド定義です。
純正 NEC ROM のチェックやロックアウト（`1590:0000` 等）を一切含みません。

## 構成
- `ipl.asm` — ブート IPL（`C=0, H=0, R=1`, 1024 B）。`1FC0:0000` にロードされ、`resident.bin` を `1200:0000`、`ext1200.bin` を `1200:1000`、`disk_ext.bin` を `1400:0000` へ読み込み、`0060:0504..050F` と `IVT[C6h]` を初期化して ROM BASIC（`E800:0003`）へ引き継ぎます。
- `resident.asm` — 常駐 `INT C6h` ディスクサービス（`1200:0000`）。セグメント 1200 の登録テーブル（純正形式：`INT C6h` と `INT C7h` の1表）を持ちます。`DI=04h, 05h, 0Eh, 2Dh, 2Eh` を実装。
- `ext1200.asm` — セグメント 1200 内（`1200:1000`）の拡張モジュール。登録は resident のテーブルが担い、`INT C7h` と `M26X` 署名の far-call ゲートを持ちます。将来の DISK 側サービス置き場です。
- `mkfdi.py` — Anex86 形式 `.fdi`（4096 B ヘッダ + 77×2×8×1024 B = 1,265,664 B）生成スクリプト。
- `Makefile` — Open Watcom (`wasm` / `wlink`) ビルド定義。

## ビルド（WSL）
```bash
cd disk-basic
make
```
出力: `disk-basic/disk-basic.fdi`

## クレジット・ライセンス
- 日本語変換辞書 `M26FEP.DIC` は、ビルド時に **`SKK-JISYO.ML`**（SKK Development Team、**GPL-2.0-or-later**）をダウンロードして変換生成しています。
  - 入手元: https://github.com/tats/skkdic （`SKK-JISYO.ML`）
  - 辞書本体および変換済み `M26FEP.DIC` はリポジトリには含めていませんが、`M26FEP.DIC` を含む `.fdi` イメージを再配布する場合は上記クレジットおよびライセンス表示を添付してください。
