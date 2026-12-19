# 作業メモ
更新 2026-12-14 13:06:03 +09:00

基準は develop の 05a9a37。DOS 起動の比較は同じ Back Console で実施し、ディスク上の設定候補にある EMM386.SYS の DEVICE 行だけを無効化した複製を使用。元ディスクと複製は Git に入れない。DOS 6.2 の EMM386 環境の起動成功はユーザー報告。

追記 2026-12-14 13:08:58 +09:00
EMM386 無効の起動成功は回避策として扱う。EMM386 有効での起動成功を恒久修正の完了条件とする。

追記 2026-12-14 13:11:12 +09:00
ユーザー決定により、BIOS の割り込み・サービス処理で私有スタックへの切り替えを禁止する。既存箇所は報告する。

追記 2026-12-14 13:20:55 +09:00
通常の追加ドライバ（PRINT.SYS など）は再現に不要。EMM386 有効の SYSINIT における PRN の OPEN と CLOSE を主経路とする。

追記 2026-12-14 13:29:26 +09:00
V86 の INT imm8 に対し IDT ゲートの型・DPL・存在ビットを判定し、拒否時は故障命令の IP と IDT エラーコードを伴う #GP/#NP を配信する。実機のプリンタ有無や BIOS の私有スタックとは別の修正。

追記 2026-12-14 13:40:40 +09:00
公開Issueには商品名とPCのローカルパスを載せない。キー入力・表示・HDD保存の3件は個別に扱う。

追記 2026-12-14 13:42:03 +09:00
#67 の修正は develop の 7376e5f に取り込み済み。

追記 2026-12-14 14:21:44 +09:00
IDEのBIOS書き込み対応とUnicornのイメージ永続化は別の層。書き込み確認には複製ディスクを使う。

追記 2026-12-14 14:27:59 +09:00
HDD保護ONはPIO/DMA書込をゲストにエラーとして返し、OFFはイメージに直接書く。再マウントは保護ON。元の作業ツリーの別件変更は維持。

追記 2026-12-14 14:31:05 +09:00
FDDの保護切替はドライブ別媒体管理と保存方式を伴う。D88/NFD等の形式を考慮し、保護解除後の永続化を誤認させない。

追記 2026-12-14 14:35:14 +09:00
FDDの書き込み永続化はIssue #73で管理し、Write ProtectのFDC応答とは分ける。

追記 2026-12-14 14:41:08 +09:00
HDD書き込み保護・永続化は PR #72 で develop に取り込み済み。

追記 2026-12-14 14:42:28 +09:00
#71 はユーザーによる検証成功の報告を受け完了。検証の詳細は未提示。

追記 2026-12-14 14:46:51 +09:00
GUI修飾キーはクリックで保持、再クリックで解放。BIOS 053AhのSHIFT/GRPH/KANA/CAPS/CTRLビットとボタン保持状態を色表示に使う。

追記 2026-12-14 14:52:21 +09:00
稼働中GUIは起動時のPythonコードを使うため、ローカルGUI修正を反映するには再起動が必要。ゲストの未保存状態に注意。

追記 2026-12-14 14:56:23 +09:00
XFER 35hとNFER 51hのmakeをINT 18hキューでAX=3500h/5100hとして返す。GRPH 71hはキューしない修飾キーとして053Ah bit1を追跡。XFERの実機挙動は未検証。

追記 2026-12-14 15:03:16 +09:00
ユーザー指定: ホストAltはXFER、CTRL/SHIFTは同名キーに対応。text GDC表示領域は4 PRAMスロットで指定。実装は80列16走査線の描画を対象とし、他モードは未検証。

追記 2026-12-14 15:37:49 +09:00
MCPのpc98_get_stateはGUIスレッド経由でレジスタを返す。エミュレーションが即時エラー終了するとIPは進まず、pc98_traceを有効にしても記録が空になる。CLIの `--inject-scancodes` は `pc98_inject_key` でキーボードFIFOへmake/breakを積み、BIOSの修飾キー処理を通す。build/banksのpc98bank0.binは32KBで、C8000以降は別バンク。

追記 2026-12-14 15:51:47 +09:00
WX3のフリーズは `C000:90E4`↔`90E7` の2命令ループとINT 09hの連続。DOS 6.2はINT 67hのEMSドライバ常駐でV86/PMとページングが有効（cr0=0x80000011、cr3=0x00120000）。`C000` はEMS/UMBの窓なので物理読み出しはゼロになる。MCPの線形読み出しは実効アドレス（セグメント×16＋オフセット）を渡す。

追記 2026-12-14 16:22:03 +09:00
WX3の文字欠けは表示ではなくゲストの書き込み。プロンプトの `>` はFEPがカーソル位置（0x054Aの値、セル1764のバイトオフセット0x0DC8）から2バイト手前を `mov [es:di],0x0020` で消していた。FEPの常駐コードはリニア0x100000以降（CS=FFFF）にあり、BIOSのROM窓とは別。書き込み禁止ONのエラーでWX3が再試行しハング、OFFではハングしない。

追記 2026-12-14 15:25:24 +09:00
一次資料とDOSBox-XによりCAPS=71h/bit1、GRPH=73h/bit3と判明。以前の逆の説明とGUI修正を訂正。CTRL+XFERはB500h。

追記 2026-12-14 20:21:11 +09:00
クリップボードはホスト文字列を1文字1グループ（必要ならSHIFT make/break付き）のスキャンコードへ変換し、`pc98_inject_key` で送出する。BIOSキュー件数は物理0528hを読み、16件未満の分だけ送る。コピーは `pc98_render_tvram_ascii` のASCIIのみで、漢字・全角は空白になる。全角ASCIIは半角へ畳む。貼付中にゲストが停止した場合は再開まで待つ。

追記 2026-12-14 20:22:13 +09:00
#79 の実装は PR #80。テストは `unicorn-harness/bios/test_gui_clipboard.py`。

追記 2026-12-14 20:30:12 +09:00
コピーは A0000h の文字プレーンを直接読み、`tvram_text.py` で UTF-8 化する。ANK は JIS X 0201、2セル文字は JIS X 0208 を euc_jp、9ku-11ku は `bios/font/build_font.py` と同じ ten→Unicode 対応。右半分は high byte の bit7 で判定して2セル消費する。外字 76h/77h と未対応 NEC 拡張は空白。スクリーンショットは現在の表示を QImage で 640x400 PNG に保存する。

追記 2026-12-14 20:33:25 +09:00
12ku は keisen_cp、13ku は丸数字1-20・ローマ数字I-X・KU13 の JIS/Unicode・丸囲み漢字70-74 を変換する。65/66 は全角引用符、67 は №、69 は ℡ とした。未対応の NEC/IBM 拡張行は空白のまま。

