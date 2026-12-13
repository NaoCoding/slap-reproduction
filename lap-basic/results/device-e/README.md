# Device E：lap-basic 結果（device C 那台 M5，接電源）

這不是另一台電腦。這是和 [device C](../device-c/README.md) 同一台 M5，接上電源後重跑同樣的實驗，當作「有沒有插電」的對照組。

| 項目 | 值 |
| --- | --- |
| 實體裝置 | 和 device C 同一台（Mac17,2，Apple M5，P 核 4 顆、E 核 6 顆） |
| 系統 | macOS 26.5.1（25F80） |
| 編譯器 | Apple clang 21.0.0（clang-2100.1.1.101） |
| 計時 | mach_absolute_time，沒有 sudo，一格約 41.7 ns |
| 電源 | AC 電源（電池 84%，充電中）；device C 是電池供電 |
| 時脈（量到的） | P 核 4.57～4.60 GHz；E 核 1.12～1.85 GHz |
| 量測日期 | 2026-12-13（UTC） |
| 來源 | 實測（measured），不是合成資料 |

## 資料夾

| 資料夾 | 內容 |
| --- | --- |
| `20261213-132123_pad0/` | `run.py basic`，PAD=0 |
| `20261213-132933_pad40/` | `run.py basic --pad 40`（在 layout、size、WebAssembly 之後才跑，因為第一次的指令打錯了） |
| `layout_20261213-132126/` | `run.py layout`，PAD 0～63 |
| `size_20261213-132500/` | `run.py size` |
| `wasm_safari_20261213-132920/` | WebAssembly 版在 Safari 26.5 跑 5 次（`wasm/server.py`，用 `open -a Safari` 開頁面） |

## 結果（P 核，1000 次，中位數）

| 實驗 | E（接電源） | C（電池） | A（M4） |
| --- | --- | --- | --- |
| 4.1 PAD=0 | Random 1958 ns、Striding 1958 ns | 一樣 | Striding 417 ns、Random 2042 ns |
| 4.2 PAD=40 | Random 1958 ns、SA+RV 2833 ns（**沒有變快**） | SA+RV 917 ns | SA+RV 833 ns |
| layout，Striding 變快 | 0／64 | 0／64 | 4／64 |
| layout，SA+RV 變快（< 0.9） | 只在 36～41 個 nop，但每一欄的組合不同 | 36～41 | 38～45 |
| size，P 核 Striding | 約 2.0 ns／圈 | 約 2.0 ns／圈 | 32 KB 時 0.4 ns |
| Safari，小陣列重複 1000 萬次 | Random 12 ms、Striding 3 ms、SA+RV 2 ms | 沒有跑 | Random 13、Striding 2、SA+RV 13 ms |

E 核在三種情況都沒有變快。

## 要注意的事

- C 和 E 的 PAD=40 執行檔反組譯完全一樣（只有路徑不同），但 SA+RV 在 C 變快，在 E 沒有。layout 裡同一個 PAD 在 1000 次和 3000 次、兩種 SA+RV 填法之間結果也不一致。所以在 M5 上，SA+RV 有沒有變快連同一個執行檔每次跑都可能不同，不只跟程式位置有關。只靠一次執行，看不出這個差別是不是電源造成的。
- Safari 版的 SA+RV 在這台很快（2 ms），在 M4 上沒有（13 ms）。這只是 5 次的中位數，瀏覽器版本也不同（26.5 對 26.2），不能直接歸因於晶片。
- 計時結果只能描述在這台機器上看到什麼。沒看到加速不代表沒有 LAP，有看到加速也不代表有漏洞可以利用。
