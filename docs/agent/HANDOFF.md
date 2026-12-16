# 引き継ぎ
更新 2026-12-14 13:06:03 +09:00

MS-DOS 3.30D の起動停止を調査。ローカルの WSL Back Console（127.0.0.1:9800）で、稼働中の HDD1 を特定し、元のディスクは読み取りに使用。再起動はユーザー承認済み。現在は build/dos330d-no-emm386.hdi をマウントし、A> で VER の実行を確認。ソースは未変更。検証条件と次の手順は ISSUES.md と TODO.md を参照。

追記 2026-12-14 13:08:58 +09:00
EMM386 有効の元 HDD1 に戻し、SYSINIT の 9F04:06A8（PRINT.SYS のロード失敗直後）で一時停止。調査用 BP とトレースは解除済み。

追記 2026-12-14 13:11:12 +09:00
EMM386 の最後の INT 1Fh から復帰した 202C:1918 で一時停止中。調査用のブレークポイントとウォッチポイントを解除済み。

追記 2026-12-14 13:20:55 +09:00
Back Console は EMM386 のみの複製で停止症状を再現中。調査用ブレークポイントと監視点は解除済み。コアの比較ビルドは build 配下に隔離し、ソースツリーと稼働コアには未適用。

追記 2026-12-14 13:29:26 +09:00
Issue #67 の修正をローカルで実装し、通常のコアとCLIを再ビルド。DOS 3.30D の EMM386 のみ・元の全ドライバ構成・EMM386 無効、および DOS 6.2 の HIMEM/EMM386 構成で、プリンタ準備信号なし・PP1284なしでも DIR の一覧表示とプロンプト復帰を確認。GUI/MCPテスト12件も通過。既存のGUIプロセスは再起動しておらず、検証は新規オフスクリーンインスタンスで実施。

追記 2026-12-14 13:40:40 +09:00
PR #68 を develop 向けに作成。別件として #69（全角ラベルの描画）、#70（GRPH+XFER）、#71（HDD保存の永続化）を英語で登録。検証は複製ディスクで実施。

追記 2026-12-14 13:42:03 +09:00
PR #68 を develop に squash merge（7376e5f）。GitHub Actions 成功。Issue #67 は完了としてクローズ済み。ローカル作業ツリーは同期していない。

追記 2026-12-14 14:21:44 +09:00
IDE書き込みをコード調査。BIOSにWRITE実装あり。Unicornコアはイメージを読み取り専用で開き、書き込みをメモリ差分に保持する。実機・再実行の検証は未実施。

追記 2026-12-14 14:27:59 +09:00
Issue #71 用ブランチ codex/issue-71-hdd-write-protect、PR #72 作成。専用作業ツリー build/issue-71-worktree、commit 83c554b。GUI HDD メニューで保護切替。既定ON、OFFで実イメージに永続書込。コアビルド、ABI 11件とPIO 1件成功。GUI実操作・DOS永続化は未検証。

追記 2026-12-14 14:31:05 +09:00
FDD Write Protect を調査。現コアは媒体を1組だけ保持し、FDD1/FDD2 の各マウントが同じ媒体を更新する。ファイルは読込専用で、ゲスト変更はメモリ内のみ。実装未着手。

追記 2026-12-14 14:35:14 +09:00
FDDイメージへの書き込み永続化について英語の Issue #73 を作成。保護切替は別課題。

追記 2026-12-14 14:41:08 +09:00
PR #72 を develop に squash merge（b56e40f）。対象コミットのGitHub Actions成功。ローカル作業ツリーは同期していない。

追記 2026-12-14 14:42:28 +09:00
ユーザーが #71 の検証成功を報告。Issueに英語で記録し完了クローズ。具体的な検証手順は未提示。

追記 2026-12-14 14:46:51 +09:00
Issue #70 GUI側をローカル実装。GRPH/CAPSコード訂正、SHIFT/GRPH/KANA/CAPS/CTRLのクリック保持と色表示を追加。GUIキーテストとMCPテスト各1件成功。DOS日本語入力切替は未検証、既存GUI再起動なし。

追記 2026-12-14 14:52:21 +09:00
稼働中のBack Consoleは13:58:31起動でGUIキー修正より前。127.0.0.1:9800は稼働中、画面にKKCFUNCとNECAI.SYS表示。再起動・キー送信・ディスク変更なし。