追記 2026-12-14 21:33:31 +09:00
#79/#80 は develop の 9c4ac41 にマージ済み。実装は `back_console.py` と `tvram_text.py`、テストは `test_gui_clipboard.py`。

追記 2026-12-14 21:46:11 +09:00
HDDメニューは `CreateHddDialog` と `_create_hdd_image`。HDIヘッダは 0x04=10/0x08=4096/0x0C=file size/0x10=512/0x14=17/0x18=8/0x1C=cylinders、データはシリンダ単位。MOUSE.SYS（MS$MOUSE）は 0x178800 にあり、通常のDOSデバイスヘッダ。Ghidraは x86:LE:16:Real Mode、base 0、entry 0x12/0x21。

追記 2026-12-14 21:52:06 +09:00
MOUSE.COMはDOS 6.20イメージの0x2AC400にあり、21166バイト、Microsoft 7.02。.COMはPSP+0x100にロードされるため、Ghidraはbase 0100:0000、entry 0x100。コードとデータが混在するので線形Capstone .asmは参考用。

追記 2026-12-14 22:14:59 +09:00
現行developでは `mouse`→`vz` は正常（bus mouse 8255実装済み）。VZ暴走の再現条件はPR #74以前のコア、または再ビルド前のGUIプロセス。MOUSE.COM失敗時はINT 33hを残さず、ディスク書き込みもしない。確認は `build/vz-test/dos6-doskey-nomouse.hdi` の複製。

追記 2026-12-14 22:25:52 +09:00
MCPランプは `lamps["mcp"]` と `@Slot _pulse_mcp_lamp`。HTTPスレッドは `QMetaObject.invokeMethod(..., QueuedConnection)` で発光。DOS 3.3Dインストーラ停止時、HDDはE5で満杯、CPUはIDE ROMのFORMATループから0:0064へ飛び、スタックがパス文字列で壊れていた。FORMATのPIO（256ワード/セクタ）が遅く、DMA化WIPは stash@{0}。


追記 2026-12-15 07:24:00 +09:00
Issue #48 の実装は mdl_qemu.c で INT 18h AH=01h（センス）と AH=05h（消費）を使い、CTRL+C（03h）と STOP（00h/60h）を検出して残余キューを破棄する方式。core.c では exec_line() の各文前に mdl_check_break() を呼び、STOP（0xD1）と同じく break_flag 経由で ON ERROR GOTO を迂回して Break in <line> を出力する（変数・開いているファイルは保持）。

追記 2026-12-15 07:49:00 +09:00
CONT（0x87）は cont_rec/cont_txt を保持し、core_run_from 側で FOR/GOSUB/WHILE スタックを初期化することで STOP 中のダイレクトコマンド実行後も制御構造を維持して再開できるようにした。SAVE（0xD3）は tokenizer.c のみ対応しており core.c には未実装（LOAD "COM1:" のみ実装済み）。

追記 2026-12-15 07:57:00 +09:00
ユーザー共有の N88-BASIC テープフォーマット仕様:
- BSAVE: ヘッダ(3Ah + 6B ASCII space-pad + 2の補数チェックサム), データ(3Ah + len(<=FFh) + addr BE + data + 2の補数チェックサム), 終了(3Ah + 00h + 00h)
- SAVE (中間言語): D3h x 10 + 6B名(00h pad) + プログラム本体 + 00h x 9
- SAVE ",A" (ASCII): E6h x 10 + 6B名 + テキスト + 1Ah (EOF)
- tools/dev.py build は uv sync を実行するため、pyproject.toml にない PySide6/capstone が消える点に注意。

追記 2026-12-15 08:03:00 +09:00
GUI CAPS 同期: _host_caps_state() で Windows GetKeyState(0x14) または英字入力の大小と ShiftModifier の不一致からホスト CapsLock 状態を検出し、_sync_caps_lock() で CAPS ボタンと同期、need_shift = is_upper ^ caps_on で二重反転を防止。SAVE "COM:" は core_list() の出力先を basic_putc() 経由で print_com=1 に切り替え、末尾に 0x1A を送る。

追記 2026-12-15 08:04:30 +09:00
pc98_core.c の COM1 ステータスポート 0x32 は 0x85 | (com_len ? 0x02 : 0) を返す（unicorn_pc98_c.c と一致）。これにより GUI Back Console 上でも PRINT #1 や SAVE "COM:" がハングせず Serial タブに表示される。

追記 2026-12-15 08:11:00 +09:00
BASIC エディタ: mdl_qemu.c が INS(38h)->0x12、DEL(39h)->0x7F へ変換し、BasicColdEditorEdit に insert_mode / redraw_tail / tail_clear を追加。行末 BS は既存テスト互換のため echo_triples=1 のまま維持し、行中 BS / DEL / 挿入時のみ edit_read_line がテイル再描画する。GUI は _reset_dock_tabs() で 6 パネルを単一タブバーへ配置。

追記 2026-12-15 08:55:00 +09:00
- `unicorn-harness/core/pc98_core.c`: `dmac_phase()` と `ide_exec_dma()` の `uc_mem_write()` 後に `uc_ctl_remove_cache()` を呼ぶようにした。Unicorn の `uc_mem_write` は JIT TB キャッシュを自動破棄しないため、DMA でコード領域を上書き（プログラム/オーバーレイ読込）すると古い TB が実行され続ける。

追記 2026-12-15 09:12:00 +09:00
- `unicorn-harness/core/pc98_gfx.c`: TVRAM 全角文字の右半分判定で、`bit 7` (`0x80`) が立っていない場合でも、同一行で直前セルが全角左半分かつ `(ch_lo & 0x7F, ch_hi & 0x7F)` が一致する次セルは右半分として描画するようにした（MAOIX 等の直書きアプリ対応）。

追記 2026-12-15 09:46:00 +09:00
- `bios/src/ide/ide.c`: `ide_try_dma()` は `(ide_read_msw() & 1u) || r->es >= 0xA000u` のとき BMDMA を使わず PIO にフォールバックする（EMM386 等の V86 ページング環境で EMS ページフレームや UMB への読み込みが物理アドレスずれで 0 になる問題の対策）。
- `unicorn-harness/gui/back_console.py`: `_is_right_alt()` で右 Alt (`Key_AltGr`, X11 `0xFFEA`/`0xFE03`/scan `108`, Win32 `0x00A5`/scan `0x138`) を判別し、左 Alt = `NFER (0x51)`、右 Alt = `XFER (0x35)` を送出する。

