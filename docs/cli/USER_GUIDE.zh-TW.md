# Meters Tool CLI 使用者指南

本指南適用於取得已建置之 CLI 執行檔或已安裝的 `meters-tool` 指令，並使用它來記錄支援的數位萬用電表量測資料的操作人員。本指南專注於正常的量測工作流程與常見設定。

## 選擇操作介面

Windows 發行包提供三種操作入口，皆共用相同的量測 Core；瀏覽器 WebUI 與 Desktop 使用相同的圖形操作流程。

| 執行檔 | 操作介面 | 適用情境 |
| --- | --- | --- |
| `meters-tool.exe` | CLI 命令列 | 終端機操作、腳本與自動化 |
| `meters-tool-webui-launcher.exe` | 瀏覽器 WebUI | 在本機瀏覽器中操作圖形介面 |
| `Meters Tool.exe` | Desktop | 在獨立應用程式視窗中操作圖形介面 |

本指南說明 `meters-tool.exe`。若要使用圖形介面，請在解壓後的發行包資料夾中啟動 `meters-tool-webui-launcher.exe`（瀏覽器 WebUI）或 `Meters Tool.exe`（Desktop），再使用該介面的 `Help`（說明）開啟隨附的離線指南。

## 啟動 CLI

使用發佈版本時，請解壓縮 `meters-tool-<version>-windows-x64.zip`，在解壓後的
`meters-tool-<version>` 資料夾中開啟 PowerShell，並檢查 CLI：

```powershell
.\meters-tool.exe --version
```

版本號位於 bundle 資料夾名稱中；資料夾內的執行檔名稱不含版本號。

## 開啟使用指南

發佈版本的 CLI 可以在預設瀏覽器中開啟隨附的離線使用指南：

```powershell
.\meters-tool.exe user-guide
.\meters-tool.exe user-guide --lang en
.\meters-tool.exe user-guide --lang zh-TW
```

預設指南語言為 English。若要開啟繁體中文，請使用 `--lang zh-TW`。指南隨 CLI 一起提供，不需要線上文件網站。若需要確切的 CLI 指令選項、可接受值、範圍或預設值，請使用 `.\meters-tool.exe <command> --help`。

## 不連接硬體先檢查設定

第一次操作實機前，可以先用相同的請求檢查設定，而不控制實體儀器。

使用 `--dry-run` 可驗證請求並顯示執行計畫，不會啟動擷取，也不會執行實機
VISA I/O。若資源本身沒有指定 simulator 型號，請提供
`--model 34460A` 或 `--model 34461A`。

使用 `--simulate` 搭配 `SIM::34461A` 這類 deterministic simulator resource，
可在沒有真實硬體的情況下執行 acquisition workflow。
無論是否使用 `--streaming`，Simple 模擬皆可省略 `--max-samples`，持續擷取直到 Stop；
明確指定筆數時，會在取得該筆數後自然結束，不會套用隱藏上限。
試用無限模式時，請安排有界限的停止條件。互動操作可使用 Ctrl+C，也可使用既有的 Stop 指令；
自動化作業請持續讀取 stdout。

External 模擬會在 Armed 後依內部節奏自動產生虛擬觸發，不需手動注入或設定間隔。
External Custom 每次虛擬觸發產生 `sample_count` 筆讀值；有限模式
規劃 `trigger_count` 次觸發，無限模式持續到 Stop，且仍須指定
`--allow-buffer-overflow-risk`。讀值記憶體限制與溢位監測仍然適用。
模擬不代表真實 External 觸發邊緣時序已通過驗證。
WebUI／Desktop 在非 Streaming 模式下也採用相同的 Simple 模擬筆數規則。

例如：

```powershell
.\meters-tool.exe start-trigger-record `
  --resource SIM::34461A `
  --simulate `
  --measurement voltage-dc `
  --trigger-mode immediate `
  --max-samples 3 `
  --no-csv
```

Dry-run 與 simulation 適合在操作前檢查設定，但兩者都不能當作真實儀器與連線範圍
已完成實機驗證的證據。


## 首次實機執行

在檢查新的電腦、VISA 執行階段、連線或儀器設定時，請使用此流程。