追記 2026-12-14 14:56:23 +09:00
BIOS XFER 35hを非ASCIIキーとしてキューに追加。XFER/NFER/GRPH回帰テストは修正前失敗・修正後成功、キーボード7ケース成功。BIOSビルドとGUI用ROM更新済み、稼働中GUIは未再起動。NECAI実動作未検証。

追記 2026-12-14 15:03:16 +09:00
WX3漢字ON/OFF時の下段表示を調査。text GDC PRAMが描画に無視される欠落を修正し、合成分割表示テスト成功。実際のWX3症状との因果・修正効果は未確認。ホストCTRL/SHIFTを同名キー、AltをXFERへ割当、送信順のオフスクリーンテスト成功。稼働GUIは未再起動。

追記 2026-12-14 15:25:24 +09:00
NECAIを複製HDD・別GUIで検証。CTRL+XFERの返却をB500hに修正しON/OFFの画面遷移を確認。ただしON時に辞書の指定が不正ですと表示され変換未確認。#70専用branch codex/issue-70-keyboard-display、commit 0f5f1feをpush。検証GUI停止、元GUIは維持。

追記 2026-12-14 15:37:49 +09:00
WX3の漢字変換中フリーズをMCPで調査。稼働GUIはpauseで停止したまま。C000:9197で単ステップが進まず、有効化したトレースも空。CPU側の暴走ではなく、マップ外アドレスの命令で毎回エミュレーションが終了している可能性が高い。CLIに生スキャンコード投入 `--inject-scancodes` を追加し、ビルドと引数解析のスモークテストのみ実施。

追記 2026-12-14 15:51:47 +09:00
フリーズを再現しトレース取得。CPUは `C000:90E4`↔`C000:90E7` の2命令ループで、INT 09hは入るがキーは消費されない。`C000` はINT 67hドライバのEMS/UMB窓で、物理0xC90E4はゼロ。MCPに `pc98_get_mode`（CR0/CR3/EFLAGS/CR2、PM/V86/PG）と `pc98_mem_read_linear` を追加し、get_state/read_memory/disassemble/traceに反映。ABIテスト12件、GUIキーボード・GDC領域・IDE保護・MCP各テスト通過。別インスタンスでモード取得と線形読み出しを確認。稼働中GUIは要再起動。

追記 2026-12-14 16:22:03 +09:00
WX3の文字欠けを書き込みウォッチポイントで特定。プロンプトの `>` は、WX3常駐FEP（上位メモリ、CS=FFFF、リニア0x100000+）がカーソル位置DIから `sub di,2` して `mov [es:di],0x0020` を実行した結果だった。BIOS作業領域0x054Aのカーソル値は0x0DC8（セル1764のバイトオフセット）で一致。文字欠けは描画ではなくゲストの行再描画。なお書き込み可にするとハングしないことも確認（保護ONの書き込みエラーをWX3が再試行していた）。

追記 2026-12-14 16:41:15 +09:00
原因確定。BIOSが素のXFER 35hをキーバッファに積んでいたため、WX3が自前のINT 09hフックとキューの両方でXFERを受け、変換を二重処理して行を壊していた。素のXFERはキューせず、CTRL+XFERだけB500hで積む形に変更。XFERを積まないテストROMでWX3の変換位置がNP21Wと同じ25行目になり、`>` と末尾文字も正常。CORE-KBD-XFERは新仕様に更新して通過。dist/romsへ反映済み（GUI再起動で有効）。

追記 2026-12-14 16:47:00 +09:00
GUIのホストキー割当を調整。Alt単独は従来どおりXFER、CTRL+AltはCTRL+NFERとしてNFER 51hを送る。WX3のFEP ON/OFFをキーボードから操作できる。GUIキーボードテストとABI 12件は通過。NECAIのCTRL+XFERはGUIのCTRL保持+XFERボタンで送る。

追記 2026-12-14 16:46:33 +09:00
HDDライトプロテクト機能を撤去。保護ONの書き込みエラーでWX3やVZがリトライしてハングするため、混乱の元と判断。コアは常にイメージへ書き込み（r+b、開けなければrbで読み取り専用）、GUIのHDDメニュー項目とAPI、専用テストを削除。ABI 12件、MCP、GUIキーボードのテスト通過。VZは起動直後の実行で暴走し、別のソフトを動かした後なら動くとの報告あり（調査中）。

