# Device C：lap-basic 結果

組員 C 在自己的 MacBook 上用 `run.py` 跑的原始結果，實驗和 device A 一樣（basic PAD=0、PAD=40、layout、size）。

| 項目 | 值 |
| --- | --- |
| 裝置代號 | C（與 `docs/results/metadata-c*.json` 是同一台） |
| 機型 | Mac17,2（MacBook） |
| 晶片 | Apple M5，P 核 4 顆、E 核 6 顆 |
| 快取 | L1 資料：P 核 128 KiB、E 核 64 KiB；L2：P 16 MiB、E 6 MiB；快取行 128 B |
| 系統 | macOS 26.5.1（25F80） |
| 編譯器 | Apple clang 21.0.0（clang-2100.1.1.101） |
| 計時 | mach_absolute_time，沒有 sudo，一格約 41.7 ns |
| 時脈（量到的） | P 核 4.57 GHz（前後一樣）；E 核 1.07～1.43 GHz |
| 電源 | 電池供電（85%，沒有接電源；README 建議接電源） |
| 量測日期 | 2026-12-13（UTC） |
| 來源 | 實測（measured），不是合成資料 |

## 資料夾

| 資料夾 | 內容 | 對應 device A |
| --- | --- | --- |
| `20261213-124657_pad0/` | `run.py basic`，PAD=0，P/E 核 10～1000 次 | `20261212-202057_pad0/` |
| `20261213-124704_pad40/` | `run.py basic --pad 40` | `20261212-202100_pad40/` |
| `layout_20261213-124707/` | `run.py layout`，PAD 0～63 | `layout_20261212-201453/` |
| `size_20261213-125040/` | `run.py size`，陣列 32 KB～32 MB | `size_20261212-203112/` |

沒有跑：WebAssembly（Safari）、`build1/build2`、`repeat_check`（那些是 A 早期排查用的）。

## 看到的結果（1000 次，P 核，中位數）

| 實驗 | Device C（M5） | Device A（M4） |
| --- | --- | --- |
| 4.1 PAD=0 | Random 1958 ns、Striding 1958 ns，沒有變快 | Random 2042 ns、Striding 417 ns |
| 4.2 PAD=40 | Random 1958 ns、SA+RV 917 ns（約 2.1 倍） | Random 2042 ns、SA+RV 833 ns |
| layout（64 種） | Striding 一種都沒有變快；SA+RV 在 36～41 個 nop 變快（1000 次時 36、37、39、40、41） | Striding 在 0、16、32、48；SA+RV 在 38～45 |
| size，P 核 Striding | 32 KB～32 MB 都約 2.0 ns/圈，跟 L1 裡的 Random 一樣 | 32 KB 時 0.4 ns |
| E 核 | Striding 沒有變快，SA+RV 比較慢 | 一樣 |

在這台 M5 上，用這份程式的 64 種位置都沒看到 Striding 變快，但 SA+RV 在跟 M4 相近的位置變快。可能的原因很多（晶片、macOS 版本、編譯器版本、電池供電都不一樣），這些因素混在一起，不能只用這裡的資料歸因。
計時結果只能描述在這台機器上看到什麼。沒看到加速不代表沒有 LAP 或資料推測，有看到加速也不代表有漏洞可以利用。