追記 2026-12-15 10:11:00 +09:00
- `pc98_core.c`: FDD 実ファイルマウント (`pc98_fdc_load_file`) はデフォルトで `write_protected = 1`。`pc98_fdc_set_write_protect(m, 0)` でメモリ差分書込 (`dirty = 1`) を許可し、`pc98_fdc_save_file(m, NULL)` で `img_offset` を基に元イメージ（D88/FDI/NFD/raw）へ書き戻す。合成テスト用 (`fdc_clear_media`) は従来互換のため `write_protected = 0`。

追記 2026-12-15 14:18:00 +09:00
`unicorn-harness/gui/create_cli.py`: `create_freedos_bootdisk` には既に `filmtn`/`vz`/`fd`/`lha` 引数があったため、`build_parser()` と `main()` に `--filmtn`/`--vz`/`--fd`/`--lha` および `--show-packages`（`show_packages()`）を配線。

追記 2026-12-15 22:54:00 +09:00
Issue #100: CPU実行と `pc98_render_frame_rgb24` を同じ専用ワーカースレッドへ移し、ワーカー側で最大60Hzのフレーム生成、GUI側で最新フレームのみ表示する方針。`_LockedCore` の RLock でMCP/デバッガ等のネイティブ呼び出しとワーカー実行を直列化する。表示はRGBフレーム＋QImage/QPixmapのまま。実測・GUI手動確認は未実施。

追記 2026-12-15 23:04:51 +09:00
YS II の起動調査: 現在の挿入構成は Program disk=FDD1、Disk A=FDD2。MCPリセット後も BIOS 画面。FDD1 操作数132、FDD2 操作数0。ディスクイメージの変更・交換はしていない。

追記 2026-12-15 23:18:00 +09:00
FDDは物理FDCコントローラー1つを共有する。媒体セクター、保護フラグ、dirty、イメージパスはドライブ別管理が必要。`fdc_t` に `media[4]` を持たせ、FDDコマンドのunitから個別媒体を選ぶ。単一媒体の既存APIはFDD1向け互換を維持。GUIはドライブ別WP/保存APIを使う。

追記 2026-12-15 23:28:20 +09:00
重いゲストCPU実行がGUIを飢餓させないよう、フレームワーカーは1フレーム区間当たりCPU実行を最大8msに制限し、10k命令ごとにロックを開放して `sleep(0)` でスケジューラーへ譲る。定期UIはコアAPIを呼ばず、ワーカーの100msスナップショットを利用。描画は60Hz目標を維持する。

追記 2026-12-15 23:37:09 +09:00
YS IIタイトル後は `CS:[266C]` が0になるのを待つ `0160:2699` ループ。物理 `03C6C` は1のまま。直近3秒でもIRQ0配信0、PIC master mask `79h` はIRQ0をマスク。FM OPNA I/Oは0回。GDC statusの別ポーリングルーチンは現PCでは実行中でない。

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
`unicorn-harness/gui/back_console.py` の `self.opna_ssg` を `(label, FmKeyboard)` のタプルに変更し、`_refresh_opna_view()` で SSG A/B/C の `midi` 音程を `keyboard.set_note(midi)` へ渡すようにした。テストは `unicorn-harness/bios/test_gui_opna.py`。

追記 2026-12-16 08:03:30 +09:00
`FmKeyboard.paintEvent()` から `C{octave}` の `drawText` を削除し、`setMinimumHeight(24)`（白鍵高さ23px＋枠）に変更した。

追記 2026-12-16 08:04:30 +09:00
`back_console.py` の `m_view` に `self.gdc_dock.toggleViewAction()` と `self.opna_dock.toggleViewAction()` を追加し、全 8 ドック（Disasm, HEX Dump, File View, Serial, Disk Explorer, Memory, GDC / Palette, FM / OPNA）が View メニューから表示切替できるようにした。

追記 2026-12-16 08:08:00 +09:00
アルカノイドウェイト解析: INT 08h (`0800:C1CD`) で `byte ptr [0xe0ba]=0`、`0800:F000` 呼び出し、PIT ch.0 モード0（`0501h >= 80h` なら `2000h`、それ以外は `2800h` で約240Hz）を再設定。`pc98_core.c` の `timer_interval()` が命令数 (`timer_cpu_hz=8000000`) 基準のため、Unicorn JIT のウェイト待機ループで実時間より数十倍速く IRQ0 が発生する。

追記 2026-12-16 08:13:00 +09:00
`pc98_core.c`: `cfg.timer_irq == 2` を単調時計ベース PIT ch.0 とし、`0x0501h` bit7（1.9968MHz / 2.4576MHz）に応じて `timer_interval_ns()` を算出、分周器書き込み時に `pit_elapsed=0`/`pit_last_ns=vsync_clock_ns()` をリセットするようにした（`timer_irq == 1` は決定論的命令数テスト互換のため維持）。`back_console.py` は既定で `timer_irq = 2` を使用。

追記 2026-12-16 08:15:00 +09:00
アルカノイドのメインウェイトは `0800:0489`–`0800:0499` のソフトウェア遅延ループ（`mov bh, al; mov bl, 1; dec bx; jne 0x495`）。`0800:C1CD` (IRQ0) はサウンドドライバ (`0800:F000`) 用であり、ゲームのフレーム待機は CPU 実行速度に直結している。

追記 2026-12-16 08:17:00 +09:00
`BackConsoleWindow` に `self.cpu_ips_limit`（既定 0 = `Unlimited`）と `&Hardware -> CPU Speed` サブメニューを追加し、`_FrameWorker.run()` で `ips_limit > 0` のときに 60Hz 1フレームあたりの実行命令数を `int(ips_limit * interval)` 以内に制限するようにした。

追記 2026-12-16 08:16:00 +09:00
ユーザーにより実 GUI での動作確認完了（SSG 鍵盤表示、View メニュー追加、PIT ch.0 実時間化、Hardware -> CPU Speed スロットリング）。

追記 2026-12-16 08:19:00 +09:00
Issue #114 / PR #115 (`feat/opna-ssg-and-realtime-pit` -> `feat/back-console-av`, `cf4a519`) を作成。PR #113 に積む形で、SSG 鍵盤・オクターブラベル省略・View メニュー・実時間 PIT ch.0・Hardware -> CPU Speed スロットリングのみを公開差分として切り出した。

追記 2026-12-16 08:23:00 +09:00
`QAudioSink.setVolume()` は上限 1.0 のため、`back_console.py` の `OpnaAudioOutput` に `gain` (`0.0`〜`4.0`、スライダー `0%`〜`400%`) と `_pcm_bytes()` の int16 飽和スケーリングを追加した。`1.0` のときは `ctypes.string_at` のままゼロオーバーヘッド。

