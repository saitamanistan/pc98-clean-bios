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

追記 2026-12-15 22:54:00 +09:00
Issue #100 の実装を開始。`back_console.py` にネイティブコア呼び出しを直列化するロックとフレーム/CPUワーカースレッドを追加。GUIタイマーは最新のRGBフレームの表示と低頻度パネル更新を担当する。QOpenGLWidget は採用せず既存合成を維持。構文・差分チェック済み、GUI実行確認は未実施。

追記 2026-12-15 23:04:51 +09:00
YS II の Program disk を FDD1、Disk A を FDD2 に挿入した状態を MCP で調査。リセット後も画面は BIOS 起動表示のまま。状態は `running=true`、`FDD1` 操作数132、`FDD2` 操作数0、FDD装備値 `0003h`。破壊的操作なし。単ディスク時との差分とブート失敗原因は未確定。

追記 2026-12-15 23:18:00 +09:00
FDD媒体をドライブ別に保持する修正を実装。FDCコントローラーとコマンド状態は共通、媒体・WP・dirty・イメージパス・セクター配列はドライブ別。FDD1/FDD2の交換・イジェクト・書き戻しを個別化。C/Python構文コンパイルと共有ライブラリのリンク成功。workspace内の既存 `.so` は読み取り専用で通常ビルドに失敗したため、同じライブラリを `/tmp` でビルド後、ローカルコアへ配置。GUIでのYS II起動確認は未実施。旧GUIプロセスはこの実行環境から確認・終了できず、Windows PowerShell連携もWSL接続エラー。

追記 2026-12-15 23:28:20 +09:00
GUI停止の依頼を受け、Ubuntu WSLのプロセス一覧からYS II媒体で起動したBack Console PID 474237を特定して終了、再照会で消失を確認。別のBack Console PID 231182 (`--hdd1 build/necai-test.hdi --mcp-port 9801`) はPS state `S` (sleeping) で、Z zombieではなく、別媒体を開いているため維持。
GUIフリーズ対策として `_FrameWorker` のCPU実行を10,000命令単位でロック解除し、各フレーム区間の実行時間を最大8msに制限。描画とUI周期表示用のレジスタ/カウンター/CRT/キー/heatmap/I/Oをワーカーで取得し、GUI側はスナップショットだけで更新。Serial drainを一tick最大16バッチに制限。Python構文コンパイルと `git diff --check` 成功、GUI実測は未実施。

追記 2026-12-15 23:37:09 +09:00
YS IIタイトル表示後のMCP読取調査。FDD1/FDD2アクセスは1677/31で、FDD2媒体も実際に読まれてタイトルまで到達。画面はYS-2タイトル。CPUは `0160:269C/269E` を反復し、`CS:[266C]` の値1が0になるのを待つメモリポーリング。3秒後も値1、IF=1、`irq0=0`、FM OPNAアクセス数0。PIC master maskポート02hの最終値79hでIRQ0 bit0はマスク状態。FM未実装による停止の証拠はなく、タイマー/イベント未到達が有力だが、当該フラグをクリアする経路は未確定。リセット・キー送信なし。

追記 2026-12-16 00:15:32 +09:00
YS IIが待つIRQ2 (INT 0Ah) 用にGDC VSYNCの周期、64hでの再許可、PIC経由の配信を実装。共有ライブラリのビルド成功。ゲーム実行は未確認。

追記 2026-12-16 00:22:32 +09:00
YS IIデモでデジタルパレットの書き込み更新をMCPで観測。GVRAM単独表示にもGDCの200ライン設定を適用し、全ゼロのデジタルパレットを黒として描画するよう修正。ビルド成功。デモの色の実機比較は未実施。

追記 2026-12-16 00:26:48 +09:00
GDC VSYNCとIRQ2を命令数基準から単調時計の56.42 Hzへ変更。共有ライブラリのビルド成功。GUIを再起動してデモ速度を確認する。

追記 2026-12-16 00:28:27 +09:00
YS IIがGDC PRAMの表示開始ワードアドレス0000h/2000hを切り替えることをMCP逆アセンブルで確認。描画時にSAD1を400ラインでも適用。再ビルド成功。色の実機比較は未実施。

追記 2026-12-16 00:30:01 +09:00
GDC ZOOM 46hの表示倍率を反映し、GUIの200L判定をGDCのSL1または2倍表示に統一。BIOS作業領域のCRTタイミングフラグは判定から除外。ビルド成功。再起動後のYS II実表示は未確認。

追記 2026-12-16 00:31:20 +09:00
右側にGDC / Paletteタブを追加。SAD1・SL1・PRAM・ピッチ・表示倍率・パレットレジスタと色をワーカーのスナップショットから表示。コアのビルドとPython構文確認済み。GUI実表示は未確認。

追記 2026-12-16 00:33:53 +09:00
GDC / Paletteタブにデジタル8色とアナログ16色の両方を常時表示し、有効な方をactiveと表示。Python構文確認済み。

追記 2026-12-16 00:35:20 +09:00
NEC PC-9800 Technical Data Book Hardware 1993 p.189との照合でデジタルパレットAAh (1/5) とACh (2/6) の参照が逆と判明。コアの描画とGUIタブを修正。ビルド・Python構文確認済み。YS II実表示は未確認。

追記 2026-12-16 00:37:59 +09:00
68hの200LINEフリップフロップを描画倍率に反映し、GUIの200L判定とGDCタブに同じ実効倍率を表示。共有ライブラリを再ビルド。YS II実表示は未確認。

追記 2026-12-16 00:44:06 +09:00
MCPでYS IIの0160:1CC9、1DAA、1DD4がBIOS_FLAG0 (0000:0500) bit 0を参照することを確認。0ならOUT 6Ah,00hでデジタル、1ならOUT 6Ah,01hでアナログと16エントリのパレット設定に分岐。稼働中の0500hは20hでbit 0=0。パレットINは全ポート0回。実機相当のBIOS_FLAG0初期化を照合する。

追記 2026-12-16 00:52:47 +09:00
POSTでBIOS_FLAG0 bit 0を既定でセットし、アナログ16色対応を公開するよう変更。メモリマップを更新しGUI用ROMを再生成。再起動後のYS IIフェードは未確認。

追記 2026-12-16 05:46:35 +09:00
YS IIローダー0060:0584が054Ch bit 2未設定時に0500h bit 0を消すことを特定。POSTで両フラグを初期化しGUI用ROMを再生成。MCPリセット後、0500h=21h、054Ch=84h、6Ah=01h、Analog16 / 200Lを確認。

追記 2026-12-16 06:26:01 +09:00
PC-98画面を専用QWidgetに変更。16msの画面タイマーからQImageを直接描画し、診断側は50msタイマーに分離。Python構文とdiff確認済み。GUI実行時の速度は未計測。

追記 2026-12-16 06:26:34 +09:00
GDC / Paletteタブの色一覧を現在有効なパレットのみに変更。デジタル8色とアナログ16色をモードに合わせて切替。

追記 2026-12-16 06:29:22 +09:00
YS IIのAnalog16/200L状態を別コアで起動して描画を各100回計測。中央値は合成RGB生成0.823ms、GVRAMのみ0.557ms、Qtオフスクリーンの等倍0.149ms、960x600への拡大0.522ms。稼働GUIの実FPSとロック待ちは未計測。描画完了基準の次回時刻と16ms GUIポーリングを次の候補とする。

追記 2026-12-16 06:31:50 +09:00
別Wayland GUIでYS IIのディスクコピーを起動し約9秒計測。生成56.72fps、描画56.74fps、描画間隔中央値16.057ms/P95 31.774ms、生成からGUIポーリング中央値7.820ms/P95 15.210ms。RGB生成0.669ms、Qt描画0.371ms、ロック待ち0.003ms（各中央値）。完了起点の生成タイマーと独立したGUIポーリングが主なボトルネック。

追記 2026-12-16 06:33:30 +09:00
GUIを固定60Hz枠とフレーム完成通知で描画。非アクティブまたは最小化時は4枠ごと約15Hzで描画し、CPU実行枠は60Hzのまま。Python構文と差分確認済み。

追記 2026-12-16 06:50:07 +09:00
ymfm 7c148285のYM2608を追加。コアでI/OとIRQ12、別スレッドでPCM合成、Qtの48kHz stereoへ出力。FM / OPNAタブに6chの音程・キーオンと鍵盤を追加。SW4=08h、SSG入力のIRQストラップ11でYS IIがINT14hを登録。別コアのYS IIで非ゼロPCM（peak 5414）、試験音でキーオンとタイマーA IRQのセット・解除、WSL RDP Sinkへの書き込み、ヘッドレス起動を確認。リズムROMと86 PCM回路は対象外。

追記 2026-12-16 06:50:49 +09:00
ディスクコピーのYS IIを別Wayland GUIで起動し、FM / OPNAタブの表示、Qt音声出力ActiveState、非ゼロPCM peak 5360を確認。

追記 2026-12-16 07:42:34 +09:00
OPNAタイマーを命令数から単調時計へ変更。Timer Bは設定F0hで中央値4.618ms（理論4.615ms）。FM / OPNAに6ch個別鍵盤、Default/デバイス選択、Muteを追加。別Wayland GUIのYS IIでRDP SinkがActive、PCM peak 5939、Mute/Unmuteの音量設定と鍵盤6台を確認。旧GUIのPulseストリームは4秒間無音。

追記 2026-12-16 07:48:20 +09:00
音声バッファを80msに増やし、QAudioSinkと補充を専用Qtスレッドへ分離。YS IIの実Wayland GUIでリサイズと0.5秒のUI停止を模擬し、停止中の音声補充100回すべてActive、最大間隔5.74ms。SSG A/B/Cの音程、トーン、ノイズ、音量の表示も確認。ユーザーから音切れ解消の報告あり。

追記 2026-12-16 07:51:08 +09:00
Issue #112とdevelop向けPR #113を作成。ブランチfeat/back-console-av、コミットe807b5c。ゲーム名、ディスク、ローカル記録と生成メタデータを公開差分から除外。別作業ツリーでコア/CLIビルド、Qt起動、CORE-POST-WA確認済み。作業中の元ブランチは維持。