追記 2026-12-14 17:01:58 +09:00
VZの暴走をMCPで追跡。常駐部 `03D4` が `03D4:014F` の遠隔ポインタで `5D08:2610` を呼ぶが、その領域は全ゼロで、ゼロ命令を延々実行していた。オーバーレイ未読込の状態。ライトプロテクト撤去後のコアで、リセット→起動→最初のプログラムとして `vz` を自動投入したところ、VZは正常にファイル選択画面まで起動し、`5D08:2610` への書き込み監視も発火しなかった。書き込みエラーが原因だった可能性が高い。トレースに `CS`/`IP` 下限で停止する仕掛け（`pc98_trace stop_cs`）を追加して使用。BP/WP/トレースは解除済み。

追記 2026-12-14 17:07:44 +09:00
VZは未解決。EMM386もHIMEMも外した素のDOSでも、起動直後の最初の外部プログラムとして実行すると暴走する（メモリマネージャ無関係）。自動再現では飛び先が回ごとに変わり、`5D08:2610`（全ゼロ）やGVRAM領域の `A5A5:A5A5`（0xA5埋め）を実行。INT履歴は `3E56:001E` でINT 09hが連続し、BXが0xC00ずつ増える異常。他のEXEを先に実行するとVZは正常。次は失敗時と成功時のDOSコール列（INT 21h/INT 1Bh）を比較する。

追記 2026-12-14 17:16:34 +09:00
素のDOS（EMM386/HIMEMなし）でもVZは再現。自動実行の解析で、VZの領域 `1903:0100` に `EB 09 "VZ1.60"` のオーバーレイ風ヘッダがあり、実行はスタックが空（SPがFFFEから0000へ）になってから `pop`/`ret` でIVTやデータへ飛んでいた。キー詰まりなし（kbd_pending=0）、IRQ1は8回のみ。停飛先が毎回変わるため、最初のEXECでのロード/ヘッダ解釈を失敗時と成功時で比較する必要がある。トレースに `stop_cs`（CS/IP下限）と `stop_sp`（CS一致かつSP<=値）を追加し、線形メモリ読み出し・CR0/CR3・診断カウンタと併用。

追記 2026-12-14 17:35:31 +09:00
ROM領域を実機同様に読み取り専用化。`D8000h-DFFFFh`（オプションROM）と `E8000h-FFFFFh`（バンクROM）を独立バッファにマップし、書き込みはフックで無視。`pc98_load_bank` と `pc98_set_window` はバッファへコピーする形に変更。VZは起動時に上位へ向かうゼロ埋めで `D8FFE` を書いていた（WPで捕捉）が、保護後も暴走は残る。VZの停止は `rep movsw`（コピー元 `1903`→`0550`、次チャンク `0903`→`F550` で16bitラップ）で、BIOSスタック領域（0300-03FF、A1800-A1BFF、A1C00-A1FFF）への書き込みは皆無。`mem` を先に実行するとVZは正常起動（`9-93 by c.mos` 表示）。次は失敗時と成功時のVZロードセグメント／PSPを比較する。

追記 2026-12-14 17:40:00 +09:00
VZは常駐（TSR）型エディタで、起動時の `rep movsw` は常駐部の移動。メモリ情報は正常（`0501h`=24h=640KB、`0401h`=78h=15MB/128KB、PSP:0002=0A000h）。PSPは `161A`、`1777`、`1903`、`2726`、`8C2C` などが存在し、`1903` がVZ。`1903→0550`（DOS領域）へ128KB下げる計算と、次チャンクのラップが異常。TSR設置時の確保・移動先計算を、`mem`実行後（正常時）と比較する必要がある。