追記 2026-12-16 08:27:00 +09:00
`pc98_opna`: `fm_gain_pct` / `ssg_gain_pct`（既定 100、範囲 0..1000）を `opna_set_mix` / `pc98_set_opna_mix` で設定し、音声合成ループで `(sample.data[0..1] * fm_pct) / 100 + (sample.data[2] * ssg_pct) / 200` を `clip()` するようにした。GUI では `Volume`（全体）、`FM`、`SSG` の 3 本のスライダー（0%〜400%）を提供。

追記 2026-12-16 08:30:00 +09:00
`opna_layout` の `spacing=2` / `margins=6` 化、単独 `SSG` ラベル行削除、`SSG A`/`SSG B`/`SSG C` ラベル化を適用。

追記 2026-12-16 08:32:00 +09:00
Issue #114 の本文修正および最新状況コメントを投稿済み（`issuecomment-7753277314`）。

追記 2026-12-16 08:46:00 +09:00
YS II には 2 種類の VSYNC 待機がある：(1) `0160:2680`/`2699`（`INT 0Ah` で `[0x266c]` を減算、エッジ駆動で 56.42Hz）、(2) `0160:07EE`/`0805`（`in al, 0xA0` で `0x24` をレベルポーリング後 `SAD1` 切替）。後者は「VSYNC=0 を待ってから VSYNC=1 を待つ」処理がないため、CPU が速すぎると `gdc_status()` の 0.886ms VSYNC パルス内に複数フレームが素通りする。

追記 2026-12-16 08:53:00 +09:00
`gdc_status()` の VSYNC=1 判定を `vsync_clock_ns() % VSYNC_FRAME_NS < VSYNC_PULSE_NS` (`20000ULL` = 20µs) に短縮した。ポーリングループ（約0.5µs間隔）では十分捕捉できつつ、描画処理（数十µs〜）後に同一パルスへ再突入しにくくなる。

追記 2026-12-16 09:08:00 +09:00
`pc98_gfx.c`: `gfx_render_rgb24()` の `layer_mode` bit 9 (`0x200`) をスキャンラインフラグとし、`repeat > 1u && (y & 1u)` の GVRAM 行描画をスキップして黒行にする。`back_console.py` は `self.scanlines_200`（既定 `False`）を `View -> 200-Line Scanlines` から切り替え、`pc98_render_frame_rgb24` と PNG スクリーンショットに反映。

追記 2026-12-16 09:13:00 +09:00
`back_console.py`: `QtOpenGLWidgets` を任意インポートし、`Pc98Screen` と `Pc98OpenGLScreen` で共通の `_paint_pc98_screen()` を使用。`self.screen_stack` (`QStackedWidget`) と `_set_opengl_mode()` で `View -> OpenGL Renderer` から動的に切り替え可能にした。

追記 2026-12-16 09:17:00 +09:00
`OpenGL Renderer` は WSLg 上で FBO/ドライバ同期により通常 `QWidget` より重いため撤去し、`Pc98Screen` 単一構成に戻した。

追記 2026-12-16 09:20:00 +09:00
`back_console.py`: `OpnaAudioOutput.gain` 既定値を `4.0` とし、`_set_opna_volume()` で `(percent / 100.0) * 4.0` を設定（UI `0%..150%`、既定 `100%`）。`FM` / `SSG` ミックススライダーも `0%..150%`（既定 `100%`）へ統一。

追記 2026-12-16 09:24:00 +09:00
`back_console.py`: `_save_ui_settings()` / `_restore_ui_settings()` を追加し、`dock_state`、`view/*`、`opna/*` を `QSettings` に永続化。既存の起動時 `heatmap_dock.raise_()` は保存状態が無い場合のみ実行するよう変更。

追記 2026-12-16 09:28:00 +09:00
`back_console.py`: `_FrameWorker.run()` を `cpu_budget < 0.008` から `time.monotonic() < next_frame`（`ips_limit > 0` のときは `frame_insns < int(ips_limit * interval)`）に変更し、`Unlimited` 時のフレーム後半休止による VSYNC ポーリング取りこぼしを防いだ。

追記 2026-12-16 09:32:00 +09:00
`back_console.py`: `_FrameWorker.run()` の `interval` を `100.0 / 5642.0`（56.42 Hz）に統一し、GDC VSYNC と GUI フレーム生成の同期ズレ（3.58 Hz ジャダー）を解消。

追記 2026-12-16 09:34:00 +09:00
ユーザーにより実 GUI での横スクロール改善（56.42 Hz 同期＋`next_frame` 連続実行）を確認完了。

追記 2026-12-16 09:36:00 +09:00
`back_console.py`: `next_frame = ((now0 // interval) + 0.5) * interval` により、`vsync_clock_ns()` の VSYNC 境界と描画サンプリング時刻を半周期ずらして位相固定した。

追記 2026-12-16 09:40:00 +09:00
`back_console.py`: `_all_docks()` を追加し、`dock/visible/{objectName}` の明示保存・復元と `on_reload_app()` での `_save_ui_settings()` 呼び出し、`ControlsToolBar` の `objectName` 設定を適用した。

追記 2026-12-16 09:44:00 +09:00
`pc98_core.c`: `gdc_status()` の VSYNC=1 判定を `vsync_clock_ns() < m->vsync_pulse_end_ns` に変更し、`vsync_advance()` で `frame != m->vsync_frame` のときに `m->vsync_pulse_end_ns = now_ns + 250000ULL`（250µs）を設定するようにした。

追記 2026-12-16 09:46:00 +09:00
ユーザーによる実 GUI 最終動作確認完了（Issue #114 / PR #115）。

追記 2026-12-16 09:42:30 +09:00
`v0.1.7` は既に `master` (`43e2552`) へリリース済みだったため、`tools/bump_version.py 0.1.8` で `0.1.8` へ更新（PR #116）し、`release/v0.1.8` に `origin/master` を `-X ours` マージしたうえで `master` 向けリリース PR #117 を作成した。

追記 2026-12-16 09:44:30 +09:00
PR #117 (`release: v0.1.8`) マージ完了。`master` の自動リリースワークフローが実行中。

追記 2026-12-16 09:47:00 +09:00
`v0.1.8` リリースに伴い Issue #114 と #100 をクローズ済み（#100 は `QOpenGLWidget` 評価後に `QWidget` 採用となった経緯をコメントに明記）。