追記 2026-12-16 08:02:00 +09:00
FM / OPNA タブの SSG (PSG) A/B/C 各チャンネルに `FmKeyboard` 鍵盤を追加し、`_refresh_opna_view()` でトーン有効・音量非ゼロ時の音程 (`midi`) を鍵盤へ反映するよう修正。`unicorn-harness/bios/test_gui_opna.py` (1/1) と `py_compile` / `git diff --check` を通過。稼働中の GUI を再起動して実表示を確認する。

追記 2026-12-16 08:03:30 +09:00
`FmKeyboard` のオクターブラベル（`C0`, `C1`, ...）描画を省略し、`setMinimumHeight` を 37 から 24 へ縮小して縦方向の占有面積を削減。`test_gui_opna.py` (1/1) と `py_compile` / `git diff --check` 通過。

追記 2026-12-16 08:04:30 +09:00
`View` メニューのパネル表示切替一覧に、`GDC / Palette` (`self.gdc_dock.toggleViewAction()`) と `FM / OPNA` (`self.opna_dock.toggleViewAction()`) を追加。`test_gui_opna.py` (2/2) と `py_compile` / `git diff --check` を通過。

追記 2026-12-16 08:08:00 +09:00
アルカノイドのウェイト機構を MCP で解析。IVT INT 08h (IRQ0) が `0800:C1CD` にフックされており、ハンドラ内でウェイトフラグ `byte ptr [0xe0ba]` を 0 クリアし、`0800:F000`（サウンド更新）を呼んだ後、PIT ch.0（ポート `77h`=30h モード0、`71h`=`2000h`/`2800h`、約240Hz / 4.17ms 周期）を再設定していた。実機高速化の原因は `pc98_core.c` の PIT ch.0 (`timer_advance`/`timer_interval`) が VSYNC/OPNA と異なり実時間ではなく命令数基準（8MHz想定・約33,333命令ごと）で IRQ0 を発火しているため（観測中に `irq0` が数秒で 23,187 → 93,292 へ +70,105 増加）。

追記 2026-12-16 08:13:00 +09:00
PIT ch.0（IRQ0）を実時間（単調時計）化する `timer_irq = 2` を `pc98_core.c` / `pc98_core.h` に実装し、`back_console.py` の既定値（`PC98_TIMER_IRQ`）を `"2"` に変更。`make -C unicorn-harness/core` ビルド成功、`test_gui_core_abi.py` (16/16、`test_realtime_pit_irq0_paces_240hz_by_wall_clock` 含む)、`test_gui_opna.py` (2/2)、`TimerIrqTests` (4/4)、`git diff --check` が全通過。稼働中の GUI を再起動するとアルカノイド等に反映される。

追記 2026-12-16 08:15:00 +09:00
アルカノイドの高速動作を再調査。`timer_irq = 2` により `irq0` は実時間 240Hz（5,545 → 6,086）になったが、本体ゲームループは IRQ0（`0800:C1CD` はサウンド用）ではなく、`0800:0489` の CPU 命令ビジーループ（`mov bh, al; mov bl, 1; dec bx; jne 0x495`）でウェイトを取っていた。`_FrameWorker` が 60Hz 1フレームあたり最大 8ms（`pc98_run_continue(10000)` × 最大 80 スライス = 約 48 MIPS）無制限に回すため、8MHz 実機（約 1 MIPS）の数十倍で動作する。

追記 2026-12-16 08:17:00 +09:00
`back_console.py` に `Hardware -> CPU Speed` メニューを追加（`Unlimited` / `V30 8MHz (~1 MIPS)` / `386SX 16MHz (~2.5 MIPS)` / `386DX 33MHz (~6 MIPS)` / `486DX2 66MHz (~20 MIPS)`）し、`_FrameWorker` で 60Hz フレームあたりの命令数上限によるスロットリングを実装。`test_gui_opna.py` (3/3) および `test_gui_core_abi.py` (16/16)、`py_compile`、`git diff --check` が全通過。

追記 2026-12-16 08:16:00 +09:00
ユーザーより実 GUI 再起動後に良好に動作している旨の報告を受領（SSG 鍵盤、オクターブラベル省略、View メニュー、実時間 IRQ0、Hardware -> CPU Speed スロットリング）。

追記 2026-12-16 08:19:00 +09:00
Issue #114（https://github.com/saitamanistan/pc98-clean-bios/issues/114）と PR #115（https://github.com/saitamanistan/pc98-clean-bios/pull/115、branch `feat/opna-ssg-and-realtime-pit` → base `feat/back-console-av`、commit `cf4a519`）を作成。専用作業ツリー `/tmp/pc98-pit-ssg-pr` でビルドおよび `test_gui_opna.py` (3/3)・`test_gui_core_abi.py` (16/16) 通過を確認済み。

追記 2026-12-16 08:23:00 +09:00
FM / OPNA タブに `Volume` スライダー（`0%`〜`400%`、既定 `100%`）を追加し、`OpnaAudioOutput` で 16bit PCM サンプルのゲインスケーリング＋クリップを行うように実装。`test_gui_opna.py` (4/4)・`py_compile`・`git diff --check` を通過し、PR #115 (`eff09c1`) にも push 済み。

追記 2026-12-16 08:27:00 +09:00
FM と SSG のバランスを個別に調整できるよう、`pc98_opna.cpp` / `pc98_core.c` に `pc98_set_opna_mix(m, fm_percent, ssg_percent)`（`std::atomic<int>` でロックフリー参照）を追加し、`back_console.py` の `FM / OPNA` タブに `FM`（`0%`〜`400%`）・`SSG`（`0%`〜`400%`）スライダーを追加。ローカルおよび PR 作業ツリーでコアビルドと `test_gui_core_abi.py` (17/17)・`test_gui_opna.py` (4/4) を通過し、PR #115 (`5cd1953`) へ push 済み。

追記 2026-12-16 08:30:00 +09:00
`FM / OPNA` パネルの縦間隔を `setSpacing(2)` / `setContentsMargins(6, 6, 6, 6)` に詰め、単独の `SSG` 見出し行を削除して `SSG A` / `SSG B` / `SSG C` の表記に変更。`test_gui_opna.py` (4/4)・`py_compile`・`git diff --check` を通過し、PR #115 (`a39bb8c`) へ push 済み。

追記 2026-12-16 08:32:00 +09:00
Issue #114 の本文とコメント（https://github.com/saitamanistan/pc98-clean-bios/issues/114#issuecomment-7753277314）を、OPNA `Volume` / `FM` / `SSG` スライダーと鍵盤レイアウト調整（PR #115 `a39bb8c`）を含めた最新内容へ更新済み。

追記 2026-12-16 08:46:00 +09:00
YS II のウェイト機構を MCP で解析。タイトル/汎用ウェイト `0160:2680` / `0160:2699` は `INT 0Ah` (IRQ2 / GDC VSYNC, 56.42Hz) で `[0x266c]` をデクリメントする方式だが、画面切替・ダブルバッファ描画ループ側のウェイト `0160:07EE`（`0160:0805`）は `in al, 0xA0` で VSYNC=1 (`0x24`) のみをポーリング（VSYNC=0 待ちなし）してから `SAD1` (`0x70`) を切り替えていた。`gdc_status()` の VSYNC=1 期間は 0.886ms（`VSYNC_FRAME_NS / 20`）あるため、`Unlimited` CPU 速度では 1 回の VSYNC パルス（0.886ms）内に複数フレーム分の描画と `0160:0805` 通過が完了して高速進行する。

追記 2026-12-16 08:53:00 +09:00
`pc98_core.c` の `gdc_status()` VSYNC=1 パルス幅を `VSYNC_FRAME_NS / 20`（約 886µs）から `VSYNC_PULSE_NS`（`20µs`）へ短縮し、レベルポーリングのみの VSYNC 待ちループが 1 パルス内で複数フレーム素通りしないよう調整。`make -C unicorn-harness/core` ビルドと `test_gui_core_abi.py` (17/17)・`test_gui_opna.py` (4/4) を通過し、PR #115 (`9b6496c`) へ push 済み。

追記 2026-12-16 09:08:00 +09:00
`View` メニューに `200-Line Scanlines` トグルを追加し、`pc98_gfx.c` で `layer_mode & 0x200` 指定時かつ 200 ラインモード（`repeat > 1`）の奇数行（`y & 1`）を黒のままスキップするように実装。`make -C unicorn-harness/core` ビルドおよび `test_gui_core_abi.py` (18/18)・`test_gui_opna.py` (4/4) を通過し、PR #115 (`8b0e835`) へ push 済み。

追記 2026-12-16 09:13:00 +09:00
`View` メニューに `OpenGL Renderer` トグルを追加。`Pc98Screen`（通常 `QWidget`）と `Pc98OpenGLScreen`（`QtOpenGLWidgets.QOpenGLWidget`、切替時に遅延生成）を `QStackedWidget` で切り替えられるように実装し、`test_gui_opna.py` (4/4)・`py_compile`・`git diff --check` を通過、PR #115 (`18f61d4`) へ push 済み。

追記 2026-12-16 09:17:00 +09:00
ユーザー確認により WSLg では `QOpenGLWidget` がモッサリするため、`View -> OpenGL Renderer`（`Pc98OpenGLScreen` / `QStackedWidget`）を撤去し、軽量な通常 `QWidget`（`Pc98Screen`）のみに戻した。`test_gui_opna.py` (4/4)・`py_compile`・`git diff --check` を通過し、PR #115 (`3bc5a34`) へ push 済み。

追記 2026-12-16 09:20:00 +09:00
OPNA の `Volume` / `FM` / `SSG` スライダーの表示範囲を `0%`〜`150%`（既定 `100%`）に変更し、`Volume` は UI `100%` を従来の `400%`（`4.0x` ゲイン、`150%` で `6.0x`）にマッピング。`test_gui_opna.py` (4/4)・`py_compile`・`git diff --check` を通過し、PR #115 (`55d1bcd`) へ push 済み。