追記 2026-12-14 18:09:25 +09:00
VZ暴走の引き金を特定。DOSKEY常駐下で `MOUSE` を実行した直後に `vz` を起動すると再現する（3/3、毎回 `1903:3F00`・`SS:SP=1903:000A`）。DOSKEYのみ（3/3正常）、MOUSEのみ（正常）では起きない。当エミュレータでは `MOUSE.COM` が常駐できない（PC-98マウス未実装。バナー後に日本語の「マウスハードウェアが接続されていません」相当を出して終了）。`mem /c` は MOUSE 有無で同一（MSDOS 90,510 / COMMAND 5,344 / DOSKEY 6,336、空き553,024、最大552,912）。MCBチェーンも同一で、INT 33h は `0550:5FD1`（DOSアイドルスタブ）のまま。画面（`cls`）・時間（6秒待ち）では変わらない。MOUSEの後に別のEXE（MEM/ATTRIB）を1回挟むとVZは正常、COM（BATKEY）や上位ゼロ埋めでは常駐せず終了する別の壊れ方になる。ユーザー提供のNP21W `mem /c` では **MOUSEが15,312バイト常駐**しており、VZも正常。環境差はPC-98マウスのエミュレーション有無が濃厚。次はNP21Wでマウスを無効化し、MOUSE失敗時にVZが再現するか確認する。

追記 2026-12-14 18:23:23 +09:00
根本原因を特定して修正。PC-98バスマウスの uPD8255 PPI（`7FD9h`-`7FDFh`、IRQ13/CバスINT6、ベクタ15h、既定120Hz、`BFDBh`で120/60/30/15Hz）をコアに実装した（NP21W `io/mouseif.c` とUNDOCUMENTED 9801の資料を参照）。ポートAはボタン（0=押下）と移動ニブル、ポートBは40h、ポートCはSXY/SHL・bit7の0→1ラッチ・bit4の割り込みゲート（0=許可）、モード93h。`pc98_mouseif_move(m, dx, dy, buttons)` をホスト側フィード用に追加。ハーネスに `CORE-MOUSE-8255` と `CORE-MOUSE-IRQ` を追加し、両方pass。これで `MOUSE.COM` が15,312バイト常駐し（`mem /c` の使用量が102,336→117,648に増加）、元のAUTOEXEC（DOSKEY+MOUSE）のまま `vz` を最初に起動しても正常（`9-93 by c.mos`）。ABI 12件・MCP・GUIキーボード・CORE-KBD-XFER/CORE-RS232C-* も通過。残作業: GUIのホストマウス移動を `pc98_mouseif_move` に配線、ハイレゾモードの8255（61h/63h/65h/67h）対応は未実装。

追記 2026-12-14 20:21:11 +09:00
Issue #79 を起票し、GUIにASCIIテキストのクリップボード連携を実装。Ctrl+Shift+CでTVRAMの80x25文字をホストへコピー、Ctrl+Shift+Vでホスト文字列をPC-98スキャンコードとしてゲストへ送出。BIOSキュー（0528h）を監視して16スロットを超えないよう送出を区切る。貼付開始時はホストCTRL/SHIFTを解放し、ラッチ済みの画面ボタンは維持。`test_gui_clipboard.py` 11件と既存GUI/MCP/ABI/GDCテストが通過。実GUIでの手動確認は未実施。PRを作成予定。

追記 2026-12-14 20:22:13 +09:00
PR #80 を develop 向けに作成（branch feat/gui-clipboard-79、commit 26c8db6）。GitHub Actions のチェックは未登録。実GUIでの手動確認は未実施。

追記 2026-12-14 20:30:12 +09:00
漢字コピーとPNGスクリーンショットを追加。`unicorn-harness/gui/tvram_text.py` で A0000h の文字プレーンをUTF-8化（ANK、JIS X 0208 を euc_jp、9ku-11ku は build_font.py の対応表、外字・NEC拡張の未対応は空白）。`File -> Save Screenshot (PNG)...` は現在の表示を640x400で保存。`test_gui_clipboard.py` 13件、GUI系27件+GDC 1件が通過。DOS 6.20 ゲストへの `ver` 貼付と、DOS 3.30D/KKCFUNC 実画面の日本語デコードを確認。branch feat/gui-clipboard の commit e03e325 を push し、PR #80 を force-push で更新。

追記 2026-12-14 20:33:25 +09:00
12kuの全角罫線と13kuのNEC特殊文字（丸数字、ローマ数字、丸囲み漢字、№、℡など）もUnicode化。外字76h/77hと未対応のNEC/IBM拡張行は空白。`test_gui_clipboard.py` 15件、GUI系29件+GDC 1件が通過。PR #80 は commit 3f157c0 に更新。