追記 2026-12-16 11:36:00 +09:00
Issue #41 は `v0.1.8` での YM2608 OPNA 実装・ライブ再生完了をもってクローズ（オフライン WAV/MP3 エクスポートは今後の別課題扱い）。

追記 2026-12-16 11:37:00 +09:00
Issue #42（オフライン動画キャプチャ）は外部画面キャプチャソフトで代替するため `not planned` でクローズ。

追記 2026-12-16 12:48:00 +09:00
MS-DOS `IO.SYS` は `0501h` bit 3 = 0 かつ `0500h` bit 0 = 1 の場合、元の `INT 1Ah` ベクタへ `0x19` を足し、`sti; push ds; push dx; jmp far [orig_int1a + 0x19]` でチェインする。`bios_entry.asm` / `int1a.c` の `int1a_entry` は先頭 `0x19` バイト（`sti; push ds; push dx; jmp +20; nop*20`）と `+0x19` 地点の `pop dx; pop ds` で通常呼び出し・`IO.SYS` パッチ双方のスタック整合を維持する。

追記 2026-12-16 13:12:00 +09:00
`v0.1.9` として `INT 1Ah` 互換修正（Issue #122 / PR #123）を `develop` 経由で `master`（PR #125）へデプロイ済み。

追記 2026-12-16 13:16:00 +09:00
`back_console.py` の `_handle_host_key()` は `event.modifiers() & Qt.KeypadModifier` を `txt` 判定より先に見て `_QT_KEYPAD_TO_PC98`（`0x40`–`0x50`）へ変換する。NumLock ON 時のテンキー `4`/`6` がメインキーの `04h`/`06h` ではなく PC-98 テンキーの `46h`/`48h` として送られる。

追記 2026-12-16 13:18:00 +09:00
テンキー修正は Issue #126 / PR #127（`fix/gui-keypad-scancodes` → `develop`）で提出済み。

追記 2026-12-16 17:43:50 +09:00
#128 の EGC 仕様の参照先は NEC PC-9800 Technical Databook Hardware (1993) の EGC 節。

追記 2026-12-16 17:44:06 +09:00
#129 のチケット本文には 0Dh が START とあるが、PR #153 で VSYNC_MASTER として訂正済み。Text GDC の停止・再開処理は作業ツリーに存在する。

追記 2026-12-16 18:00:20 +09:00
#128 は 6Ah の 07h/06h で拡張許可を制御し、05h/04h で EGC/GRCG を選択する。#129 の GDC START は 6Bh、0Dh は VSYNC_MASTER。40 桁では 68h に 05h を書き、偶数 TVRAM セルを倍幅で表示する。

追記 2026-12-16 18:45:35 +09:00
実行中のゲームの MCP 読み取りで 4A4h=29F0h とワードごとの A6h=1/0 切替を確認。実行中の GUI は置き換え前の共有ライブラリを使用。ゲームに操作は送っていない。

追記 2026-12-16 18:48:59 +09:00
6Ah 07h/06h は 05h/04h によるモード選択のロック制御。選択済み EGC の動作とデータレジスタへの書き込みは 06h の後も継続する。

追記 2026-12-16 18:54:38 +09:00
ユーザーから EGC モードロック修正版で「ばっちりかも」との報告。

追記 2026-12-16 18:58:28 +09:00
v0.1.12 のバージョン同期を PR #155 で適用。

追記 2026-12-16 19:03:00 +09:00
v0.1.12 は master の e735d2c。ROM ZIP の公開と関連 Issue のクローズを GitHub で確認した。


追記 2026-12-16 19:34:00 +09:00
`pc98_opna.cpp` に `Pcm86`（32 KiB FIFO、`A460h`–`A46Ch`、8/16bit 符号付きビッグエンディアン、ステレオ/L/R パン、8 段階サンプリングレート、`-1.5dB` 音量減衰、`opna_irq()` による IRQ12 共有）を追加し、`pc98_core.c` の `A460h`–`A46Ch` 偶数ポートから `opna_pcm86_read`/`opna_pcm86_write` + `opna_sync_irq` へ接続。


追記 2026-12-16 19:40:00 +09:00
`pc98_core.c` の `gdc_status()` が VSYNC（`0x20`）のみで HSYNC（`0x40`）を返していなかったため、Text/Gfx GDC (`60h`/`A0h`) の bit 6 で水平帰線タイミングを取るソフトが永久待ちになっていた。`gdc_vsync` 有効時は `vsync_clock_ns() % 40274ULL < 8000ULL` で `0x40` を返すよう修正。


追記 2026-12-16 19:47:00 +09:00
`pc98_gfx.c` の Graphic GDC（`A2h`）は `0Ch`/`0Eh`/`00h`/`01h` で非表示、`0Dh`（`BCTRL` display enable）・`0Fh`（`SYNC` DE=1）・`6Bh`（`START`）で表示有効とする（Text GDC `62h` の `0Dh` 無視は維持）。


追記 2026-12-16 20:06:00 +09:00
PC-98 EGC の `4A4h` 8bit ROP テーブルは `bit 2 = src (F0h)`, `bit 1 = dst (CCh)`, `bit 0 = pat (AAh)`。これにより `0xC0` = `src & dst`、`0xFC` = `src | dst`、`0xAC` = `(src & dst) | (~src & pat)`、`0x3C` = `src ^ dst` となる。


追記 2026-12-16 20:10:00 +09:00
`opna_sync_irq()` は `0 → 1` エッジだけでなく、`opna_slave_isr == 0 && opna_master_isr == 0 && !(pic[1].mask & 0x10)` の状態で `opna_irq` ラインが `1` なら `opna_irq_pending = 1` を再設定する。


追記 2026-12-16 20:18:00 +09:00
`timer_advance()` では `vsync_advance()`（IRQ2）および `opna_advance_machine()`（IRQ12）を `try_irq0()`（IRQ0）より先に実行し、高頻度 PIT ch.0 + EMM386 V86 リフレクション下で VSYNC / OPNA 割り込みが飢餓するのを防ぐ。

追記 2026-12-16 20:19:00 +09:00
EMM386 V86 モード下で高頻度 PIT Ch0（1ms 級タイマ）使用時、チャンク境界が `IF=0` になりやすい。`try_irq0()`/`try_irq1()` だけが最大 512 命令ステップして `IF=1` を待っていたため、`vsync_advance()` と `opna_advance_machine()` が `IF=0` でスキップされ続け、VSYNC 待ちやサウンドドライバの計測待ち（INT 60h）が進行しないことがあった。`wait_for_if()` により VSYNC/OPNA も同様に `IF=1` までステップ待機するよう統一。

