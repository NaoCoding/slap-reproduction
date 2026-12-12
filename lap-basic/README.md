# LAP 基礎量測（SLAP 論文 Section 4.1–4.2）

這個資料夾是 4.1、4.2 的實驗程式，還有 LAP 跟 prefetcher 的對照實驗，大家可以在自己的 Mac 上用同一套跑。

程式改自官方 artifact 的 `slap/raw-loop.c`（https://github.com/slap-flop/slap-artifacts）。
官方版本要先換掉 macOS 的 kernel 才能讀 CPU 週期和指定 CPU 核心，我們的電腦不能這樣改，所以改成不用動系統的版本。

## 測什麼

一個迴圈裡的每次讀取都要等上一次讀完才知道下一個位址（read-after-write 相依），正常情況下沒辦法加速。
先跑一次「dry run」把所有位址放進快取，再量第二次的時間，這樣加速就不會是 prefetcher 造成的。

| 實驗 | 位址 | 讀到的值 | 對應論文 |
| --- | --- | --- | --- |
| Random | 隨機 | 隨機 | 4.1、4.2 |
| Striding | 固定步幅 32 bytes | 固定步幅 | 4.1 |
| SA+RV | 固定步幅 32 bytes | 隨機 | 4.2 |

- Striding 比 Random 快：CPU 有對讀取做資料推測（4.1）。
- SA+RV 也比 Random 快：推測的是「位址」不是「值」，也就是 LAP（4.2）。

每個實驗的迴圈次數從 10 跑到 1000（每次加 10），每個次數量 100 次取中位數，P 核和 E 核各跑一次，跟論文一樣。

## 需要的東西

- Apple Silicon 的 Mac（論文說 M2 以後才有 LAP）
- Xcode 指令列工具（要有 `clang`），沒有的話先跑 `xcode-select --install`
- 畫圖要 Python 和 matplotlib（可以在別台電腦畫）

## 檔案

| 檔案 | 用途 |
| --- | --- |
| lap_basic.c | 4.1、4.2 的三個實驗 |
| lap_mem.c | 對照用：一條隨機走遍整個陣列的鏈，量真正的記憶體延遲 |
| run.sh | 編譯 lap_basic，P 核、E 核各跑 10～1000 次 |
| run_layout.sh | 把程式往後移 0～63 個指令，各跑一次（看程式位置的影響） |
| run_size.sh | 陣列從 32 KB 加大到 32 MB（LAP 跟 prefetcher 的對照） |
| plot.py | 畫 run.sh 的結果 |
| analyze_layout.py | 整理 run_layout.sh 的結果 |
| tools/replay_random.c | 用亂數種子重建某一次的 Random 陣列，看鏈走到哪裡 |
| wasm/ | 論文 Table 1 的方法：WebAssembly 版，在瀏覽器跑（Windows 也可以） |

## 跑法

先關掉其他 App、接上電源，然後在這個資料夾裡跑：

```sh
sh run.sh
```

- 沒有 sudo：用系統時鐘計時（一格約 41.7 ns）。
- `sudo sh run.sh`：改用 macOS 的 kperf 數 CPU 週期，跟論文一樣。我們的 M4 沒有用 sudo，P 核時脈一直固定在 4.41 GHz，所以用時鐘就夠了。
- 跑完大約幾秒，結果放在 `results/<日期-時間>_pad0/`。
- `PAD=40 sh run.sh`：程式前面多放 40 個 nop 再跑（原因看下面「要注意的事」）。

直接執行程式可以改參數：

```sh
./lap_basic -n 1000 -x 3000 -s 2000 -r 100 -f paper P
```

`-n` 最少次數、`-x` 最多次數、`-s` 每次加多少、`-r` 重複幾次取中位數、`-f paper` 讓 SA+RV 的值用「S 的倍數」（論文文字的寫法；預設是官方程式的寫法），最後是 `P` 或 `E`。

其他實驗：

```sh
sh run_layout.sh                              # 約 3 分鐘
python analyze_layout.py results/layout_<日期>
sh run_size.sh                                # 約 15 分鐘
```

換別台 Mac 跑的話，變快的 PAD 可能跟我們的 M4 不一樣，建議先跑 run_layout.sh，用 analyze_layout.py 看哪幾個 PAD 的 Striding、SA+RV 會變快，再用 `PAD=<那個數字> sh run.sh` 跑完整的 10～1000 次。

WebAssembly 版：在 `wasm/` 裡跑 `python3 server.py`，用瀏覽器開 http://127.0.0.1:8765/ ，頁面會自己重跑 5 次，結果存在 `results/`。`lap.wasm` 是 `python gen_wasm.py` 產生的，不用裝編譯器。

Windows 只能跑 WebAssembly 版，上面的 C 程式用到 macOS 才有的功能（mach_absolute_time、QoS、kperf、sysctl、otool），在 Windows 編不起來。Windows 上用 Chrome 或 Edge 開上面的網址就可以，或是裝 Node.js 後在 `wasm/` 裡跑 `node test_node.js`，結果會直接印在畫面上。論文只測了 Apple 的 CPU，Intel、AMD 的結果可以拿來跟 Mac 比較。

