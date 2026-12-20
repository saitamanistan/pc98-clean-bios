# Clean-Room DISK-BASIC

100% Clean-Room な PC-98 2HD (1.25 MB) ブータブル DISK-BASIC フロッピーイメージ（`.fdi`）のソースとビルド定義です。
純正 NEC ROM のチェックやロックアウト（`1590:0000` 等）を一切含みません。

## 構成
- `ipl.asm` — ブート IPL（`C=0, H=0, R=1`, 1024 B）。`1FC0:0000` にロードされ、`resident.bin` を `1200:0000` へ読み込み、`0060:0504..050F` と `IVT[C6h]` を初期化して ROM BASIC（`E800:0003`）へ引き継ぎます。
- `resident.asm` — 常駐 `INT C6h` ディスクサービス（`1200:0000`）。`DI=04h, 05h, 0Eh, 2Dh, 2Eh` を実装。
- `mkfdi.py` — Anex86 形式 `.fdi`（4096 B ヘッダ + 77×2×8×1024 B = 1,265,664 B）生成スクリプト。
- `Makefile` — Open Watcom (`wasm` / `wlink`) ビルド定義。

## ビルド（WSL）
```bash
cd disk-basic
make
```
出力: `disk-basic/disk-basic.fdi`