追記 2026-12-14 20:34:19 +09:00
スクリーンショットの保存ダイアログ初期位置をユーザーの Pictures に変更（commit bf902ba）。作業ブランチ feat/gui-clipboard、PR #80。

追記 2026-12-14 21:33:31 +09:00
PR #80 を develop に squash merge（9c4ac41）。Issue #79 は COMPLETED でクローズ、#78 もクローズ済み。ローカル develop を 9c4ac41 に更新。`feat/gui-clipboard` は remote と同期したまま。

追記 2026-12-14 21:46:11 +09:00
HDDメニュー整備を branch feat/gui-hdd-tools、Issue #81、PR #82 として作成。`[WP]`表示を撤去し、`File -> Create HDD Image...`（20-200MB、4096バイトHDIヘッダ、シリンダ単位のゼロ領域）を追加。test_gui_hdd.py 5件、GUI系34件通過。別件で build/necai-test.hdi の 0x178800 から DOS 3.30D の MOUSE.SYS（MS$MOUSE、4395バイト）を抽出し、Capstoneの暫定 .asm を build/mouse-sys に生成。Ghidraは未導入で、インポート設定を同ディレクトリに記載。

追記 2026-12-14 21:52:06 +09:00
DOS 6.20 イメージ（build/wx3-test/dos6-bare.hdi 0x2AC400）から MOUSE.COM（Microsoft Mouse Driver 7.02、21166バイト、MD5 8B2C6D7E0889325E38F4FDC67A073EA6）を build/mouse-sys に抽出。完全な線形Capstone .asmとGhidra設定（base 0100:0000、entry 0x100）を追加。DOS 3.30DイメージにはMOUSE.COMはなく、MOUSE.SYSのみ。

追記 2026-12-14 22:14:59 +09:00
MOUSE.COM実行後のVZ暴走を現行developで再確認。build/vz-test/dos6-doskey-nomouse.hdi の複製で `mouse` →「マウスドライバが常駐しました.」、続く `vz` → ファイル一覧まで正常起動（STATE running=true, CS:IP=0550:5FD1, kbd_pending=0）。現行コアでは再現せず、PR #74以前の未実装バスマウスか、再ビルド前のGUIプロセスが原因の可能性。ディスク書き込みは発生していない。

追記 2026-12-14 22:25:52 +09:00
MCPアクセスランプを追加（Issue #83、PR #84、branch feat/gui-mcp-lamp、commit 67d0ea8）。HTTPのinitialize/tools-list/tools-callと直接mcp_call_toolで発光し、GUIテスト30件通過。MCPでDOS 3.3Dインストーラの停止を確認: HDDは全面E5、CPUは一時D800:095xのIDE FORMAT PIOループで進行していたが、その後0000:0064（INT 19hベクタ位置）で停止し、SS:SP=33C7:135Cの内容が "OA:\" でスタック破壊。step/runで進まずtrace空なので、単なる遅延ではなくゲストのリターン/スタック破壊。IDE FORMATのDMA高速化はWIPをstash。


追記 2026-12-15 07:24:00 +09:00
Issue #48（Clean-Room BASIC 実行中の STOP / CTRL+C 中断）を専用作業ツリー build/issue-48-worktree（branch fix/issue-48-basic-break、commit 7669cb2）で実装し、PR #85 を develop 向けに作成。mdl_check_break() と STOP 文（0xD1）を追加し、test_case_loader.py (2/2)、test_run_basic.py (11/11)、test_rom_break.py (2/2)、harness.py (425/425)、rom_test_suite.py (330/330) が全通過。別件としてユーザーから UI メモリパネル順（Memory -> HEXDUMP -> DISASM）および CAPS キーのトグル/ホストリンク未連動の指摘あり。

追記 2026-12-15 07:49:00 +09:00
PR #85 に CONT コマンド（STOP / CTRL+C 中断からの再開、プログラム編集・未停止・RUN/CLEAR/LOAD 後の Can't Continue エラー）を追加し、test_case_loader.py (2/2)、test_run_basic.py (11/11)、test_rom_break.py (3/3)、harness.py (428/428)、rom_test_suite.py (330/330) を通過。オープン中の PR #82・#84・#85 をすべて develop に squash merge し、ローカルの develop（f19b300、back_console.py のローカル PC98_TIMER_IRQ 変更は維持）を更新して make ビルド（dist/banks、dist/roms/、unicorn-harness/diff/libunicorn_pc98.so）を完了。一時作業ツリー build/issue-48-worktree は削除済み。