追記 2026-12-16 20:30:00 +09:00
EMM386 V86 モードから `vsync_advance()`（`INT 0Ah`）や `opna_advance_machine()`（`INT 14h`）で Ring 0 PM へ遷移する際、`cb_intr()` が `m->pm_ss_fixup = 1` を立てた直後に `apply_pm_ss_fixup()` を呼ばずに `try_irq0()` の `wait_for_if()` が `uc_emu_start()` を実行していたため、PM の `SS` キャッシュが V86 のまま命令が走りスタック/低位メモリを破壊していた。`deliver_hw_irq()` で全 HW IRQ 経路に `apply_pm_ss_fixup()` を統一。

追記 2026-12-16 20:33:30 +09:00
今回の実アプリ検証で判明した根本修正まとめ：(1) GDC HSYNC bit6（`0x40`）と Graphic GDC `A2h`/`0Dh`（`BCTRL`）、(2) EGC 8bit ROP の `dst`/`pat` 順と `opna_sync_irq()` レベル再アサート、(3) `timer_advance()` の VSYNC/OPNA 優先順＋`wait_for_if()`＋`deliver_hw_irq()` による全 HW IRQ 後の `pm_ss_fixup` 適用。

追記 2026-12-16 20:41:30 +09:00
N88-DISK-BASIC 直接起動ソフトでは、ROM 側 BASIC (`bios/basic`) が `INT C6h` / `INT B4h` で常駐拡張を呼び、常駐側（`1200:006E`）は逆に `INT C4h`（`DI = 0, 1, 2, ...`）で ROM 側 BASIC のファイル名解析・式評価・`RUN` 等をコールバックする。

追記 2026-12-16 23:07:24 +09:00
v0.1.14 のリリースブランチには master の履歴を通常マージ。ツリーが develop と一致すること、およびバージョン表記の整合を確認。

追記 2026-12-16 23:10:12 +09:00
マージ後の origin/master と origin/develop のツリーが一致。GitHub は #166 のコミット本文の Closes #165 を master への取り込み時に処理した。

追記 2026-12-16 23:12:40 +09:00
公開アセット pc98-clean-bios-v0.1.14.zip（492242 bytes）をダウンロードし、unzip -t に成功。

追記 2026-12-17 08:06:29 +09:00
ゼビウス D88 には各バイト左1ビット回転で読める BASIC 行レコードが複数存在。意図した保存形式か異常か未確定。元イメージを保持。

追記 2026-12-17 08:10:57 +09:00
ゼビウス修正版は元D88を変更せず build 配下に別名保存。BASIC候補3箇所のみ復号した試作で、動作確認は未実施。

追記 2026-12-17 08:18:51 +0900
DISK BASIC 常駐登録表の+02には実ディスクでFFFFが存在。プロジェクトは0000/FFFFを受理する試行を実装。実機ROMでの受理は未検証。

追記 2026-12-17 08:28:09 +0900
ユーザー提供の本家ROMは仕様測定のみ、リポジトリに含めない。元ゼビウスD88はNP21W＋本家ROMで起動成功とユーザーが確認。以前の「修正版」は未検証かつ不要の可能性が高く使わない。

追記 2026-12-17 08:32:47 +0900
本家ROMは参照動作の測定のみ、コード転写はしない。IPLはBIOS INT 1Bhでセクタアクセスし、ディスク常駐DISK BASICがファイルアクセスを提供、ROM BASICが連携する。

追記 2026-12-17 08:34:27 +0900
元D88を利用し User identifier? に空Enterしてタイトル起動が目標。通常GUIのdist/romsは更新していない。ROM BASIC のファイル連携と BIOS の INT 1Bh セクター操作を区別する。

追記 2026-12-17 08:36:47 +0900
本家ROMとの差分観測: ON STOP GOSUB と STOP ON は割り込み未発生の例で後続行が実行される。現行BASICはそれぞれ構文エラーとBreakになる。STOPイベントが発生した場合の詳細は未測定。

追記 2026-12-17 08:43:16 +0900
STOPキーのイベントはON STOP GOSUBで登録した行／ラベルへ分岐し、RETURNで復帰する実装。STOP STOPはキーイベントを保留し、STOP ONで処理する。詳細な本家互換性・入れ子は未検証。CTRL+Cは従来どおり中断。

追記 2026-12-17 08:48:27 +0900
ゼビウス候補の CALL SUB / SUB=&H800 / DEF SEG=&H1700 に合わせ、引数なしCALLはDEF SEGをセグメント、変数値をオフセットとしてIRETで復帰。引数付きレジスタ・スタックABIは未確定。

追記 2026-12-17 08:54:00 +0900
ユーザー指定: 本家ROMの動作比較は可、コードをそのまま使わない。ユーザー提供AI OverviewのDEF CALL/RETF/BP+6は本家測定で支持されなかった。引数なし・整数引数のCALLはIRET、整数引数ポインタ表はDS:BXで逆順。

追記 2026-12-17 09:01:15 +0900
USRは本家ROM外部観測で整数/単精度の引数と結果を0060:141Aに置き型を0060:1414に置く。レジスタや他型の詳細は未確定。本家ROMコードは転写禁止。

追記 2026-12-17 14:12:46 +0900
元D88のORGはディレクトリ上のクラスタ48hに存在しトラック72の先頭に対応。ペイロード左1ビット回転でBASIC行になるが、回転形式の全般仕様・終端解釈は未確定。

追記 2026-12-17 14:47:13 +0900
限定C6ロードは独自合成サービスと元D88複製で試験。複製で著作権とNOW LOADINGを表示したがタイトル未確認。AREAEND1ロード領域が自作BASICのBSSと重なり、実行状態破損の疑いがある。原本と複製のSHA256は一致。

追記 2026-12-17 14:52:00 +0900
MCPのメモリ観測で物理5000hにAREAEND1のデータが書かれたことを確認。BSSとの重複は実際に発生しているが、それだけが停止原因かは未確定。全BASIC回帰は452/452、ROM経由344/344と単体群が成功。

追記 2026-12-17 14:51 +0900
ユーザーは自作ROM BASICの保護モード動作も選択肢として提案。386以降を前提とするページング／仮想8086の案をIssue #172に記録。実現性と対象CPUは未確定。純正ROMコードの転写は禁止。

追記 2026-12-17 14:55 +0900
今回のフィジビリティ検討はユーザー指定で実モード再配置のみ。製品ROMのBSSは物理2D88h〜7C1Bh（以前の記載を訂正）。CLEAR引数による領域設定は現行未実装。Issue #172に再配置案と制約を記録。