進行實機執行前，請確認沒有其他 Meters CLI、WebUI、工作器、測試程序或外部 VISA 應用程式正在控制同一台實體儀器。同時控制可能干擾 SCPI 回應或儀器狀態。Meters Tool 不會以自動鎖定強制此前提。

1. 開啟 Keysight 34460A 或 34461A 電源並將其連接至電腦。
2. 列出目前能回應 `*IDN?` 指令的資源：

```powershell
.\meters-tool.exe list-resources --live-only
```

3. 複製儀器的資源字串並在目前的 PowerShell 工作階段中設定一次：

```powershell
$env:METER_RESOURCE = "USB0::...::INSTR"
```

   此值可以是任何由探測傳回的作用中 VISA 資源，包括 USB 或 TCPIP/LAN 資源。

4. 執行一次有界限的立即模式 (immediate mode) 取樣：

```powershell
.\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --measurement voltage-dc `
  --trigger-mode immediate `
  --max-samples 1 `
  --csv ".\data\cli_smoke.csv"
```

5. 確認指令正常退出、CSV 檔案已存在，且 CSV 包含一筆資料列。
6. 在信任較長期的擷取之前，請將 CSV 數值與前面板讀值進行對比。

### 明確指定資源

進行實機擷取時請使用明確的 `--resource` 值。傳遞 `"$env:METER_RESOURCE"` 仍會為 CLI 提供明確的資源；請勿依賴腳本或無人值守的工作流程來猜測應使用哪台儀器。

### 型號辨識與預期型號

live 啟動省略 `--model` 時，連接儀器的 `*IDN?` 決定 runtime profile。明確指定 `--model 34460A` 或 `--model 34461A` 只是 expected-model guard；selected model 絕不會覆寫 IDN-selected profile。`--model` 也接受穩定 model ID：`keysight-34460a` 與 `keysight-34461a`。在 live 模式中，任何 model 值仍只是 expected-model guard，不會解鎖其他支援範圍。live mismatch 會在 setup SCPI 前失敗。dry-run 或 simulator 才由 selected model 選擇 profile，除非 simulator resource 已確定型號，例如 `SIM::34460A` 或 `SIM::34461A`。型號名稱由 Core 設定檔邏輯進行標準化與驗證，因此未知的型號會以清楚的驗證錯誤失敗。

## 實機支援範圍提醒

某個 VISA resource 能回應 `*IDN?` 或出現在 `list-resources` 中，本身不代表所有型號與 transport/backend 組合都已 Product-open。型號、transport、backend、量測與觸發支援都是精確範圍，且必須符合 Core policy。未列出的組合會 fail closed，而不是透過 `--model` 或掃描結果被解鎖。

精確的目前支援矩陣，請參閱 [支援型號](../core/supported-models.zh-TW.md)。

CLI 預設使用電腦的 System VISA runtime，例如 Keysight IO Libraries Suite 或 NI-VISA。使用 `--visa-library "@py"` 可選擇隨程式提供的 PyVISA-py 後端，用於 34461A TCPIP；Windows 執行檔也支援此選擇。backend 選擇不會改變或擴充 Product 支援。

## 讀取 SCPI Error Queue

請指定支援連線的 VISA 資源。查詢前先停止儀器上的量測，並確認只有你正在控制該台儀器。

```powershell
.\meters-tool.exe read-errors --resource "<VISA_RESOURCE>" --max-reads 20
```

每次 `SYST:ERR?` 查詢會移除一筆佇列中的錯誤。指令在第一次收到 No error 回覆，
或達到最大讀取次數時停止。上限預設為 20 次。若最後一次讀取仍回傳錯誤，佇列可能還有其他錯誤。
使用 `--json` 可輸出單一結構化結果。連線使用 PyVISA-py 時，請加上 `--visa-library @py`。

使用 `.\meters-tool.exe read-errors --simulate --model 34461A` 可讀取模擬佇列。
使用 `.\meters-tool.exe read-errors --dry-run --model 34461A` 可在未連接儀器的情況下預覽查詢。

## 選擇量測類型

請選擇與儀器接線及待測訊號相符的量測類型：

- `voltage-dc`：直流電壓。
- `voltage-dc-ratio`：直流電壓比。
- `current-dc`：直流電流。
- `voltage-ac`：交流電壓。
- `current-ac`：交流電流。
- `frequency`：訊號頻率 (Hz)。
- `period`：訊號週期 (秒)。
- `resistance-2w`：2 線式電阻。
- `resistance-4w`：4 線式電阻。

測量電流或 4 線式電阻前，請先確認輸入端子是否正確。
對於 AC、頻率與週期模式，請先執行低風險的快速功能健檢 (smoke test)，並將 CSV 數值與前面板讀值進行對比，確認無誤後再將該設定用於較長期的擷取。

## 選擇觸發模式

選擇觸發模式時，先判斷**由什麼事件開始擷取**，再判斷需要一般讀值流程，還是
buffered custom acquisition。

| 模式 | 適用情境 | 擷取行為 |
| --- | --- | --- |
| `immediate` | 作業啟動後立即開始取得讀值。 | 一般讀值；除非刻意要連續擷取，否則使用 `--max-samples` 設定上限。 |
| `software` | 由操作人員或其他程式決定每次何時取樣。 | 等待接受到的軟體觸發指令。 |
| `external` | 由治具、DUT、PLC 或其他硬體訊號同步量測。 | 等待實體外部觸發邊緣。 |
| `immediate-custom` | 作業開始後立即依指定數量將一批讀值擷取到儀器讀值記憶體。 | Buffered custom acquisition。 |
| `software-custom` | 每次接受到軟體觸發時，啟動一組指定的 buffered acquisition。 | 由軟體觸發控制的 buffered custom acquisition。 |
| `external-custom` | 每個實體觸發事件都驅動一組指定的 buffered acquisition。 | 由外部觸發控制的 buffered custom acquisition。 |

最簡單的工作流程請使用 `--trigger-mode immediate`，並加上
`--max-samples`。

若要手動軟體觸發，請在一個終端機啟動 `software` 或
`software-custom` 作業，再從另一個終端機發送觸發：

```powershell
.\meters-tool.exe send-command
```

Software mode 也可以依計時器自動觸發。Timer capture 並不是另一個
`--trigger-mode timer` 值；請使用 `--trigger-mode software` 搭配
`--timer-interval-s`。例如，下列設定每 1 秒取得一次軟體觸發讀值，並在
60 筆後停止：

```powershell
.\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --measurement voltage-dc `
  --trigger-mode software `
  --timer-interval-s 1 `
  --max-samples 60
```

