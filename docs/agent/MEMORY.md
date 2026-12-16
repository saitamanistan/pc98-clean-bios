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

追記 2026-12-16 21:00:00 +09:00
`INT C6h DI=0x03`（`CLOSE`）は `AL` にドライブ番号（1始まり、`WA8(0x152b)`）を要求する（`1200:0943` が `mov ah, 1; int 0xb0` するため `AL=0` だと `1000:04B4` がアンダーフローして `INT B1h` へ飛ぶ）。また `cold_handover` テストは `0060:0202` が空の場合に `resident_execute()`（`DI=0`）を呼ぶ既存契約があるため、自動起動文字列が空でない場合のみ `basic_repl_line()` を実行する形に両立させた。

追記 2026-12-16 21:12:00 +09:00
`1FE0:003E` が `E800:0002`（`_start0_` 末尾の `NOP` → `_start3_` `direct_go`）へ直接ジャンプするケースでは、`0060:0505 = 1` と `1600:0000` 機械語ローダ、および ROM 固定エントリのジャンプベクタ互換性が必要になる。