追記 2026-12-15 07:57:00 +09:00
PR #86（LOAD "COM:" / mdl_com_getc() の STOP/CTRL+C ブレーク対応）を develop に squash merge（daa03d9）。ローカル develop を同期し、.venv に PySide6==6.12.1 と capstone==5.0.9 を再導入、dist/banks と dist/roms を更新。ユーザーより N88-BASIC テープフォーマット仕様（BSAVE 3Ah ヘッダ/レコード/00終端、SAVE 中間言語 D3hx10 + 00hx9終端、SAVE ",A" E6hx10 + 1Ah EOF）を受領。

追記 2026-12-15 08:03:00 +09:00
PR #87（feat/gui-and-save-com）を作成し develop に squash merge。GUI 右側ドックを Memory -> HEX Dump -> Disasm 順に変更、ホスト CapsLock のトグル動作とホスト状態リンクを実装、Serial タブに EOF (1Ah) ボタンを追加。BASIC では SAVE "COM:" / SAVE "COM1:"（0xD3）を core_list() + 1Ah 出力として実装。GUI テスト 25/25、BASIC テスト（test_case_loader 2/2、test_run_basic 11/11、test_rom_break 5/5、test_rom_save 2/2、harness 428/428、rom_test_suite 330/330）全通過。ローカル develop 更新と dist/banks・dist/roms 反映完了。

追記 2026-12-15 08:04:30 +09:00
PR #88（fix/core-com-txrdy）を develop に squash merge。unicorn-harness/core/pc98_core.c のポート 0x32 読み出しが TxRDY(0x01)/TxEMPTY(0x04)/DSR(0x80) を返しておらず、PRINT #1 や SAVE "COM:" で永久待ちになっていた不具合を修正（0x85 | rx_rdy）。あわせて back_console.py の _refresh_serial_dump() で 16 バイト超の TX/RX を分割全出力するよう修正。make -C unicorn-harness/core および GUI/ABI テスト 38/38 全通過。

追記 2026-12-15 08:11:00 +09:00
Issue #89 を起票し、PR #90（fix/issue-89-ins-del-and-dock）を develop に squash merge。BASIC REPL の INS（38h->12h）挿入モードと DEL（39h->7Fh）削除＋行中 BS/DEL/挿入時の画面テイル再描画を mdl_qemu.c / cold_using.h / cold.c / core.c に実装。あわせて back_console.py で Disk Explorer を右側タブグループ（Memory -> HEX Dump -> Disasm -> File View -> Serial -> Disk Explorer）に統合し、GroupedDragging 有効化と View -> Reset Dock Tabs を追加。BASIC テスト（test_rom_editor 2/2 含む全件、harness 429/429、rom_test_suite 330/330）および GUI/ABI テスト 38/38 全通過、ローカル develop 同期と dist/roms 更新済み。

追記 2026-12-15 08:55:00 +09:00
MS-DOS 3.30D インストーラが Disk 1 転送時に停止する不具合を特定・修正。原因は `unicorn-harness/core/pc98_core.c` の FDD DMA (`dmac_phase`) および IDE BMDMA (`ide_exec_dma`) が `uc_mem_write` 後に QEMU JIT の TB キャッシュ (`uc_ctl_remove_cache`) を無効化していなかったこと。`pc98_core.c` を修正し、`test_gui_core_abi.py` に回帰テスト `test_dma_write_invalidates_tb_cache` を追加。70件の unittest と新規 40MB HDI からの Disk 1 転送〜Disk 2 要求までの通し検証を通過。

追記 2026-12-15 09:00:00 +09:00
PR #92 を `develop` (`3fcf135`) へ squash merge 済み。`make -C unicorn-harness/core` でローカルコアを再ビルドし、`unittest` 70件の通過を確認。

