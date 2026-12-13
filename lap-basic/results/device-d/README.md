# Device D：lap-basic 結果

這個資料夾是在 Device D（Windows 桌機）上用 `run.py` 跑的原始結果，資料量和 Device A 相同（basic PAD=0、PAD=40，layout PAD 0～63，size 陣列大小掃描）。

| 項目 | 值 |
| --- | --- |
| 裝置代號 | D |
| 主機板型號 | MS-7D48 |
| CPU | 12th Gen Intel Core i5-12400F（6 核 12 執行緒，只有 P 核，沒有 E 核） |
| 系統 | Windows 10 Pro（10.0.19045） |
| 編譯器 | MinGW-W64 gcc 8.1.0（x86_64-posix-seh） |
| 計時 | rdtsc，用 QueryPerformanceCounter 校正，一格約 0.40 ns |
| 量測日期 | 2026-12-13（UTC） |
| 來源 | 實測（measured），不是合成資料 |

## 資料夾

| 資料夾 | 內容 |
| --- | --- |
| `20261213-124552_pad0/` | `run.py basic`，PAD=0，P、E 10～1000 次，每點 100 次 |
| `20261213-124600_pad40/` | `run.py basic --pad 40` |
| `layout_20261213-124602/` | `run.py layout`，PAD 0～63 |
| `size_20261213-124815/` | `run.py size`，陣列 32 KB～32 MB 和 lap_mem |

## 看到的現象

- 1000 次時 Random 約 2635 ns、Striding 約 2635 ns、SA+RV 約 3340 ns，PAD=0 和 PAD=40 都一樣，沒有看到 Striding 或 SA+RV 變快。
- layout：64 個 PAD 中 Striding 和 SA+RV 都沒有一個比 Random 快。gcc 會把迴圈對齊到 16 bytes，很多 PAD 的迴圈位址相同。
- SA+RV 比 Random 慢，可能是 gcc 用 `cmp` 和 `cmov` 對同一個位址讀兩次（看 `*_objdump.txt`）。
- i5-12400F 沒有 E 核，所以「E」的結果只是低優先權 + EcoQoS 跑在同一種核心上，P 和 E 的數字幾乎一樣。

這些是描述性的觀察。這台和 Device A 的 CPU、作業系統、編譯器都不同，差異不能歸因到單一因素；沒看到加速不代表這台沒有 LAP 或類似機制，也不代表沒有漏洞。