追記 2026-12-16 09:24:00 +09:00
`QSettings("pc98-clean-bios", "BackConsole")` により、ドックタブの ON/OFF・配置（`saveState`/`restoreState`）、`200-Line Scanlines`・`1:1 Pixel Scale`・レイヤー選択、および OPNA の `Volume` / `FM` / `SSG` / `Mute` を終了時に保存し、次回起動時に復元するよう実装。`test_gui_opna.py` (5/5)・`py_compile`・`git diff --check` を通過し、PR #115 (`3a67af9`) へ push 済み。

追記 2026-12-16 09:28:00 +09:00
`_FrameWorker.run()` の `8ms` CPU 打ち切りを廃止し、`Unlimited` 時は `next_frame`（16.67ms 境界）まで 10,000 命令スライス（スライス間のロック解放＋`time.sleep(0)` 付き）で連続実行するように変更。8.67ms の CPU 休止による 20µs VSYNC パルス取りこぼしを解消。`test_gui_opna.py` (5/5)・`py_compile`・`git diff --check` を通過し、PR #115 (`96e0cb8`) へ push 済み。

追記 2026-12-16 09:32:00 +09:00
`_FrameWorker.run()` のフレーム周期を `1.0 / 60.0` (60Hz) から PC-98 GDC VSYNC と同じ `100.0 / 5642.0` (56.42Hz) へ変更し、56.42Hz と 60Hz のビート（毎秒約3.6回の二重サンプリングによる横スクロールのカクつき）を解消。`test_gui_opna.py` (5/5)・`py_compile`・`git diff --check` を通過し、PR #115 (`c052f96`) へ push 済み。

追記 2026-12-16 09:34:00 +09:00
ユーザーより実 GUI 再起動後に横スクロールの引っかかりが激減した旨の報告を受領。

追記 2026-12-16 09:36:00 +09:00
`_FrameWorker.run()` の初期 `next_frame` を `CLOCK_MONOTONIC` 上の VSYNC 周期の中間点（`(k + 0.5) * interval`、約 8.86ms オフセット）に位相固定し、ゲストの描画・`SAD1` 切替完了後に安定してフレームを取得するよう修正。`test_gui_opna.py` (5/5)・`py_compile`・`git diff --check` を通過し、PR #115 (`16d965e`) へ push 済み。

追記 2026-12-16 09:40:00 +09:00
`File -> Reload App` (`on_reload_app`) 時にも `_save_ui_settings()` を呼ぶようにし、さらに全8ドックの可視状態（`dock/visible/{objectName}`）を `QSettings` に明示保存・復元、ツールバーに `objectName="ControlsToolBar"` を設定して `saveState`/`restoreState` が確実に動くよう修正。`test_gui_opna.py` (5/5)・`py_compile`・`git diff --check` を通過し、PR #115 (`17670e6`) へ push 済み。

追記 2026-12-16 09:44:00 +09:00
MCP で `0160:26D2`（`0160:26CE` の `in al, 0xa0` VSYNC=1 ポーリング）での停止を確認。20µs の固定パルスでは OS スケジューリングや描画ロック中にパルスが終了してポーリングが VSYNC を全く拾えなくなるため、`vsync_advance()` がフレーム進捗を観測した時点から 250µs の `vsync_pulse_end_ns` を立てる方式に修正し、コアを再ビルド。`test_gui_core_abi.py` (18/18)・`test_gui_opna.py` (5/5) を通過し、PR #115 (`a24a8b0`) へ push 済み。

追記 2026-12-16 09:46:00 +09:00
ユーザーより実 GUI 再起動後に合格（画面表示・VSYNC 進行・横スクロール・View タブ保存・OPNA 音量/バランス・SSG 鍵盤すべて良好）の報告を受領。

追記 2026-12-16 09:42:30 +09:00
PR #115（`feat/back-console-av` へ）、PR #111（`develop` へ）、PR #113（CI 通過後 `develop` へ）、および `v0.1.8` バージョンバンプ PR #116（`chore/bump-0.1.8` → `develop`、CI 通過後）をすべてマージ完了。`docs/RELEASE.md` に従い `release/v0.1.8` → `master` のリリース PR #117（https://github.com/saitamanistan/pc98-clean-bios/pull/117）を作成し、`Build, Test, and Release` (2m26s) の成功を確認済み。

追記 2026-12-16 09:44:30 +09:00
PR #117（`release: v0.1.8`）を `--merge` で `master` にマージし、一時作業ツリー（`/tmp/pc98-pit-ssg-pr`, `/tmp/pc98-release-v017`）と一時ブランチ（`feat/opna-ssg-and-realtime-pit`, `release/v0.1.8`）を削除済み。`master` 上で自動リリースワークフロー（`Build, Test, and Release`）が起動したことを確認。

追記 2026-12-16 09:47:00 +09:00
`v0.1.8`（PR #117）に含まれて完了した Issue #114 と #100 にコメントを付けてクローズ。未完了の #42（動画キャプチャ）、#41（OPNA の WAV/MP3 エクスポート）、#21（SASI/SCSI）はオープン維持。

追記 2026-12-16 11:36:00 +09:00
ユーザー確認のうえ、Issue #41（https://github.com/saitamanistan/pc98-clean-bios/issues/41）に `v0.1.8`（PR #113・#115・#117）で YM2608 OPNA 合成・IRQ12 タイマー・ライブ再生/バランス調整を実装済みである旨（CLI のオフライン WAV/MP3 出力が必要になれば別 Issue で扱う旨）をコメントしてクローズ。

追記 2026-12-16 11:37:00 +09:00
ユーザー方針により、Issue #42（https://github.com/saitamanistan/pc98-clean-bios/issues/42）を外部キャプチャソフト利用のため実装不要（`not planned`）としてコメント付きでクローズ。

追記 2026-12-16 11:51:00 +09:00
Ys II オープニング（「制作 日本ファルコム (株)」）で遷移待ちに見える件を MCP で調査。`0160:064E` が音楽終了フラグ `[0160:3280] == 0`（`INT 14h` 内の `0160:28A2` でクリア）を待っており、曲終了後に正常遷移することを確認。あわせて、`Hardware -> Sound Buffer`（`20 ms` / `40 ms` / `80 ms (Default)` / `120 ms` / `200 ms`、QSettings `opna/buffer_ms` 保存）を `unicorn-harness/gui/back_console.py` に追加し、`test_gui_opna.py` (6/6) の通過を確認。

追記 2026-12-16 11:57:00 +09:00
Issue #118 / PR #119（Sound Buffer メニュー）および別 Issue #120 / PR #121（`CPU Speed` 制限時の `_FrameWorker._frame_budget()` による 1 ms サブフレーム分割実行で `V30 8MHz` 時の OPNA テンポ不安定を解消）を `develop` 向けに作成。`test_gui_opna.py` (7/7) 通過済み。

追記 2026-12-16 11:58:00 +09:00
ユーザーより、`V30 8MHz` 設定でも音がなめらかになったことの実機（GUI）確認を受領。

追記 2026-12-16 12:03:00 +09:00
PR #119（Issue #118）および PR #121（Issue #120、`origin/develop` へリベースして競合解消後 CI 通過）をともに `develop` へ squash merge し、作業ブランチを削除済み。

追記 2026-12-16 12:48:00 +09:00
MS-DOS（6.20 / 3.30D）が起動しなくなった原因を特定・修正。`post.c` で `BIOS_FLAG0` (`0500h`) bit 0 を `1` に変更したことで、MS-DOS `IO.SYS` が `BIOS_FLAG1` (`0501h`) bit 3 = 0 かつ `0500h` bit 0 = 1 のときに行う `INT 1Ah` パッチ（`sti; push ds; push dx; jmp far [orig_int1a + 0x19]`）が有効化され、`int1a_entry_` が 6 バイトしかないため `+0x19` が隣の `int1b_entry_ + 1` に着地し、スタックが 2 バイトずれて `IRET` で `3FFA:0000` 等のゼロ領域へ暴走していた。`bios/src/bios/bios_entry.asm` と `bios/src/bios/int1a.c` の `int1a_entry` 先頭に `sti; push ds; push dx; jmp short +20; 20x nop`（計 `0x19` バイト）と `+0x19` 位置の `pop dx; pop ds` を配置し、`make -C bios/src banks` と `dist/roms/` 反映後に MS-DOS 6.20 (`A:\>`)・MS-DOS 3.30D (`A>`) の起動および `test_gui_core_abi.py` (18/18) 通過を確認。

追記 2026-12-16 13:12:00 +09:00
Issue #122・PR #123（`fix/int1a-dos-boot-compat`、`test_int1a_iosys_plus_0x19_patch_keeps_stack_balanced` 追加）および `v0.1.9` バンプ PR #124（`chore/bump-0.1.9`）の CI 通過後に `develop` へ squash merge 完了（Issue #122 クローズ済み）。続いて `release/v0.1.9` → `master` の PR #125 を CI 通過後に `--merge` でマージし、`master` 上で自動リリースワークフローが起動済み。一時作業ツリー `/tmp/pc98-fix-int1a-dos` と一時ブランチは削除済み。

追記 2026-12-16 13:16:00 +09:00
稼働中のアルカノイドの入力処理を MCP で解析し、`0800:B988` が `INT 18h AH=04h` でテンキー `4`（`46h`）・`6`（`48h`）・`8`（`43h`）・`5`（`47h`）・`2`（`4Bh`）と `SPACE`（`34h`）をセンスしていることを確認。`unicorn-harness/gui/back_console.py` に `_QT_KEYPAD_TO_PC98`（`Qt.KeypadModifier` 判定、`40h`–`50h`）を追加し、`unicorn-harness/bios/test_gui_keyboard.py` の `test_keypad_modifier_sends_pc98_numpad_scancodes` (1/1) および `py_compile` の通過を確認。稼働中の GUI は要再起動。

追記 2026-12-16 13:18:00 +09:00
`Qt.KeypadModifier` → PC-98 テンキースキャンコード対応を Issue #126・PR #127（`fix/gui-keypad-scancodes` → `develop`、`767b146`）として作成。一時作業ツリー `/tmp/pc98-fix-keypad` は削除済み。