追記 2026-12-17 20:30 +0900
純正ROMスタブでCLEAR ,&H1700によりFRE(0)/FRE(3)が13055/13312になったが一般仕様は未確定。合成ディスクでは8192バイトの5000hロード後、BASICがPRINT 42に成功しても59バイトが変化。専用回帰は意図した失敗を再現、修正は未実施。

追記 2026-12-17 20:59 +0900
ユーザーは実モードの内部データセグメント移動を提案。固定アドレスは公開WA・内部データ・スタック等の意図に沿って実装する。アプリが指定するロード先は維持する。

追記 2026-12-17 21:04:50 +09:00
BASIC 内部領域と公開 0060h ワーク領域の分離を優先。小モデルの near ポインタ互換のため内部 DS と SS は同じにする必要がある。

追記 2026-12-17 21:34:29 +09:00
実ディスク初期化C6は公開0060hスタックで進行する。内部DS/SSは640KBで8000h、128KBは旧配置。純正ROMは外部動作比較のみ。画面モード・ページとテキスト幅は純正比較が必要。

追記 2026-12-17 21:52:35 +09:00
ゲーム描画の一時画面でロゴが正常に存在し、後続バイナリロードがグラフィック上部を破壊する。SCREEN 0,0,0,0は測定した純正ROMでA6=00/A2=0D。CALLのDS/SSは0060h。これらは限定条件の外部観測。

追記 2026-12-18 05:21:32 +09:00
現在の配置案: 256KB以上ではプログラムセグメント+1000hを内部DS/SSに使用。従来配列ヒープは+2000h以降で、固定の変数・文字列データは内部BSSにある。128KBでは従来配置。予約範囲を直接使う機械語や再入の互換性は未検証。

追記 2026-12-18 11:28:50 +09:00
GDCブランチを801b683へ統合。純正ROM比較は外部動作のみ。INT 98h は既定コンソールにおける文字消去と復帰のみ観測し実装、一般のCONSOLE条件は未確定。

追記 2026-12-18 11:30:16 +09:00
GDC取り込み後も既存ディスクのタイトルVRAM破損は残る。単なるGDC未実装の一括取り込みだけでは解決しない。

追記 2026-12-18 11:43:02 +09:00
ディスクからVRAMへ読む動作は保持し、表示ページとGDC表示アドレスを本家と比較する。

追記 2026-12-18 12:08:52 +09:00
通常の400ラインCRTの識別状態と、CPUアクセスページ選択は別の層。純正ROMはNP21Wの周辺装置状態から観測。

追記 2026-12-18T12:16:54+09:00
400ラインCRTとしてPOST状態を公開し、ディスク自体がOUTでアクセスページを切り替える。GSCREENモード3は既存400ラインBIOS処理を使用。CONSOLEの案内表示と入力中のカーソル表示を個別制御。

追記 2026-12-18T12:18:28+09:00
最終ROMのタイトルでカーソル非表示を確認。既存のローカル引継ぎ文書とディスク素材は公開対象外。

追記 2026-12-18T12:21:13+09:00
通常のGUIのROM読み込み先はdist/roms。dist/banksのビルド結果でのみ検証すると既定起動との差を見落とす。

追記 2026-12-18T12:23:16+09:00
A1000h以降のテキストVRAMはアプリがデータ保存に使う。FDD BIOSの既存保留作業領域と私有スタックを空き領域と扱えない。

追記 2026-12-18T12:26:05+09:00
表示に使われない文字VRAMもゲストが利用する。FDDの保留ブロックと既存私有スタックが同領域を共有していた。

追記 2026-12-18T12:33:19+09:00
DOS IPLの浅いスタックや重複転送は別の互換経路。今回はBASIC公開スタック0060h/F400h以上に限定し、別のBIOS私有スタックを追加していない。

追記 2026-12-18 12:35:26 +09:00
BASIC公開スタックを使うFDD経路の修正は db3b523 に記録。

追記 2026-12-18 18:28:00 +09:00
共有 BIOS スタックは `SS:SP = 0A1C0:0400`（物理 `A1C00h-A1FFFh`、1 KiB）。FD/IDE/SASI は未共有時のみ切替、INT 1Fh は `SS=0A1C0h` なら現在の SP を維持して同じフレーム処理を共有する。INT 1Fh の GDTR スロットは `0A1C0:0000` のまま。IDE PRD は `0A180:0000`（物理 `A1800h`）へ移動し、共有スタック・FD バウンス/ガード領域と分離した。

追記 2026-12-18 20:02:00 +0900
`0060:0505h` は N88-BASIC の SRV 種別で、FD ブートセクタが 1（N88-BASIC(86)）を書く。INS 状態の公開や 1600 ハンドオーバーの判定には使わない。`1600:0000` は常駐 DISK-BASIC が `0000:0500h` bit 4 を検査して far call する。Back Console の INS ランプはプロジェクト定義の `0000:05E0h` を読む。

追記 2026-12-18 21:16:00 +09:00
INT C4h は `DS=SS=0060h`, `DI=コマンド` で呼び、`c4_default_` が呼び出し元レジスタをスタックに保存してフレーム先頭 SP を `0060:1790h` に記録、内部セグメント (`0060h`/`2000h`/`2600h`) の `SP=A000h` に切り替えて `basic_c4_dispatch` を呼ぶ。FAC は `1414h` 型 / `1415h` 符号 / `1416h..141Dh` 値、FAC1 は `141Eh..`。単精度は `141Ah..141Dh`、整数は `141Ah..141Bh`、文字列は `141Ah..141Dh` に 4 バイトディスクリプタ (`[len, reloc, off_lo, off_hi]`; reloc=0 はプログラムセグメント、非0は 0060h) への far ポインタを持つ。C4 の作業用スクラッチは `0060:1600h` 一時文字列、`0060:1700h` ディスクリプタ。トークナイザは `F800:402Ch` のコールドゲート、配列参照は `F800:4030h`、基数変換/INPUT解析/制御フロー走査はバンク2サービス 4/5/6。現状の未実装は倍精度系 (05h-09h, 2Ah, 30h, 31h) と 10h/11h/14h/15h/20h/36h/43h/4Dh、部分実装は 35h/48h/4Eh/50h。00h..03h はエラー表示後に直接モードへ入らず戻る。テストは `bios/basic/tests/test_c4.py` が `run_cold` の `patches` で 1200:0100 の合成 INT C6h ハンドラから INT C4h を呼び、`0060:1800h` 以降へレジスタ/FAC/作業領域を保存して検証する。


