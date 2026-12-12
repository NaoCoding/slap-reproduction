# Device A：lap-basic 結果

這個資料夾是組員 A 在自己的 Mac 上跑 lap-basic 的原始結果，內容和收到時一樣，只是搬進 `device-a/`。

| 項目 | 值 |
| --- | --- |
| 裝置代號 | A（與 `docs/results/metadata-a*.json` 是同一台） |
| 機型 | Mac16,10（Mac mini） |
| 晶片 | Apple M4，P 核 4 顆、E 核 6 顆 |
| L1 資料快取 | P 核 128 KiB、E 核 64 KiB，快取行 128 B |
| 系統 | macOS 26.2（25C56） |
| 編譯器 | Apple clang 21.0.0（clang-2100.0.123.102） |
| 計時 | mach_absolute_time，沒有 sudo，一格約 41.7 ns |
| 量測日期 | 2026-12-12（UTC） |
| 來源 | 實測（measured），不是合成資料 |

機型和系統版本來自每個資料夾裡的 `machine.txt`。

## 資料夾

| 資料夾 | 內容 | 簡報 |
| --- | --- | --- |
| `20261212-202057_pad0/` | `run.sh`，PAD=0，P 核和 E 核 10～1000 次 | Section 4.1 的圖 |
| `20261212-202100_pad40/` | `run.sh`，PAD=40 | Section 4.2 的圖 |
| `20261212-194937_build1/`、`20261212-195227_build2/` | 兩次編譯結果不同的早期資料 | — |
| `repeat_check/` | 兩個 build 各重跑 3 次，以及當時的原始碼 | — |
| `layout_20261212-201453/` | `run_layout.sh`，PAD 0～63 | 程式位置那頁 |
| `size_20261212-203112/` | `run_size.sh`，陣列 32 KB～32 MB | LAP 和 prefetcher 的對照 |
| `wasm_safari_20261212-202808/` | WebAssembly 版在 Safari 26.2 跑 5 次 | Safari 那頁 |

計時結果只能描述在這台機器上看到什麼。沒看到加速不代表這台機器沒有 LAP，有看到加速也不代表有漏洞可以利用。