追記 2026-12-16 13:35:00 +09:00
MCP で確認した VSYNC フェード停止（`0C48:2E49`）の原因2件について、仕様（`spec/io-map.md`, `spec/bios/minimal-boot.md`）を追記し、テスト追加（`test_pic_ocw3_irr_isr_readback`, `CORE-POST-INT0A-EOI`）→実装→検証を完了。`bios/src/bios/int08.asm`・`bios.h`・`post.c` に `int0a_entry`（`out 64h, al` + `out 00h, 20h` + `iret`）を追加し、`unicorn-harness/core/pc98_core.c` に PIC `00h`/`08h` の OCW3（`0Ah`/`0Bh`）IRR/ISR 読み出しおよびバスマウス IRQ13 の `mouse_slave_isr`/`mouse_master_isr` 追跡を追加。`test_gui_core_abi.py` (19/19) と `CORE-POST-INT0A-EOI` / `CORE-POST-INT08-EOI` / `CORE-MOUSE-IRQ` の通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 13:42:00 +09:00
`spec/bios/harness-gui-back-console.md` に `Pc98Screen` バスマウス入力仕様を追記し、`unicorn-harness/gui/back_console.py` の `Pc98Screen`（`setMouseTracking(True)`, `mouseMoveEvent`/`mousePressEvent`/`mouseReleaseEvent`/`leaveEvent`）から `pc98_mouseif_move` へ相対 `(dx, dy)` とボタン状態（左/右/中）を転送するよう実装。`test_screen_mouse_forwards_to_bus_mouse` の通過を確認（なお `test_gui_keyboard.py` 内の既存の2件 `test_fdd_write_protect_ui_and_close_save_prompt` / `test_modifier_combinations_and_indicators` は既存のまま失敗）。稼働中の GUI は再起動が必要。

追記 2026-12-16 13:52:00 +09:00
OPNA `INT 14h`（IRQ12）の `1 → 0 → 1` エッジ取りこぼし（`0EC2:7F88` サウンドフェードアウト待ち停止の原因）を修正。`spec/io-map.md` に `188h`–`18Eh` 読み書き時の IRQ12 ライン同期仕様を追記し、`unicorn-harness/core/pc98_core.c` に `opna_sync_irq` を追加して `opna_read`・`opna_write`・`opna_advance_machine` で呼び出すよう変更。`test_gui_core_abi.py` に `test_opna_irq12_resets_and_refires_across_io_within_chunk` を追加し、20/20 全通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 13:56:00 +09:00
カーソル消去（`INT 18h AH=12h` や直接の Text GDC `CSRFORM 4Bh`）が画面描画に反映されない問題を修正。`pc98_gfx.c` が `053Eh` のみを参照しており `INT 18h AH=0Fh` の `053Eh=CX` 書込や直接の `CSRFORM` で上書き/無視されていたため、`spec/io-map.md` に `60h/62h` `CSRFORM (4Bh)` `DC` ビット仕様を追記し、`pc98_gfx.c` で `text_gdc_csrform_set` / `text_gdc_cur_on` を追跡・優先するよう実装。`test_text_gdc_area.py` に `test_csrform_dc_controls_cursor_visibility` を追加し、`test_text_gdc_area.py`・`test_pc98_gfx_hw.py`・`test_gui_core_abi.py` 計 29/29 通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:00:00 +09:00
オープニングデモ等のダブルバッファ描画（`A4h`/`A6h` ページ切替）が真っ黒になる問題と、外字（`76xx`–`77xx`）が描画されない問題を修正。
1) `pc98_gfx.c` の `case 0xA6:` で `n_mem_hooks == 0`（GRCG OFF 時の直接 VRAM 書込）のまま `draw_bank` を切り替える際、旧バンクの `uc_mem` 内容を `g->gvram[draw_bank]` へ退避せず `sync_all_planes` で上書きしていた不具合を修正（`spec/io-map.md` `A4h/A6h` 追記、`test_gvram_page_flip_preserves_bank_contents` 追加）。
2) `pc98_gfx.h`/`pc98_gfx.c` に `gfx_set_gaiji` を追加し、`pc98_core.c` の `m->gaiji`（`A1h`/`A3h`/`A5h`/`A9h` 書込）を `gfx_render_rgb24` で描画するよう修正（`spec/bios/harness-gui-back-console.md` 追記、`test_gaiji_renders_from_cg_ram` 追加）。
`make -C unicorn-harness/core` 後、`test_text_gdc_area.py`・`test_pc98_gfx_hw.py`・`test_gui_core_abi.py` 計 31/31 全通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:04:00 +09:00
アニメ中の縦つぶれ対策として、Graphic GDC（`A0h`/`A2h`）の `CSRFORM`（`4Bh`）パラメータ byte 0 bits `4:0`（`LR`: 行あたりスキャンライン数 − 1）を `pc98_gfx.c` の `gfx_vertical_repeat` に反映（`ZOOM` 1× 時に `LR > 0` なら `LR + 1` 倍縦拡大）。`spec/io-map.md` `A0h` に仕様を追記し、`test_gui_core_abi.py` に `test_gvram_csrform_lr1_doubles_scanlines` を追加、`test_text_gdc_area.py`・`test_pc98_gfx_hw.py`・`test_gui_core_abi.py` 計 32/32 全通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:07:00 +09:00
`View -> 4:3 CRT Aspect Ratio` を `unicorn-harness/gui/back_console.py` に追加。`spec/bios/harness-gui-back-console.md` に仕様を追記し、`Pc98Screen.target_rect()` で `640×400`（16:10 既定）と `640×480`（4:3、画面サイズに合わせて `KeepAspectRatio` 縮小）を切り替えられるよう実装。`test_gui_opna.py` の `test_view_menu_includes_gdc_and_opna_docks` の通過を確認（`test_opna_volume_slider_and_pcm_gain` はローカル QSettings `50 != 100` により失敗）。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:12:00 +09:00
OPNA 演奏中のぶちぶちノイズの原因を修正。`unicorn-harness/gui/back_console.py` の `OpnaAudioOutput.pump()` が `pc98_read_opna_pcm` 呼び出し前に `window.lib.lock.acquire(blocking=False)` を要求しており、`_FrameWorker` が `pc98_run` 中にロックを保持していると 5ms オーディオポンプが読み出しをスキップしてバッファアンダーランしていた。`pc98_read_opna_pcm` は `opna->lock` でスレッドセーフなため CPU ロック取得を削除（`spec/bios/harness-gui-back-console.md` 追記、`test_audio_pump_does_not_skip_when_cpu_lock_held` 追加）。`test_audio_pump_does_not_skip_when_cpu_lock_held`・`test_frame_budget_paces_ips_limit_across_frame` の通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:18:00 +09:00
`OpnaAudioOutput.pump()` のストリーム開始時プリフィル（`bufferSize() // 2` の無音先行書込）と、`FM / OPNA` タブへの ADPCM 再生状態表示（Bank 1 `00h`–`0Bh` の `PLAY/REC/RPT/STOP`・パン・レート・レベル）を追加。`pc98_opna.h`/`pc98_opna.cpp`/`pc98_core.h`/`pc98_core.c` に `opna_adpcm_debug`・`pc98_get_opna_adpcm_debug` を実装し、`back_console.py` に統合。`make -C unicorn-harness/core` 後、`test_gui_core_abi.py` (24/24)、`test_audio_pump_does_not_skip_when_cpu_lock_held` (1/1)、`test_opna_adpcm_debug_label_updates` (1/1) の通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:21:00 +09:00
`FM / OPNA` の `Volume` スライダ表示を実ゲインに一致する `0%–600%`（既定 `400%` = 4.0 倍、`percent / 100.0`）へ修正（`spec/bios/harness-gui-back-console.md` 追記、`back_console.py` 修正、`test_opna_volume_slider_and_pcm_gain` 更新・通過）。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:35:00 +09:00
YM2608 リズム音源 ROM 読込（`pc98_load_opna_rhythm_rom`、`dist/roms/ym2608_adpcm_rom.bin`、ROM 無し時は `0x08` 無音フォールバック）および `ACCESS_ADPCM_B` 256 KiB RAM を `pc98_opna.cpp`/`pc98_core.c`/`back_console.py` に実装し、`test_gui_core_abi.py` (25/25) と実 ROM での 6 音色発音を確認。未実装の周辺機能として GitHub Issue #128（EGC `4A0h-4AFh`）、#129（Graphic GDC `PRAM` 分割/`PITCH`/`START`・`STOP`・40桁テキスト）、#130（PC-9801-86 PCM `A462h-A46Ch`）を作成。

追記 2026-12-16 14:43:00 +09:00
PR #131（`feat/pic-gfx-opna-mouse` → `develop`）を作成し、さらに `FM / OPNA` タブへ YM2608 リズム音源（`BD`/`SD`/`TOP`/`HH`/`TOM`/`RIM` 発音ラッチ＋Total Level）の表示（`opna_rhythm_debug`・`pc98_get_opna_rhythm_debug`・`opna_rhythm_label`）を追加して同ブランチへプッシュ完了。`test_gui_core_abi.py` (26/26)、`test_opna_rhythm_label_shows_active_drums` (1/1) 通過を確認。稼働中の GUI は再起動が必要。

追記 2026-12-16 14:46:00 +09:00
`FM / OPNA` のリズム表示を `BD` / `SD` / `TOP` / `HH` / `TOM` / `RIM` の 6 個のボックス（発音時レベルに応じた緑→黄色のカラー変化＋減衰フェード）に変更し、PR #131 へ追加プッシュ完了。`test_opna_rhythm_label_shows_active_drums` (1/1) 通過を確認。稼働中の GUI は再起動が必要。


追記 2026-12-16 15:15:00 +09:00
PR #131 の CI 失敗（`CORE-POST-WA` / `CORE-POST-IVT-FILL`）を `unicorn-harness/bios/bios_harness.py` で修正して CI パス後に `develop` へ squash merge。続けて `chore/bump-0.1.10`（PR #133）および `release/v0.1.10`（PR #136 → `master`）を実施し、`v0.1.10` リリースが公開されたことを確認。また Issue #132（OPNA ADPCM-B `BRDY` 停止）、#134（Disasm タブへのデバッグボタン移動）、#135（HDD2 スロット追加）を起票し、Issue #132 については `unicorn-harness/core/pc98_opna.cpp` の `opna_advance()` で `control.synth.generate()` を進める修正と `test_opna_adpcm_b_cpu_playback_sets_brdy` を実装（`test_gui_core_abi.py` 27/27 パス）、PR #137 として `develop` へ squash merge 完了。