追記 2026-12-18 21:21:55 +09:00
ROM 容量の現状: `basic.bin` 65,327/65,536 B、`basic_harness.bin` 64,581/65,536 B、`basic_cold_head.bin` 8,224 B（`basic_cold.bin` 8,498 B）、バンク2 numeric 11,649 B（0x2D81 まで）・kanji 2,943 B（0x3000-0x3B7F）。96 KiB は banks 5-7 全体であり BASIC の自由領域ではない。bank 7 は BIOS/cold (`0x4000..0x65FF` が cold 上限)、graph-LIO `0x6600`、FD `0x7500`、INT1F `0x7700`、POST `0x7A00`、reset `0x7FF0` を共有する。FAR CALL でメインを減らす場合は bank2 の 0x4000 制限と near/far call のサイズ差、hot path のバンク切替コストに注意。詳細は Issue #177。

追記 2026-12-18T22:38:33+09:00
VM0/2/4 の16色はオプション。ユーザーは8色・16色・256色の機種構成と起動時フラグの整合を希望。機種の搭載機能と現在の表示モードを区別する。

追記 2026-12-18T22:40:25+09:00
ユーザーは8/16/256色の機能構成に応じた正しいBIOS起動フラグの実装を指示。VM0/2/4の16色はオプション。

追記 2026-12-18T22:48:27+09:00
GDC状態は実行中の単一スナップショットとしてコアロック内で取得。実効クロックAPIがない旧ライブラリでは clock_effective と clock_override は null。

追記 2026-12-18T22:49:57+09:00
現行の gdc_row_stride はクロック3ならPitchをバイト数扱い、それ以外はPitchの2倍。Pitch 40かつクロック3なら40バイト/行になる。

追記 2026-12-18T22:57:46+09:00
GDC表示走査のPitch単位は各領域PRAM byte3 bit6で切替。0はワード、1はバイト（偶数化）。描画コマンドの既存Pitch経路は別。

追記 2026-12-18T22:58:45+09:00
PR #179 はドラフト解除済み。

追記 2026-12-18T22:59:34+09:00
MBF集約 PR #178 は Ready for review。

追記 2026-12-18T23:03:16+09:00
#162は0505hの誤認をPR #175で訂正し、正しいC6経由ハンドオーバーを検証済み。#177はPR #178で完了。

追記 2026-12-18T23:08:22+09:00
Windows版はPython 3.12の専用環境 build/windows-build-py312、MSYS2 MinGW64 GCC、WSL Open Watcomで生成。ROMはマージ後ソースから別ビルド、生成済みフォントを同梱。

追記 2026-12-18T23:32:01+09:00
Windows の PyInstaller 実行ファイルは /GUARD:CF 付き bootloader を使うため、Unicorn 2.1.4 の longjmp が __except_validate_jump_buffer で FAST_FAIL_INVALID_SET_OF_CONTEXT (0xC0000409) を起こす。python.exe 直接実行では再現しない。回避は作成後 EXE の DllCharacteristics から 0x4000 を消す。

追記 2026-12-19 00:27:49 +09:00
GDC 表示ピッチは PRAM 領域 byte3 bit6 (IM) ではなくクロックで決まる。クロック値3 (5MHz) では PITCH 1単位=1バイト（偶数化）、それ以外は2バイト。IM は混合モードのイメージ領域選択用でピッチには使わない。Windows の fopen は ANSI コードページ解釈のため、Python から渡す UTF-8 パスは pc98_fopen_utf8 (_wfopen) で開く。

追記 2026-12-19 00:42:53 +09:00
GDC 表示行ストライドは各 PRAM 領域の byte3 bit6=1 なら PITCH バイト、0 なら PITCH*2 バイト（NP21W makegrph の `remain & (1<<14)` と同じ）。BIOS AH=42h は 400-line 時 clock 83h/85h・PITCH 80・byte3 bit6=1、200-line 時 clock 82h/84h・PITCH 40・byte3 bit6=0 を組で設定する必要がある。機種コードは emulator 設定ポート 9A4h（A0h=PC-9801 8色/200-line、A1h=16色、A2h=256色 PEGC）で POST に渡し、Hardware -> Machine Model から選択・QSettings 保存。PC-9801 モデルは PRXDUPD bit5=0 で AH=42h ALL も 200-line 経路になる。

追記 2026-12-19 00:47:00 +09:00
PC-9801 (8色) モデルは GDC 2.5MHz のため ALL でも PITCH 40（word 単位、IM=0）を使う。PRAM は 400 ライン {00 00 00 19} を書き、68h 08h で 200LINE flip-flop を解除して縦2倍を防ぐ。16色/256色モデルは 5MHz/PITCH 80/IM=1 の 400 ライン経路。Iko は 16/256色で正常、Xevious は 8色モデルでタイトル・プレイ画面とも正常。
追記 2026-12-19 00:55:00 +09:00
ビープ音は PIT ch1 (73h/77h channel=1) の周波数（base_clock/divisor、ITF は 1229 で約2kHz）を PPI port C bit3 が 0 の間だけ出力する。pc98_read_opna_pcm が OPNA PCM に矩形波を加算し、OPNA 無効時もビープのみ出力する。短いゲートパルスの取りこぼし対策は Issue #180。
追記 2026-12-19 01:05:00 +09:00
PR #181 のブランチは feat/gdc-pitch-machine-model-beeper、base は develop (496423a)。CI 名は Build, Test, and Release。
追記 2026-12-19 01:10:14 +09:00
HDD2はプライマリIDEチャネルのスレーブ（ATA unit 1）。64Ch bit4=1、LBAは0xF0、CHSは0xB0。BIOSのunit選択はAL low nibble、DISK_EQUIP bit9、ジオメトリキャッシュは05E6h/05E8h/05EAh。コアは ide_drive_t drive[2] を保持し、pc98_swap_media の drive 4 がスレーブ。
追記 2026-12-19 01:12:00 +09:00
PR #182 は HDD2（プライマリIDEスレーブ）実装。base は develop 585d793。
追記 2026-12-19 01:13:58 +09:00
PC-98 DOS のドライブ割当は接続構成で変わる。FDDなしでHDD1から起動すると HDD1=A: / HDD2=B:（DOS 6.20で確認）。FDD1/FDD2を装着するとFDDがA:/B:、HDD1/HDD2がC:/D:。HDD2の確認は構成に合わせて `dir b:` または `dir d:`。
追記 2026-12-19 01:35:00 +09:00
pc98_swap_media の FDD 1/2 で eject しても fdc.drives_mask をクリアしない（attached は media と独立）。GUI は fd_drives_mask=0x3。FDD が空でも DISK_EQUIP の bit0/bit1 が立ち、DOS のドライブは FDD=A/B、HDD=C/D になる。