### Custom / Buffered 觸發模式

三種 `*-custom` 模式使用 buffered acquisition，而不是一般
`--max-samples` 工作流程。有限採集需要 `--trigger-count` 與
`--sample-count`。

預期讀值總數為：

```text
trigger count x sample count
```

例如，`--trigger-count 10 --sample-count 100` 代表預期 1000 筆讀值。
Custom mode 不使用 `--max-samples`。

`--buffer-drain-size` 控制每次從儀器讀值記憶體取回多少筆 buffered readings。
除非測試程序需要特定 drain size，否則保持未指定即可。

#### 記憶體限制與資料遺失風險

如果 `trigger count x sample count` 超過該型號的 reading memory，Core 會要求
明確加入 `--allow-buffer-overflow-risk` 後才允許 custom run 啟動。這項確認
**不會**增加儀器記憶體，也不會解除 buffer drain 的硬限制。目前 34461A 的
reading memory 為 10000 筆，34460A 為 1000 筆；精確的目前限制與支援範圍請參閱
[支援型號](../core/supported-models.zh-TW.md)。

**允許緩衝區溢位風險，表示明確接受可能不可恢復的資料遺失，不代表保證資料完整。**
即使總筆數超過讀值記憶體，只要及時排空，仍可能取得所有讀值。
若擷取填入記憶體的速度超過排空速度，則可能遺失讀值。

#### 有限與無限採集