追記 2026-12-16 15:32:00 +09:00
Issue #132 のフォローアップとして、CPU 直接転送時の ADPCM-B アンダーランで `STATUS_INTERNAL_PLAYING` やデコーダ状態（`m_accumulator`/`m_adpcm_step`/`STATUS_EOS`）がリセットされないよう `unicorn-harness/core/third_party/ymfm/ymfm_adpcm.cpp` を修正し、PR #138・PR #139 をそれぞれ CI パス後に `develop` へ squash merge 完了（`test_gui_core_abi.py` 27/27 パス）。起動時のアプリ停止が解消して音声出力を確認済み。

追記 2026-12-16 15:56:00 +09:00
PR #140（OPNA 単一チップ化）、PR #141（CPU 直接転送 ADPCM-B 20ms クッション）、PR #143（Issue #142: `pc98_core.c` 専用ネイティブ `pthread` CPU ワーカー＋ロックフリー画面描画）をそれぞれ CI パス後に `develop` へ squash merge 完了。続けて Issue #134（`BOOT`/`RESET`/`PAUSE`/`STEP IN`/`OVER` ボタンの `Disasm` タブ内移動）を `back_console.py` に実装し、`test_execution_buttons_live_in_disasm_dock_not_toolbar` のパスを確認、PR #144（`feat/disasm-tab-exec-buttons` → `develop`）をオープンして CI 待ち。

追記 2026-12-16 16:07:00 +09:00
PR #144（Issue #134）および PR #145（Text GDC `STOP`/`START` 追跡）を CI パス後に `develop` へ squash merge 完了。さらに Text GDC `CSRW`（`49h` on `62h`）によるハードウェアカーソル位置を `pc98_gfx.c` で追跡するよう修正し（画面外へカーソル移動して隠すゲームで古い BDA `[054Ah]` 位置に点滅カーソルが残る問題を解消）、`test_text_gdc_csrw_moves_cursor_offscreen` を追加（`test_gui_core_abi` 30/30 パス）、PR #146 としてオープンして CI 待ち。

追記 2026-12-16 16:08:00 +09:00
`pc98_gfx.c` に Text GDC `CSRFORM (4Bh)` のカーソル開始／終了ライン（`SC`/`EC`）追跡を追加（`SC > EC` でカーソルを隠すソフトに対応）し、`back_console.py` に `QT_LOGGING_RULES=qt.multimedia.*=false`・`PIPEWIRE_DEBUG=0` を追加して起動時の FFmpeg/`pw.conf` ログを抑止。`test_gui_core_abi` 30/30 パスを確認し、PR #147 としてオープン・CI 待ち。

追記 2026-12-16 16:10:00 +09:00
PR #147（`CSRFORM` `SC`/`EC` 対応＋起動時 QtMultimedia/PipeWire ログ抑止）を CI パス後に `develop` へ squash merge 完了。

追記 2026-12-16 16:15:00 +09:00
PR #148（`pc98_gfx.c` で Text GDC `6Ch`/`6Dh` `GDC_STOP` および `6Bh` `GDC_START` を認識）を CI パス後に `develop` へ squash merge 完了。`INT 18h AH=0Dh` によるテキスト画面およびカーソル非表示が実機・NP21W 通りに機能することを確認済み。

追記 2026-12-16 16:43:00 +09:00
PR #151（`on_reset` クラッシュ修正）、PR #152（`Emulation -> Reset (Soft)` 追加）、PR #153（`pc98_gfx.c` で `0Dh` `VSYNC_MASTER` を `GDC_START` と誤認しないよう修正）をすべて `develop` へ squash merge。続けて `chore/bump-0.1.11`（PR #149）および `release/v0.1.11`（PR #150 → `master`）を実施し、ワークフロー `49745894712` 成功および GitHub リリース `v0.1.11`（`pc98-clean-bios-v0.1.11.zip`）の公開を確認済み。

追記 2026-12-16 17:43:50 +09:00
#128 の対応可否を調査。既存の pc98_gfx の VRAM フックが実装の入口になる。

追記 2026-12-16 17:44:06 +09:00
#129 の対応可否も調査。#128 と pc98_gfx.c を共有する。

追記 2026-12-16 18:00:20 +09:00
#128/#129 をローカルに実装。Unicorn の関連テスト 49 件と、2HD FDD デモの起動・Space による 4 画面の循環を確認。デモのソースは examples/gdc-egc、生成物は Git 除外の build/gdc-egc-demo。

追記 2026-12-16 18:45:35 +09:00
FDD デモに GDC FIGD の菱形と EGC の画面外タイルの VSYNC アニメーションを追加。build/gdc-egc-demo/pc98-gdc-egc-vsync.img を生成し、Unicorn で起動とアニメーションを確認。

追記 2026-12-16 18:48:59 +09:00
現行 GUI の MCP で背景転送直前の 6Ah 07h→05h→06h、4A4h=3100h を確認。EGC のモードロックを修正してコアを再ビルド。

追記 2026-12-16 18:54:38 +09:00
#128/#129 の変更とデモのソースを develop 向け PR #154 として提出。隔離したチェックアウトでも Unicorn 関連 51 件合格。

追記 2026-12-16 18:58:28 +09:00
PR #154 と #155 が CI を通過して develop へマージ済み。master 向けリリース PR #156 を作成。

追記 2026-12-16 19:03:00 +09:00
PR #156 を master へマージし、v0.1.12 の公開を確認。GitHub Actions 49770081610 成功。


追記 2026-12-16 19:34:00 +09:00
作業ツリーを `origin/develop`（`c05ec64`、`v0.1.12`）へ同期・整理し、ブランチ `feat/86-pcm-130` で Issue #130（PC-9801-86 PCM `A460h`–`A46Ch`）の仕様追記（`spec/io-map.md`）、テスト追加（`unicorn-harness/bios/test_gui_core_abi.py` 3件）、実装（`pc98_opna.h`/`pc98_opna.cpp`/`pc98_core.c`）を完了。コア再ビルドおよび `test_gui_core_abi.py` + `test_gui_opna.py` 計 58/58 通過を確認済み。


追記 2026-12-16 19:40:00 +09:00
稼働中の Back Console を MCP で調査し、フェードアウト後（パレット `(1, 1, 1)` 状態）に `1C17:9D43` が Text GDC (`60h`) の bit 6（`0x40`, HSYNC）の `1`→`0` 遷移待ちで停止していることを特定。`spec/io-map.md` に 24.83 kHz（`40,274 ns` 周期・`8,000 ns` ブランキング）の仕様を追記し、`pc98_core.c` の `gdc_status()` へ HSYNC ビットを実装、`test_gui_core_abi.py` に `test_gdc_status_hsync_bit6_toggles_when_gdc_vsync_enabled` を追加（42/42 通過）。ローカル `libunicorn_pc98.so` 再ビルド済み（稼働中 GUI は再起動で反映）。


追記 2026-12-16 19:47:00 +09:00
`zunsoft` 実行時の画面真っ暗を MCP で調査。`layer=2`（GVRAM のみ）には正常に描画されている一方、`layer=0`（Composite）が真っ暗であり、`g->gdc_display_on == 0` が原因と特定。`pc98_gfx.c` の `gdc_write_cmd()` で Graphic GDC（`A2h`）の `0Dh`（`BCTRL` 表示許可）が `gdc_display_on = 1` に含まれていなかったため修正し、`spec/io-map.md` と `test_graphic_gdc_partitions_pitch_and_display_enable` を更新。再ビルド後、`test_gui_core_abi.py` + `test_pc98_gfx_hw.py` 計 49/49 通過、PR #158 へ追加プッシュ済み。


追記 2026-12-16 20:06:00 +09:00
対戦型シューティングゲーム画面で全スプライトに黒い矩形と縦縞が出る不具合を MCP で解析。`1689:04B5`（`4A4h = 0x0CC0` マスク抜き）および `1689:04DA`（`4A4h = 0x28FC` スプライト OR 合成）を確認し、`pc98_gfx.c` の `egc_rop()` が 3 入力 ROP テーブルの `term & 2` (`dst`) と `term & 1` (`pat`) を逆にしていたため `0xC0` が `src & pat`、`0xFC` が `src | pat` になっていたことを特定・修正。`test_gui_core_abi.py` の `test_egc_background_and_cpu_rop_in_reverse`（`0x3C`）・`test_egc_all_rop_truth_tables` を実機仕様に合わせて更新し、`test_gui_core_abi.py` + `test_pc98_gfx_hw.py` 49/49 通過および `libunicorn_pc98.so` 再ビルドを完了。


追記 2026-12-16 20:10:00 +09:00
東方夢時空でも `0x64`（VSYNC）進行中に `0x08`（Slave PIC / `INT 14h`）が `2426` で停止し無音になる症状を確認。`pc98_core.c` の `opna_sync_irq()` が `0 → 1` エッジのみを検出していたため、ISR/マスク解除後に OPNA IRQ ラインが `1` のまま残ると再発火しない点を修正（`!m->opna_slave_isr && !m->opna_master_isr && m->pic[1].has_mask && !(m->pic[1].mask & 0x10u)` 時にレベル再アサート）。`test_gui_core_abi.py` 42/42 通過、`libunicorn_pc98.so` 再ビルド、PR #158 へプッシュ済み。