## 我們在 M4 上的結果（Mac mini，macOS 26.2）

| 實驗 | 結果 |
| --- | --- |
| 4.1（PAD=0） | P 核 Striding 從 120 次開始變快，1000 次時 417 ns，Random 2042 ns（約 4.9 倍）；E 核沒有差別 |
| 4.2（PAD=40） | P 核 SA+RV 1000 次時 833 ns，Random 2042 ns（約 2.5 倍）；E 核 SA+RV 一直比較慢 |
| 程式位置（64 種，1000、3000 次） | Striding 只在 0、16、32、48 個 nop 變快；SA+RV 只在 38～45 變快；沒有一個是兩種都變快；E 核全部沒有 |
| 陣列大小（每一圈的時間） | E 核 Striding 從 32 KB 到 32 MB 都在 8.4～8.5 ns，跟 L1 裡的隨機一樣（真隨機到 32 MB 是 429 ns）；P 核 Striding 32 KB 時 0.4 ns、1 MB 時 2.0 ns、32 MB 時 1.3 ns，L1 裡的隨機是 2.0 ns |
| Safari（WebAssembly） | 小陣列重複 1000 萬次：Random 13 ms、Striding 2 ms、SA+RV 13 ms（5 次的中位數）。Striding 變快、SA+RV 沒有，所以只看得到資料推測，還不能確定是 LAP |

## 要注意的事

1. **程式的位置會影響結果。** 同一份程式只要前面多幾個指令，迴圈的位址就變了，結果可能從「Striding 跟 Random 一樣」變成「快 5 倍」。Striding 和 SA+RV 變快的位置也不一樣，所以 4.1 和 4.2 的資料是用不同的 PAD。重跑同一個執行檔結果完全一樣，所以不是雜訊。跟別人比的時候要用同一個執行檔，並記下是哪一個（run.sh 會把 `otool` 反組譯存成 otool.txt）。我們一開始兩次編譯結果不同的資料在 `results/*_build1`、`*_build2` 和 `repeat_check/`。
2. **E 核的時脈會跳。** 用 BACKGROUND 跑時 E 核大多在 1.08 GHz，但偶爾會在執行中升到 1.4～2 GHz，時間就會變短。info 檔裡的 ghz_start、ghz_end 可以看出來；run_size.sh 每個大小跑 3 次再取中位數就是為了這個。
3. **Random 的鏈有時會繞進很短的迴圈。** Random 是隨便填 index，照著讀下去很快就會回到讀過的格子，所以陣列再大，實際只會碰到幾千格。如果剛好碰到 `ptr[x] == x`，之後就一直讀同一格，位址固定，已經不算隨機（LAP 也可能猜得到）。我們的 PAD=40 資料在 110 次時就是這樣，那一點比較快；270 次也碰到了但沒有變快，原因還不確定。可以用 tools/replay_random.c 驗證。要量真正的記憶體延遲要用 lap_mem。

## 結果檔案

| 檔案 | 內容 |
| --- | --- |
| machine.txt | 機型、晶片、核心數、快取大小、macOS 和 clang 版本、PAD |
| P.csv、E.csv | 每一次量測：core, iters, experiment, rep, value |
| P_info.txt、E_info.txt | 計時方式、單位、計時本身的成本、量到的時脈（P 核 4 GHz 以上，E 核比較低，可以確認真的跑在那種核心上）、亂數種子 |
| otool.txt | 執行檔的反組譯，可以查每個迴圈的位址 |

## 畫圖

```sh
python plot.py results/<日期-時間>
```

會產生 `fig_4_1.png`（P 核和 E 核的 Striding 跟 Random）和 `fig_4_2.png`（P 核的 SA+RV 跟 Random），格式照論文的 Figure 3 和 Figure 5，時間一律用 ns。

## 跟官方程式不一樣的地方

- 讀週期：官方直接讀 PMC 暫存器（要換 kernel），這裡用 kperf（要 sudo）或系統時鐘。我們在借來的電腦上沒有用 sudo，所以上面的結果都是系統時鐘量的（單位 ns，一格約 41.7 ns）。
- 選核心：官方用開發版核心的 sysctl 綁在 5 號核心，這裡用 `pthread_set_qos_class_self_np`（論文 4.1 寫的方法），P 核用 USER_INTERACTIVE，E 核用 BACKGROUND。
- 迴圈加了 `clang loop unroll(disable)`，不讓編譯器展開迴圈，每個實驗只有一個讀陣列的指令。`dep` 是 volatile，所以每一圈還會從 stack 讀一次、寫回一次。
- 官方 Random 的亂數最大值會超出陣列一格，這裡改成不會超出。
- 一次執行跑完全部迴圈次數，不用每個次數重開一次程式。
- 官方的 SA+RV 填 [S, 陣列大小] 的亂數，論文文字寫「S 的非零倍數」，這裡兩種都可以跑（`-f`），我們試過結果一樣。

這些程式不會改系統設定，也不用關 SIP，只會讀寫自己配置的陣列。