若要持續執行 Custom 採集，請使用 `--trigger-count-infinite` 取代
`--trigger-count`，同時指定 `--allow-buffer-overflow-risk`，並在需要結束時
明確停止。此模式會自動啟用溢位監測。
有限 Custom 採集不強制啟用監測；可用 `--monitor-overflow` 觀察溢位，
或用 `--stop-on-overflow` 啟用監測並在偵測到溢位時停止。監測不能恢復遺失的讀值。
若已偵測到溢位、監測失敗，
或最後排空未完成，最終摘要會回報失敗。信任 CSV 前，請檢查
`overflow_detected`、`final_drain_complete` 與 `data_integrity`。

#### 等待不足樣本時

**如果溢位造成讀值遺失，有限 Custom 作業可能在所有預定觸發完成後，仍持續等待不足的樣本。**
Worker 可能仍能正常回應並接受既有 Stop 指令；持續等待不一定代表程式當機。
若進度停在預期筆數以下，請使用 Stop 並檢查結果。

#### 使用資料前的檢查

未啟用監測時，`overflow_detected=null` 表示沒有監測結果，不表示沒有溢位或資料遺失。
未監測的作業提前 Stop 後，即使 `summary.ok=true` 且程序結束碼為 `0`，擷取仍可能不完整。
使用資料前，請比較 `captured` 與 `expected_readings`，並核對 `stop_reason`、
`data_integrity`、`overflow_detected`、`final_drain_complete`、`summary.ok` 與程序結束碼。

這些注意事項適用於模擬及實機作業。Simulator 的行為不能證明實體儀器也會出現相同的等待情況。

#### 外部觸發

實機作業只有在實體觸發訊號已連接，且操作人員了解觸發邊緣與延遲設定時，才使用
`external` 或 `external-custom`。硬體觸發逾時是一種保護性的重新準備
(re-arm) 條件，並非自動代表量測失敗。

## 常見設定

### 連線與輸出

| 參數 | 預設／建議 | 說明 |
| --- | --- | --- |
| `--resource` | 執行時必填 | 儀器的 VISA 位址。 |
| `--visa-library` | System VISA | 選擇 VISA backend；34461A TCPIP 可選擇 `"@py"`。 |
| `--csv`、`--no-csv` | `data` 下的時間戳記 CSV（非 Streaming） | 輸出檔案路徑，或停用本次 CSV 輸出。 |
| `--max-samples` | 未設定（無上限） | 限制簡單作業的執行次數；快速功能健檢與驗證時建議使用。 |

附註：

- `--resource` 請使用 `list-resources --live-only` 回傳的值，或由操作人員提供的已知資源。在 PowerShell 範例中，設定一次 `$env:METER_RESOURCE` 並傳遞 `--resource "$env:METER_RESOURCE"`，以便複製的命令能繼續使用選定的儀器。
- 選擇 backend 不會解鎖未支援的型號、transport、量測或其他 Product 支援。
- 明確指定空字串或僅含空白的 `--csv` 路徑，會在連線或建立檔案前以結束碼 `2` 拒絕，Dry-run 亦同。需要可預測的檔案位置時請使用明確路徑；`--csv` 與 `--no-csv` 不可同時使用。預設 CSV 格式是 `data`；選擇 `--csv-format full` 可保留原有十欄，並可選用 `--csv-time-columns elapsed,delta`。

### 資源探測

`list-resources` 是獨立的探測指令，不是執行設定：

| 參數 | 預設／建議 | 說明 |
| --- | --- | --- |
| `list-resources --verify`、`--live-only` | 單純列出 | 會開啟偵測到的 VISA 資源並查詢 `*IDN?`；`--live-only` 暗示驗證並隱藏過期項目。 |

ASRL/RS-232 驗證使用短暫的有界限逾時，因此過期的序列埠項目不會阻擋後續的 USB 或 TCPIP 資源。序列埠結束字元選項 `--serial-read-termination` 與 `--serial-write-termination` 是僅用於 ASRL 驗證的 CLI 偵測相容性設定；它們不是擷取設定。

### 量測設定