追記 2026-12-16 20:18:00 +09:00
EMM386 環境下の ZUNSOFT 4/5 作目で `1ED6:0386`（`INT 60h AH=05h` PMD 小節同期待ち）で停止する原因を特定・修正。ゲームが PIT ch.0（`0x71` = `0x09`）を高頻度化し、EMM386 V86 リフレクション経由の `INT 08h` 処理が実時間間隔を上回るため、`timer_advance()` の先頭にある `try_irq0()` が毎チャンク `IF=1` を奪って `IF=0` にし、後続の `vsync_advance()`（`INT 0Ah`）と `opna_advance_machine()`（`INT 14h`）が完全に飢餓状態になっていた。`timer_advance()` で `vsync_advance()` と `opna_advance_machine()` を `try_irq0()` より先に評価するよう修正し、`test_gui_core_abi.py` 42/42 通過・`libunicorn_pc98.so` 再ビルド・PR #158 プッシュ完了。

追記 2026-12-16 20:19:00 +09:00
`unicorn-harness/core/pc98_core.c` に `wait_for_if()` を抽出し、`try_irq0()`・`try_irq1()`・`vsync_advance()`・`opna_advance_machine()` で共通利用するよう修正（`IF=0` のチャンク境界で VSYNC IRQ2 と OPNA IRQ12 が餓死して PIT IRQ0 に奪われ続ける問題を解消）。`make -C unicorn-harness/core` で警告なしビルド、`test_gui_core_abi.py` 42件通過。

追記 2026-12-16 20:30:00 +09:00
`unicorn-harness/core/pc98_core.c` に `deliver_hw_irq()` を抽出し、`vsync_advance()` と `opna_advance_machine()` でも `cb_intr()` 直後に `if (m->pm_ss_fixup) apply_pm_ss_fixup(m);` を実行するよう修正（`wait_for_if()` 先頭にも保護を追加）。`make -C unicorn-harness/core` で警告なしビルド、`test_gui_core_abi.py` 42件通過。

追記 2026-12-16 20:33:30 +09:00
ユーザー実機検証にて、対象タイトル群がすべて正常動作することを確認。PR #158（`fix/gdc-hsync-status`, `fdc1601`）の CI 完了待ち。

追記 2026-12-16 20:41:30 +09:00
FD から N88-DISK-BASIC 経由で `RUN"..."` するタイプの起動失敗を調査し、`bios/basic` に常駐 DISK-BASIC からの `INT C4h` コールバック（`00310`）が未実装である原因を特定。Issue #160 として英語で起票。

追記 2026-12-16 23:07:24 +09:00
PR #167 を develop に squash merge（d3e67fc）。PR #168（release/v0.1.14 → master）を作成。バージョン整合チェック成功、GitHub Actions の結果待ち。

追記 2026-12-16 23:10:12 +09:00
PR #168 の build-and-test 成功後、master に通常マージ（6a0c9b4）。ローカル develop は d3e67fc に fast-forward 済み。リリース run 49815984552 が進行中。

追記 2026-12-16 23:12:40 +09:00
v0.1.14 を GitHub Releases で公開確認。run 49815984552 の build-and-test と release は成功。

追記 2026-12-17 08:06:29 +09:00
ゼビウス D88 を MCP で調査。起動後 Syntax error in 21328、CS:IP=9000:CF65 で実行進まず LIST 入力も未消費。再起動して同症状。0060:1410=1600h、1600:0000 は 1E 06 50 53 ... で、BASIC行形式として読むとリンク061Eh・行番号5350h=21328。機械語に見える内容が BASIC プログラム領域と重複する可能性。別にディスク C16/H0 等には各バイトを左1ビット回転すると整合するBASIC 3候補があり、build/xevious-recovered-basic.txt に抽出。元D88 SHA256は作業前後一致。trace は空、disable済み。起動対象・変換範囲と原因は未確定。

追記 2026-12-17 08:10:57 +09:00
ユーザー依頼で元ゼビウスD88を複製し build/xevious-basic-rotated-repair.d88 を作成。D88トラック32/34/38のBASICレコード966/966/972バイトのみ各バイト左1ビット回転。元ファイルSHA256不変。コピーで59/59/60行と終端1Ahを再解析確認。実際の起動・動作は未検証、正しい修復範囲か未確定。

追記 2026-12-17 08:18:51 +0900
ゼビウスのIPLが読み込む1200:0000の登録表は 02 00 FF FF C6 00 76 00 C7 00 0C 0E。scan_segmentが+02=FFFFを拒否しC6未登録だったため、0000/FFFFを受理する変更と回帰テストを追加。実ディスク複製＋独立オフスクリーンGUIでC6登録、INT C6/B4/load/executeをトレース。最後は INT B1h 呼び先0000:0000で停止、操作可能なBASICには未到達。INT C4hの不足が関連する可能性あり（未確定）。既存GUIや元ディスクは維持。専用GUIは停止済み。focused test とBASIC harness 430件通過。

追記 2026-12-17 08:28:09 +0900
目標は元ディスクの内容を変えず、こちらのBIOSでゼビウスのタイトル表示まで起動。ユーザーはNP21W＋本家ROM＋元ディスクで User identifier? に空Enter後、タイトル到達を報告し画像提示。回転データを破損とする判断は撤回、試作修正版は使用非推奨。複製ディスクでC6登録後、起動コマンド RUN "ORG" が0060:0202に用意されることを確認。現行はこれを実行せず DI=0 を直接呼ぶ。本家ROM BASIC単体ではB1は既定登録済み、数種AXで保存される動作を測定しB1既定IRETを試行、BASIC 430件通過。修正後はC4への呼び出しで停止。

追記 2026-12-17 08:32:47 +0900
ユーザー目標は元D88を変更せず本BIOSでゼビウスを起動。実ディスクのC6 load後に0060:0202="RUN \"ORG\""が書かれるのを観測し、コマンドを無視しDI=0を直接呼ぶ問題を修正。架空常駐サービスの起動コマンドを使う失敗→成功テスト追加。RUN ファイル名もカセットの失敗→成功テストを追加して対応。実ディスクは現在Syntax error→Ok（ディスクファイル読込未対応）。BASICハーネス432/432成功、通常ROMはビルド済みでGUI配布先未更新。本家ROM単体は比較ハーネスBOOT OK。元D88複製の分離GUIのみ使用。

追記 2026-12-17 08:34:27 +0900
標準 make -C bios/basic test 全通過（Python 2/11/5/2/2、harness 432、ROM suite 330）。RUN ファイル指定はカセットで検証済み、ディスクファイルは未対応。実D88複製の自動起動は Syntax error→Ok、User identifier?未到達。元D88 SHA256不変。build/xevious-diskbasic-prompt.bin は自動実行迂回の一時調査用、完成ROMではない。独立テストGUI停止済み。

追記 2026-12-17 08:36:47 +0900
ゼビウス復元BASIC候補に含まれる構文を本家ROMと比較。10 ON STOP GOSUB 100 / 20 PRINT 7 / 30 END / 100 RETURN は本家で7、現行はSyntax error in 10。10 STOP ON / 20 PRINT 7 / 30 END は本家で7、現行はBreak in 10。両構文はディスク読込に加える未対応課題。元ディスクは参照のみ。

追記 2026-12-17 08:43:16 +0900
ON STOP GOSUBの数値行・ラベル、STOP ON/OFF/STOPを追加。STOPキーのハンドラ分岐、RETURN、CTRL+C維持、STOP STOP中の保留とSTOP ON後実行をROMテストで確認。本家ROMではイベント無しの構文と未定義行を確認済み、キーイベントの詳細比較は未完。make -C bios/basic test 成功（Python 2/11/8/2/2、harness 434、ROM suite 332）。dist/banksは更新、dist/romsと稼働GUIは未更新。ゼビウス元D88起動はディスクファイル読込・C4未対応で未達。

追記 2026-12-17 08:48:27 +0900
ROM BASICの引数なし CALL でDEF SEG指定セグメント:数値変数のオフセットへ機械語を呼び、IRETでBASICに復帰する処理を追加。本家ROMでPOKEコードが90を書き戻すことと引数なしAX=0を測定。回帰は失敗→成功、CALL SUBで0800hへ飛ぶ例も通過。make testのハーネス437・ROM suite 335・他単体群成功、追加の実ROM起動テスト1件成功。CALL引数、DEF USR/USR、ディスクからの機械語ロードは未対応。dist/banks更新、dist/romsと稼働GUIは未更新。

追記 2026-12-17 08:54:00 +0900
本家ROMを外部動作のみ比較。DEF CALL TEST=...はSyntax error、独自作成のCALL実験はIRETで90出力後に復帰、RETFでは後続PRINT・Okを観測できず。引数付きではAX=個数、DS:BXが後ろの引数から並ぶオフセット・セグメント組を指し、こちらで作成した測定コードのLES DI,[BX]経由で整数変数を書き換えられる。観測に基づく独自実装として整数引数CALLを追加、1個・2個の順番と実ROM起動テストを実施。make -C bios/basic testは個別2/11/8/2/2/2、harness439、ROM suite337成功。本家ROMコードの転写なし。元ディスク起動は未達、dist/roms未更新。

追記 2026-12-17 09:01:15 +0900
本家ROMの外部観測でUSR(123)とUSR(1.5)はIRETのみで引数を返し、未定義はUndefined user function。DS:BX=0060:141A、0060:1414は整数2/単精度4、DS:[BX]を書換えると結果に反映。DEF USR/USRを整数・単精度および番号付きで限定実装、該当3件とハーネス442/442成功。整数式など型判定・倍精度・文字列・入れ子は未検証。dist/romsと稼働GUIは未更新。次はDISK BASIC読込み。

追記 2026-12-17 14:12:46 +0900
ユーザー指摘の行末閉じ引用符省略を本家ROMで確認し、LOADパーサーとカセット回帰テストを修正。元D88複製上で独自検査コードからC6ファイルオープンを呼びORGのFCB取得を確認。読み出し状態フラグを調査目的で一時変更すると、C6からORGの回転データ先頭を取得し、左回転後にBASIC行レコードが一致。正規初期化条件は未確定、修正を本体には未採用。本家BASICを混成環境で起動する試みはBIOS差で停止し、有効な比較にならなかった。