追記 2026-12-15 09:12:00 +09:00
MAOIX 等で全角文字が二重・1桁ズレて乱れる問題を調査・修正。TVRAM (`A0000h`) に直接全角文字を書くアプリは左右セルの両方に `bit 7` (`0x80`) を立てない同一 16bit コード（例: `4E04h, 4E04h`）を書き込むが、`unicorn-harness/core/pc98_gfx.c` が `((ch_lo | ch_hi) & 0x80u)` のみで右半分を判定していたため両方左半分が描画されていた。直前セルが全角左半分かつ同一 7bit コードの次セルを右半分と判定するよう修正し、`test_gui_core_abi.py` に `test_tvram_fullwidth_consecutive_pair_renders_right_half` を追加（全71件通過）。

追記 2026-12-15 09:14:00 +09:00
PR #93 を `develop` (`bdb3989`) へ squash merge 済み。

追記 2026-12-15 09:46:00 +09:00
1. NECAI で「辞書の指定が不正です」「ディスクのI/Oでエラーが発生しました」が出て変換できない原因を特定・修正。`bios/src/ide/ide.c` の `ide_try_dma()` が V86 モード（EMM386 有効時）で `C000:62A8`（EMS ページフレーム）等を `(ES << 4) + BP` のまま物理アドレスとして BMDMA に渡していたため、拡張メモリにマップされた V86 リニア先へ届かず全ゼロになっていた。`ide_read_msw() & 1` (PE=1) または `ES >= 0xA000` のときは `return 0` して PIO にフォールバックするよう修正し、`necai_copy.hdi` 上で `CTRL+XFER` → `あい` → `SPACE` → `相` の漢字変換成功を確認。
2. `unicorn-harness/gui/back_console.py` で左 Alt を NFER (`0x51`)、右 Alt (`nativeVirtualKey`/`nativeScanCode`/`Key_AltGr`) を XFER (`0x35`) に割り当て、`test_gui_keyboard.py` に `test_left_alt_nfer_and_right_alt_xfer` を追加。

追記 2026-12-15 09:51:00 +09:00
PR #94 を `develop` (`d55d213`) へ squash merge 済み。`make -C bios/src banks`・`dist/roms/` 更新および `unittest` 72件通過を確認。

追記 2026-12-15 09:56:00 +09:00
WSLg Wayland 環境での物理 Alt 検出修正: `_is_right_alt()` に Wayland evdev スキャンコード `100` (`KEY_RIGHTALT`)、`92` (`ISO_Level3_Shift`)、`XK_Meta_R` (`0xFFE8`)、`0xE038` を追加し、`_is_alt_meta()` で `Key_Meta` に化けた Alt も拾うようにした。さらに `QMenuBar` の Alt ニーモニック横取りを抑止するため `ShortcutOverride` および `menuBar()` の `eventFilter` を追加（全72件通過）。

追記 2026-12-15 10:01:00 +09:00
PR #95 を `develop` (`9111eb3`) へ squash merge 済み。ユーザーより物理 Alt キーでの漢字変換動作を確認との報告あり。

追記 2026-12-15 10:11:00 +09:00
Issue #73 対応を実装:
- `pc98_core.h`/`pc98_core.c`: `fdc_t` に `write_protected`, `dirty`, `img_path`、各セクタに `img_offset` を追加し、ファイルマウント時はデフォルトで Write Protect ON とした。WP ON 時は `WRITE DATA`/`FORMAT TRACK` で `ST1=0x02` (`ST3` bit6 `0x40`) を返して保護。WP OFF 時はメモリ上に変更を保持 (`dirty=1`) し、`pc98_fdc_save_file()` で変更セクタを元ファイルへ書き戻すようにした。
- `back_console.py`: FDD1/FDD2 メニューおよび `File` メニューに `Write Protect`（デフォルト ON、`[WP]` バッジ表示）を追加。変更がある状態で終了／イジェクト／交換しようとすると書き戻し確認ダイアログを表示する。
- `unittest` 74件および `CORE-FD-DMA-READ` / `CORE-FD-DMA-WRITE` 通過。

追記 2026-12-15 10:14:00 +09:00
PR #96 (#73) を `develop` (`8c7a0e9`) へ squash merge 済み。`make -C unicorn-harness/core` および `unittest` 74件通過を確認。