| 參數 | 預設／建議 | 說明 |
| --- | --- | --- |
| `--auto-range` | `on` | （自動量程）讓儀器自行選擇量程；除非量測設定要求固定量程，否則保持啟用。 |
| `--range` | 未設定 | 自動量程停用時的手動量程；請選擇能安全涵蓋預期訊號的量程。 |
| `--nplc` | `1.0` | 直流與電阻量測的積分時間；較高的數值速度較慢，但可能更穩定。 |
| `--auto-zero` | `on` | （自動歸零）支援的直流與電阻量測的偏移處理；可提高精確度，但可能減慢讀取速度。 |
| `--ac-bandwidth-hz` | AC：保持目前設定；頻率與週期：`20` Hz | （交流頻寬/濾波器）適用於交流電壓、交流電流、頻率與週期。 |
| `--gate-time-s` | `0.1` 秒 | 僅適用於頻率與週期；可選 `0.01`、`0.1` 或 `1` 秒。 |
| `--freq-period-timeout` | `auto` | 僅適用於頻率；除非量測程序要求 `1s` 行為，否則保持 `auto`。 |
| `--current-terminal` | 未設定 | （電流端子）請與儀器上實際使用的電流端子保持一致。 |
| `--dcv-input-impedance` | `default` | 僅適用於直流電壓與直流電壓比。 |
| `--vm-comp-slope` | 未設定（保持不變） | 後面板 VM Comp 輸出脈衝斜率；只有測試設定明確使用該輸出時，才選擇 `pos` 或 `neg`。 |

量測附註：

- AC、頻率與週期模式僅接受中性的 `--nplc` 預設值，因為它們不會寫入 NPLC SCPI 指令。
- Auto Zero 例外：DCV 比率僅接受預設/啟用（on）行為；4 線電阻、AC、頻率與週期模式不會寫入 Auto Zero SCPI 指令；`--auto-zero once` 僅適用於 DC 電流、DC 電壓與 2 線電阻。
- 週期不會傳送逾時指令；搭配週期明確指定 `--freq-period-timeout` 將被拒絕。
- 電流端子配對：34460A 拒絕 `--current-terminal` 選擇。34461A 的 10 A 量程需要 `--current-terminal 10`，而 `--current-terminal 10` 僅適用於 10 A 量程。
- `--dcv-input-impedance default` 會保留儀器目前設定，`10m` 選擇 10 MOhm，`auto` 則啟用儀器的自動／高輸入阻抗行為。除非量測程序要求其他輸入阻抗，否則保持 `default`。

### 觸發設定

| 參數 | 預設／建議 | 說明 |
| --- | --- | --- |
| `--hw-trigger-delay-s`、`--hw-trigger-slope` | `0` 秒、`neg` | 外部觸發延遲與實體觸發邊緣；請與實際連接的觸發訊號源保持一致。 |
| `--sw-min-interval-ms`、`--sw-queue-max` | `0`、`0`（預設值） | 手動軟體觸發作業的節流與 queue 上限。 |
| `--trigger-timeout-ms` | `10000` | （觸發逾時）觸發工作流程在進入保護性逾時路徑前的等待時間。 |

除非觸發來源或測試程序需要明確的節流或 queue 控制，否則軟體觸發限制保持預設值。軟體觸發也可以攜帶 metadata；這些 metadata 會隨觸發／sample 輸出記錄，適合標示 DUT、batch 或 step 等識別資訊。只有在量測設定刻意要等待更長時間時，才調高 `--trigger-timeout-ms`。

若需要指令選項及 CLI 層級的可接受值、範圍與預設值，請執行 `.\meters-tool.exe <command> --help`（例如 `.\meters-tool.exe start-trigger-record --help`）。型號特定的支援與限制仍以 Core 驗證及前述「支援型號」範圍為準。

## 自動化 Streaming

使用 `--streaming --json`（或 `--streaming --status-format jsonl`）選用 Run-bound 量測事件與生命週期狀態輸出。Streaming 預設關閉，且必須搭配 JSONL。每個 Worker 執行一次擷取，保留所選模式的觸發及停止行為，既有儀器支援限制仍適用。

Streaming 只有明確指定 `--csv PATH` 才保存 CSV。也接受 `--streaming --no-csv`；單獨設定 CSV 格式不會啟用存檔。Orchestrator 可以顯示或保存接收的 Sample Events。