追記 2026-12-17 14:47:13 +0900
C6入力モード49hによる保護BASICとバイナリの限定読込、プログラム中のRUN/LOAD、COLORパレット、INT A1hの限定GSCREENを試作。元D88と同一ハッシュの複製を分離GUIで起動し、著作権表示とNOW LOADINGまで確認、タイトルとUser identifier?は未到達。AREAEND1は物理5000h〜E62Fhへのロードで、BASIC BSS物理2D7Ch〜7BBBhと重なることをリンク結果から確認。停止原因との因果は未確定。全回帰テスト実行中。元ROMコードの転写なし。

追記 2026-12-17 14:52:00 +0900
MCPで物理5000h先頭にAREAEND1の先頭ペイロードを確認し、BSSへの実書込みが判明。ただし停止原因を単独で証明していない。分離GUIは一時停止。make -C bios/basic test 成功：harness 452/452、ROM suite 344/344、単体2/11/8/3/2/2/2。次はBASIC作業領域とゲームの低メモリを両立する設計と回帰試験、本家ROM動作比較を続行する。

追記 2026-12-17 14:51 +0900
GitHub Issue #172に重複の観測、通常の配置改善案と検証条件を記録。ユーザー提案の386以降の保護モード・仮想8086モード・ページング案も追記した。実現性、共有メモリとCALLや割り込みの切替、旧CPU互換性は未検証。

追記 2026-12-17 14:55 +0900
ユーザー指定により実モードでの再配置に絞りIssue #172にフィジビリティを記録。製品ROMのbasic_w.mapで以前のBSS範囲を訂正: 物理2D88h〜7C1Bh、5000h未満に全BSSを収めるには少なくとも11292バイトの削減または分離が必要。rom_syms.incはハーネス用に上書きされ得る。配列次元情報6144バイトと文字列固定領域が候補だが移動先・互換性は未検証。CLEAR引数は現在評価のみで領域設定を行わない。実装変更や追加テストは行っていない。

追記 2026-12-17 20:30 +0900
純正ROMのローカルUnicornスタブでCLEAR ,&H1700前後のFRE(0) 63216→13055、FRE(3) 524304→13312を観測。1200/1400/1800/2000も測定しspecに条件付き記載。合成C6で5000hへ8192バイト読込後PRINT 42は成功するが59バイトが変化する問題を再現。bios/basic/tests/test_disk_low_memory.pyを追加し2件中1件は期待どおり失敗、1024バイトは成功。製品実装は未変更。次は実モードでの内部データ分離設計、純正CLEARの境界条件測定と回帰成功、複製ディスク起動。Issue #172に結果記録。

追記 2026-12-17 20:59 +0900
ユーザー提案: 内部データセグメントをずらし、固定アドレス参照は意図に応じて扱う。entry_boot.asmは現在DS/SS/ES=0060h、basic_near_farは0060h固定、MDLの局所要求へのfar変換も0060h固定。公開WAの0060h固定と内部・スタック参照を区別する必要がある。CALL/USRとC6のDSも要検証。移動先と予約方法は未決、実装・動作検証は未着手。

追記 2026-12-17 21:04:50 +09:00
低メモリへのディスク読込みで 8192 バイトの破損を再現。内部 DS/SS を上位メモリに置く実験を進める。純正 ROM は外部動作の比較に限定し、媒体は複製を使う。

追記 2026-12-17 21:34:29 +09:00
再配置試作で複製D88のタイトル文字とSPACE待ちまで到達。User identifier?は出ず、ロゴ欠落・40桁幅の差が残る。INKEY$、平文BASIC、行長1AhとEOFの区別、一時文字列の再利用を追加。元D88と複製のSHA256は一致。試作は未完成で公開ROMへ未反映。

追記 2026-12-17 21:52:35 +09:00
純正ROM測定でCALL時DS=SS=0060h、SCREEN 0,0,0,0でA6=00/A2=0Dを観測。対応し、40桁文字幅のハードウェア設定を追加。複製D88のNOW LOADING中はロゴ正常、その後のロードでロゴが崩壊することを時系列PNGで確認。全ROM回帰には数値異常と380KB配列の容量不足が残る。

追記 2026-12-18 05:21:32 +09:00
数値回帰はテストドライバがIF=0時にもIRQ9を実行した問題と判明。保留・再配送とゲストスタック使用を実装し、専用2件成功。BASIC内部をプログラム直後の既存64KB予約へ移す試作（通常2000h、常駐2600h）に変更し、対象数値3ケースと380KB配列、低メモリ回帰8件が成功。複製D88はSPACE待ち継続、ロゴ破損は未解決。全テスト再実行中。

追記 2026-12-18 11:28:50 +09:00
origin/feat/gdc-unimplemented-batch を feat/basic-boot に fast-forward（801b683）。既存の追跡済み変更は stash から復元し、egg-info の依存関係競合を解消。stash は保全のため残存。統合後ビルド・回帰を実行中。SPACE後の INT 98h 未設定を検出し、純正ROMの外部観測に基づく限定的テキストクリアを追加、CALL回帰4件成功。ロゴ破損とその後の進行は未解決。

追記 2026-12-18 11:30:16 +09:00
統合後 banks と diff ライブラリのビルド、BASIC 全回帰 CPU 461/461、ROM 349/349 成功。複製ディスクを隔離起動しSPACE待ちまで到達、ロゴ部分のVRAM破損は引き続き再現。

追記 2026-12-18 11:43:02 +09:00
GDC統合版の複製ディスク起動を時系列観測。ロゴ描画直後からロード後までGDC PRAM表示開始は0、表示・アクセスページは0のまま。A800:0000への後続データロードが表示先と重なる。本家の表示開始・ページは未測定。

追記 2026-12-18 12:08:52 +09:00
純正NP21Wのタイトル待ち保存状態でGDC表示開始0、表示0、アクセス0、PRAM 00 00 00 59を測定。ロード済みデータは純正のVRAMページ1と一致。ディスク上の起動BASICは053Ch bit7と0501hのクロックを見て分岐し、400ライン版はロード中にA6hを切り替える。

追記 2026-12-18T12:16:54+09:00
複製ディスクを最終ROMで起動。GDCは400ライン、表示開始0、表示・アクセスページ0でタイトル待ち。ロゴ、文字、案内行、カーソルを実画面で検証。SPACE後は機械語処理へ進行。元D88のハッシュは複製と一致。BASIC CPU 461件とROM 349件を通過。

追記 2026-12-18T12:18:28+09:00
検証済みコミット4eef572をorigin/feat/basic-bootにSSHでpushし、fetchで一致確認。

追記 2026-12-18T12:21:13+09:00
GUI既定のdist/romsに旧ROMバンクが残存。dist/banksのビルド済み8バンクを反映しハッシュ一致。ROM上書き指定なしの独立GUIを複製ディスクで起動し、MCPの画面と400ライン状態を照合。ユーザーも改善を確認。

追記 2026-12-18T12:23:16+09:00
スコア画面の黄色い断片を稼働GUI（MCP 9800）から読取観測。TVRAM単独で再現、GVRAMは黒。A1000hテンプレートのA1714hとA1B98h付近のバイトが表示文字と一致。ユーザーのGUIは操作していない。

追記 2026-12-18T12:26:05+09:00
ユーザー指示でMCP 9800を一時停止。1700:2F2Cのキー状態待ち。複製MCP 9812の書込監視でFDD BIOSのA1714hとA1B98hへの書込を捕捉。

追記 2026-12-18T12:33:19+09:00
FDD BIOSのBASIC公開スタック経路は、転送先が重ならない場合に呼び出し元スタックで処理し、文字VRAMの保留領域にも書かない。赤でA1704h上書き、緑でセクターとVRAMの両方を確認。複製のハイスコアで黄色い断片なし。GUI既定bank7更新、9812通常起動でA1710h/A1B98hを確認。9800は一時停止を維持。

追記 2026-12-18 12:35:26 +09:00
FDD文字VRAM保持修正 db3b523 を feat/basic-boot にpushしリモート一致を確認。

追記 2026-12-18 18:28:00 +09:00
別 worktree `build/bios-shared-stack-worktree`、ブランチ `exp/bios-shared-stack`（origin/develop ベース）で BIOS 私有スタックを共通化。FD/IDE/SASI のスタックを INT 1Fh と同じ `0A1C0:0400` の 1 KiB 共有スタックへ統一し、IDE PRD テーブルを `A1800h` へ移動。INT 1Fh は共有スタック上からの呼び出し時に SP を固定トップへ戻さず現在のスタックを継続する。`CORE-INT1F-SHARED-STACK` を追加し、Unicorn BIOS core 全件通過。メイン作業ツリーの未コミット変更には未着手。

追記 2026-12-18 20:02:00 +0900
Issue #162 の前提を再確認。`0060:0505h` は N88-BASIC の SRV 種別（1 = N88-BASIC(86)）で、INS モードでも `1600:0000` ハンドオーバーフラグでもない（PC-Techknow 9800 のワークエリア表）。`1600:0000` は FD ブートディスクの常駐 DISK-BASIC が `0000:0500h` bit 4 を見て far call しており、現行 develop の `scan_segment` `0xFFFF` 対応と常駐 C6/B4 呼び出しで動作済み。`0505` を ROM から呼ぶ実装は別ディスクでクラッシュするため不採用。あわせて Back Console の INS ランプが誤って `0060:0505h` を読んでいたため、プロジェクト定義セル `0000:05E0h` に移動した。仕様を `spec/memory-map.md`・`spec/basic/rom-boundary.md`・`spec/basic/editor.md` に追記し、`test_gui_keyboard.py`・`test_rom_editor.py` を更新、`test_rom_handover.py` を常駐 C6 が `1600:0000` を1回だけ呼ぶ回帰に差し替えた。`make -C bios/basic test`、`unicorn-harness/basic/harness.py` 461 件、対象 GUI テストを通過。実ディスク起動後は `05E0h=0` / `0060:0505h=1` のままタイトル画面へ到達することを確認。