追記 2026-12-15 10:19:00 +09:00
`File > Create FDD Image...` (`CreateFddDialog`, `_create_fdd_image()`) を追加。2HD (1.25MB: 77C/2H/8S×1024B)、2HD (1.44MB: 80C/2H/18S×512B)、2DD (640KB: 80C/2H/8S×512B) の FAT12 フォーマット済み D88 イメージを作成可能。`unittest` 75件通過。


追記 2026-12-15 10:21:00 +09:00
PR #97 (`feat/create-fdd-image`) を `develop` (`48eb7a7`) へ squash merge 済み。現在、稼働中の Back Console（`pc98-fdd-20261215-101931.d88` マウント中）で MS-DOS Ver. 6.00 `FORMAT` 実行時の挙動を確認中。


追記 2026-12-15 10:34:00 +09:00
- v0.1.6 バージョンバンプ PR #98 (`e4cb0c3`) と `README.md` 機能一覧追記 PR #99 (`22fd4bd`) を `develop` へマージ完了（ローカルビルドおよび `unicorn-harness/bios` 75件・`bios/basic/tests` 22件通過）。
- 60Hz 画面描画のワーカースレッド分離＋`QOpenGLWidget` 化を Issue #100 として起票。
- `develop` -> `master` の v0.1.6 リリース PR を作成中。

追記 2026-12-15 14:18:00 +09:00
`uv run create bootdisk freedos`（`unicorn-harness/gui/create_cli.py`）に `--filmtn` / `--vz` / `--fd` / `--lha` オプションと `--show-packages` を追加し、`unicorn-harness/bios/test_create_cli.py` の6件と `uv run create bootdisk freedos --show-packages` の動作を確認。

追記 2026-12-15 15:45:00 +09:00
FreeDOS(98) HDD ブート（`create_cli.py` `_build_hdi_image` / `build/freedos98-hd.hdi`）が失敗する原因を MCP (`pc98-back-console`) で特定・修正:
1. PBR (`pbr16`) が `0000:7C00` に留まったまま `KERNEL.SYS`（約49KB）を `0060:0000` に読み込んでいたため、自身のスタック（`0000:7BD0` 付近）を上書きして `26DD:6055` に暴走していた。`unicorn-harness/gui/boot/pbr16.asm` を自作し、`9000:7C00` へ自己退避＋1セクタFAT16キャッシュ（`8000:0000`）＋32bit LBA対応に差し替え。
2. LBA 1 パーティションテーブルの `sid` が `0xA1` だったのを PC-98 DOS 標準の `0x81` に修正。
3. LBA 0（IPL1）の `0x0FE..0x0FF` に `0x55 0xAA` がなく `0x1FE` のみだったため、FreeDOS(98) `InitDisk` が IBM-PC MBR ディスクと誤認して `HD0` パーティションを認識できていなかった。`0x0FE` にも `0x55 0xAA` を設定。
修正後、`pc98-back-console` 上で `build/freedos98-hd.hdi` から `A: SASI1:512 [FreeDOS98]` として `A:\>` プロンプトまでの起動を確認。`test_boothd_pc98_signatures_and_relocated_pbr` を `test_create_cli.py` に追加。

追記 2026-12-16 21:00:00 +09:00
`feat/basic-int-c4-160` ブランチで Issue #160 を実装。`bios/basic` に `INT C4h` コールバックディスパッチャ（`c4_default_` / `basic_c4_dispatch`）、自動起動行（`0060:0202`）の実行、`RUN"..."` / `LOAD"..."` の `INT C6h`（`DI=0/6/3`）連携を実装し、`bios/basic` 単体テスト 11件 + CPU ハーネス 429件すべて通過。実 FD イメージの検証でも `RUN"..."` から `INT B0h` / `INT C6h` によるファイルオープン・全セクタ読み込み・クローズ・`core_repl()` 復帰まで到達することを確認（対象ファイル自体が JIS 漢字テキストデータだったため BASIC 構文評価後にプロンプトへ戻る正常系挙動を確認）。

追記 2026-12-16 21:12:00 +09:00
PR #161（`feat/basic-int-c4-160`）を作成。あわせて `0060:0505 = 1` で `E800:0002` へ飛び `1600:0000` の機械語ローダを起動するタイプの調査結果を Issue #162 として起票。