無限模擬使用既有 `.\meters-tool.exe stop --port PORT --json` 停止，Port 由 Ready 回報；
互動操作也可使用 Ctrl+C。Simple Immediate 模擬保留既有擷取速度，請持續讀取
stdout，避免在記憶體保留無限增長的樣本清單。External Custom 無限模擬只啟動
一次 Armed 擷取直到 Stop，不會自動進行有限次數的重新準備循環。
Stop 會阻止新的虛擬觸發；正常收尾排空時，已保留的緩衝讀值仍可能在 Ended 前輸出。

`ready` 代表控制端點可用；`active` 代表已達所選模式的擷取就緒條件，不保證剩餘量測時間。部分模式會增加就緒查詢；查詢錯誤會停止 Run 並執行既有安全收尾。收到 `ended` 與 Summary 後，仍須持續讀取直到程序退出，並檢查回報結果。

## CSV 輸出

非 Streaming 模式預設啟用 CSV，`data` 格式輸出 `timestamp_utc_plus_8,value,unit`。使用 `--csv-format full` 才會輸出原有十欄與 metadata。快速功能健檢後請檢查：

- 至少有一筆資料列；
- 預期的 `value` (數值)；
- 預期的 `unit` (單位)；
- 選擇 `full` 時才有的 `measurement_type`、`trigger_source`；
- 一個與前面板顯示足夠接近，且符合測試設定的數值。

以下是一筆讀值的 CSV 示意範例（非實際儀器量測結果）：

```csv
timestamp_utc_plus_8,value,unit
2026-01-01T12:00:00+08:00,1.234,V
```

標題列分別表示時間戳記、讀值及單位。出現一筆資料列代表已寫入讀值；使用量測結果前，仍應與儀器前面板讀值比對。

每擷取一個樣本後，CSV 都會立即排空 (flush) 並寫入磁碟，因此即使在較長時間的執行中，也隨時能取得已完成的資料列。

選用的 `elapsed_s` 與 `delta_t_s` 使用 PC CSV Writer 的單調時鐘，單位為秒、三位小數；首筆經過時間為 `0.000`，首筆間隔留空。同一 Buffered 取回批次共用時間，不代表儀器 ADC 的真實取樣間隔。
## 停止執行

對於有界限的驗證作業，建議使用 `--max-samples` 讓作業自行停止。

若要停止正在執行中的工作器，請使用下列其中一種停止路徑：

- 在記錄終端機按下 `q` 鍵；
- 按下 `Ctrl+C` 或 `Ctrl+Break`；
- 從另一個終端機執行 stop 指令：

```powershell
.\meters-tool.exe stop
```

停止後，請確認指令已乾淨地退出，並且 CSV 中包含預期的資料列。

## 常見問題

- **症狀：**找不到 `meters-tool.exe`。**先檢查：**完整解壓縮 ZIP，開啟版本化發佈資料夾，並確認其中存在 `meters-tool.exe`。
- **症狀：**`list-resources` 顯示過期的資源。**先檢查：**使用 `list-resources --verify` 查看哪些資源有回應，以及其他資源失敗的原因；如果只想要對 `*IDN?` 做出回應的資源，請使用 `--live-only`。如果 ASRL/RS-232 資源回報了與結束字元相關的過期結果，請使用 `--serial-read-termination` 或 `--serial-write-termination` 重試偵測；這些選項僅影響 ASRL 驗證。
- **症狀：**找不到任何作用中 (live) 的資源。**先檢查：**儀器電源、USB/LAN 連線、VISA 驅動程式的可見度，以及是否有其他程式正在佔用該儀器。
- **症狀：**在開啟儀器前作業就被阻擋。**先檢查：**閱讀驗證錯誤訊息，並調整其指出的選項設定；CLI 會在進行實機 I/O 之前驗證常見設定。
- **症狀：**硬體觸發作業似乎在等待。**先檢查：**實體觸發訊號、斜率 (slope)、延遲 (delay) 與逾時 (timeout) 設定。遺失觸發邊緣 (trigger edges) 訊號會導致作業根據設定的逾時行為繼續等待或重新準備 (re-arm)。