追記 2026-12-18 21:16:00 +09:00
Issue #160 の INT C4h 常駐コールバックディスパッチャをブランチ `feat/issue-160-int-c4` に実装し、PR #176 を作成した（#162/PR #175 とは分離）。`bios/basic/src/c4.c` に DI=00h..52h の実用サブセット（エラー表示、式/FAC 評価、CINT/CSNG、トークン抽出、ファイル名/番号解析、変数アドレス/ロード/ストア、実数演算・比較、OCT$/HEX$、STR$、CRT 出力、VAL、行検索、キーワード検索、1行入力など）を追加。`entry_boot.asm` に `c4_default_` を追加し、`entry.c` で IVT 00310h と既定ドライブ 152Bh=1 を設定した。常駐領域を空けるためトークナイザをコールドバンク (`F800:402Ch`)、配列参照をコールドバンク (`F800:4030h`)、基数変換/INPUT 解析/制御フロー走査をバンク2サービス (4/5/6) へ移動した。仕様は `spec/basic/int-c4.md`、テストは `bios/basic/tests/test_c4.py` を追加。`make test` 全通過（test_c4 10/10、harness 461/461、rom_test_suite 349/349）。既知の制限: 倍精度系 (05h-09h, 2Ah, 30h, 31h) と 10h/11h/14h/15h/20h/36h/43h/4Dh は未実装、00h..03h はエラー表示後に直接モードへ入らず戻る、35h/48h/4Eh/50h は部分実装。ローカルの C マシン用 `unicorn-harness/diff/libunicorn_pc98.so` が無い環境では `test_rom_break.py` 等が Python フォールバックの `Machine.close()` 不在で失敗するため、テスト時は C マシンをビルドして確認した。


追記 2026-12-18 21:21:55 +09:00
INT C4h 後の常駐 ROM 容量を追跡する Issue #177 を作成。96 KiB は banks 5-7 全体（BASIC 本体 64 KiB + BIOS/コールド 32 KiB）で、メイン `basic.bin` は 65,327/65,536 B（残り 209 B）、コールドは DOS エントリ前まで 254 B、バンク2 は固定 Kanji オフセット 0x3000 まで 639 B / その後 0x4000 まで 1,153 B の空き。bank 7 のグラフ LIO 前空きは約 1,230 B。FAR CALL で別バンクへ移す案は、呼び出し 3→5 バイト増とバンク切替コスト、`mbf32`/`mbf64` のメイン・バンク2重複（約 4.9 KiB）を整理する必要性を Issue に記載した。容量確保 PR は別途方針決定後に進める。

追記 2026-12-18T22:38:33+09:00
イコちゃんのオープニングが横に繰り返され、本編は正常とユーザー報告。旧版では正常。機種別グラフィック初期設定の調査中。現行 POST は 0500h bit0 と 054Ch bit2 を固定セット。実装変更は未着手。

追記 2026-12-18T22:40:25+09:00
MCP 127.0.0.1:9800 を読取。ゲーム実行中、本編 Analog16/400L、表示1・描画0、0500h=21h、054Ch=84h。実行・媒体は変更していない。develop af4209a の隔離コピー build/graphics-machine-config を用意。

追記 2026-12-18T22:48:27+09:00
pc98_get_gdc_state をMCPへ追加。Pitch、4領域の開始ワードと行数、PRAM、垂直繰返し、6Ah、実効クロックと上書き設定を返す。ユーザーがGUIを閉じた後にローカルコアを再ビルド。別GUIのMCP往復テスト2件成功。

追記 2026-12-18T22:49:57+09:00
ユーザー再起動後、稼働MCPで pc98_get_gdc_state を実機能確認。OPの一場面は Pitch 40、実効クロック3、PRAM開始0/400行、別場面はPitch 80、クロック3、垂直2倍。稼働GUIは操作していない。

追記 2026-12-18T22:57:46+09:00
GDC表示行幅を各PRAM領域のbit6から選ぶ修正、MCP GDC状態取得、アクセスランプ配置を develop 向けドラフトPR #179 に提出。commit 0505657。通常コア再ビルド済み。

追記 2026-12-18T22:58:45+09:00
ユーザー指摘により PR #179 を Ready for review に変更。head 0505657、GitHub は mergeable と返答。CI 状態は未確認。

追記 2026-12-18T22:59:34+09:00
PR #178 のドラフトを解除し Ready for review に変更。GitHub は mergeable と返答。

追記 2026-12-18T23:03:16+09:00
PR #178 は44bae0c、PR #179 は496423aとしてdevelopにマージ。Issue #177と#162を完了でクローズ。ローカルdevelopはaf4209aのまま既存変更あり。

追記 2026-12-18T23:08:22+09:00
マージ後develop 496423aの隔離コピーからWindows版をローカルビルド。dist-gui/pc98-gui/pc98-gui.exe、ROMとDLL同梱。--headless-smokeが終了0でHEADLESS_SMOKE_OK。

追記 2026-12-18T23:32:01+09:00
Windows版 pc98-gui.exe の BOOT 押下クラッシュ（0xC0000409 / FAST_FAIL_INVALID_SET_OF_CONTEXT）を修正。原因は PyInstaller bootloader の GUARD_CF と Unicorn 2.1.4 の Windows 用 setjmp/longjmp の非互換（unicorn#2281、pyinstaller#9352）。ビルド後処理 unicorn-harness/gui/clear_cfg_flag.py を追加し windows-gui.yml と pc98-gui.spec の手順に組み込んだ。既存 dist-gui の EXE から GUARD_CF を除去し、オフスクリーン起動50秒以上がクラッシュせず継続することを確認。既存の --headless-smoke はゲスト実行前のため本不具合を検出できない。

追記 2026-12-19 00:27:49 +09:00
GDC表示ピッチの PRAM byte3 bit6 (IM) 解釈を撤回し、クロック3 (5MHz) は PITCH をバイト単位、それ以外は2倍とする規則へ戻した (pc98_gfx.c, spec/bios/spec-18-42.md, test_gui_core_abi.py)。あわせて Windows で日本語・空白を含む FDD/HDD パスを開けるよう UTF-8→UTF-16 の pc98_fopen_utf8 をコア/CLI/GUI に導入 (pc98_core.h/.c, pc98_cli.c, back_console.py, test_gui_core_abi.py 追加テスト)。test_gui_core_abi 47件・test_gui_pe_cfg 3件通過。未コミット・PR未作成、Windows 再ビルドと実GUI確認は未実施。

追記 2026-12-19 00:42:53 +09:00
Iko とゼビウスの表示を修正・検証。表示ピッチは PRAM byte3 bit6 (IM) 単位（NP21W makegrph と同じ）に戻し、BIOS INT 18h AH=42h の 200-line 経路で 82h/84h・PITCH 40・IM=0 を必ず設定するよう修正。POST は port 9A4h の機種コードを読み、Hardware -> Machine Model（PC-9801 8色/200-line、PC-9821 16色、PC-9821 256色 PEGC）で初期値（0500h/054Ch/054Dh、PEGC 有無）を切替可能にした。実機相当オフスクリーンで PC-9821 16/256色モデルの Iko OP/メニュー正常表示、PC-9801 モデルの Xevious 200-line 正常表示を確認。test_gui_core_abi 48件、新規 GUI 機種メニューテスト、bios_harness CORE-GFX-AREA/CORE-POST-WA 通過。Windows 版再ビルド・コミット/PR は未実施。

追記 2026-12-19 00:47:00 +09:00
PC-9801 8色モデルで Xevious タイトルが縦2倍になる件を修正。ALL を 200-line 扱いにしていたため、400-line SCROLL {00 00 00 19}・PITCH 40・2.5MHz clock・08h to 68h で 200LINE flip-flop を解除する旧98仕様へ変更。タイトルは正常な 400 ライン縦横比、ゲーム画面も IM=0 + PITCH 40 で stride 80 バイトとなり正常表示を確認。メニュー表記は PC-9801 (8-color)。Iko は 16/256色モデルで問題なしとのユーザー確認済み。
追記 2026-12-19 00:55:00 +09:00
PC-98 システムビープ（PIT ch1 73h/77h + PPI port C bit3 ゲート）の合成をコアに追加し、48kHz PCM へ混合するようにした。コア ABI テストで約2kHzの矩形波とゲート開閉を確認。短いゲートパルスの取りこぼし対策は Issue #180 に残し、本 PR に含める。
追記 2026-12-19 01:05:00 +09:00
未コミット変更を branch feat/gdc-pitch-machine-model-beeper（commit a0b4e73）にまとめ、develop 向け PR #181 を作成。GDC ピッチ/AH=42h 200/400ライン、Machine Model 選択、ビープ合成、Windows UTF-8 パスと GUARD_CF 対応を含む。CI 結果は未確認。
追記 2026-12-19 01:10:14 +09:00
Issue #135 の HDD2（プライマリIDEスレーブ、ATA unit 1）を実装。コアをIDEドライブ単位の状態に分割し、64Ch bit4で選択、pc98_swap_media(4) でマウント/イジェクト。BIOSは INITIALIZE で master/slave 両方をIDENTIFYし、DISK_EQUIP bit9と05E6h/05E8h/05EAhのジオメトリを公開、AL low nibbleで unit 0/1 を SENSE/READ/WRITE/VERIFY/FORMAT に対応。GUIは --hdd2、HDD2ボタン、MCP swap drive 4 を追加。CORE-IDE-* 全件と CORE-IDE-UNIT1、GUI HDDテスト6件、コアABI 50件が通過。IPLブートとDOSからのドライブ認識は対象外。
追記 2026-12-19 01:12:00 +09:00
HDD2 実装を branch feat/issue-135-hdd2（commit d6a2590）にまとめ、develop 向け PR #182 を作成。CI 結果は未確認。
追記 2026-12-19 01:13:58 +09:00
ユーザーが実GUIで HDD2 をマウントし、DOS 6.20 の `dir d:` で HDD2 を参照できることを確認（B: は FDD2 のため対象外）。HDD2 の DOS ドライブ認識も動作。
追記 2026-12-19 01:35:00 +09:00
FDD のドライブ割当を修正。メディア未挿入の FDD1/FDD2 は接続済みとして扱う必要があるため、pc98_swap_media の FDD eject で drives_mask のビットを落とさないようにした。これにより DOS から常に A:/B: が FDD、C:/D: が HDD1/HDD2 になる（FDD が空でも HDD が A: に繰り上がらない）。FDD の unit map と eject の回帰テストを追加。
