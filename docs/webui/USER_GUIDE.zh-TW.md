# Meters Tool WebUI / Desktop 使用者指南

本指南適用於使用 `Meters Tool.exe` 或 `meters-tool-webui-launcher.exe`，
記錄支援數位萬用電表量測資料的操作人員。兩者提供相同的本機擷取介面與
一般量測工作流程。

## 選擇操作介面

Windows 發行包提供三種操作入口，皆共用相同的量測 Core；瀏覽器 WebUI 與 Desktop 使用相同的圖形操作流程。

| 執行檔 | 操作介面 | 適用情境 |
| --- | --- | --- |
| `meters-tool.exe` | CLI 命令列 | 終端機操作、腳本與自動化 |
| `meters-tool-webui-launcher.exe` | 瀏覽器 WebUI | 在本機瀏覽器中操作圖形介面 |
| `Meters Tool.exe` | Desktop | 在獨立應用程式視窗中操作圖形介面 |

本指南說明瀏覽器 WebUI 與 Desktop。若要查閱 CLI 操作說明，請在解壓後的發行包資料夾中開啟 PowerShell，執行 `.\meters-tool.exe user-guide --lang zh-TW`，即可開啟隨附的離線 CLI 指南。

## WebUI / Desktop 介面的功能

Meters Tool 在 Desktop 應用程式視窗或透過 WebUI launcher 開啟的一般瀏覽器中，
提供相同的本機擷取介面。其功能包含：

- 尋找已連線的 VISA 儀器。
- 每次啟動一個量測作業。
- 將讀值記錄到 CSV 檔案中。
- 在作業執行期間顯示最新與最近的讀值。
- 當所選的觸發模式需要時，發送軟體觸發訊號。
- 停止目前的作業並開啟已完成 CSV 檔案。

WebUI 執行於與儀器連接的同一台 Windows 電腦上。它不是一項雲端服務。

## 選擇 Desktop 或瀏覽器 WebUI

### Desktop 應用程式

使用發佈版本時，請解壓縮 `meters-tool-<version>-windows-x64.zip`，開啟
解壓縮後的 `meters-tool-<version>` 應用程式資料夾，然後雙擊：

```text
Meters Tool.exe
```

Desktop 會在應用程式視窗中開啟共用的 WebUI。不需要另外啟動 WebUI
Launcher、不需要選擇 Port，也不需要手動在瀏覽器輸入 URL。啟動後，請使用
下方相同的畫面總覽與操作流程。

### 瀏覽器 WebUI

使用發佈版本時，請解壓縮 `meters-tool-<version>-windows-x64.zip`，開啟
`meters-tool-<version>` 資料夾，然後雙擊：

```text
meters-tool-webui-launcher.exe
```

版本號位於 bundle 資料夾名稱中；資料夾內的執行檔名稱不含版本號。

Launcher 會自動啟動。它會從 `8767` 開始，必要時最多嘗試 100 個本機
Port，等待 WebUI ready 後，再以實際成功 bind 的 Port 開啟瀏覽器。其他已
執行的 Meters Tool WebUI 會被視為 Port 擁有者，不會被重用。

正常啟動期間不需要 Port 視窗或 `Start`（開始）操作。啟動後會顯示一個包含實際 URL
與 `Quit`（結束）的小視窗。使用完畢時請按 `Quit`，讓作用中 run 的清理完成後再
關閉本機伺服器。

自動搜尋只略過已被占用、或因權限被 Windows 拒絕 bind 的 Port；其他 bind 錯誤會
立即以 `Start failed` 結束啟動。只有全部自動候選都如此被略過時，才會顯示完整
Port 視窗，其中有 `Use default port 8767` 核取方塊（重新勾選會把 Port 重設為
`8767`）、URL、`Start` 與 `Quit`。請輸入 `1` 到 `65535` 的其他 Port 並按
`Start`（開始）。每次手動重試只會嘗試該 Port 一次；失敗時視窗會保留，供您修改後
重試。若 Launcher 以固定 Port 啟動且發生衝突，顯示錯誤後 Launcher 隨即結束、視窗
關閉；請換一個 Port 重新啟動。

如果瀏覽器沒有自動開啟，請手動開啟此網址：

```text
http://127.0.0.1:8767/
```

實際 Port 可能較高；請以 Launcher 視窗顯示的 URL 為準。

## 畫面總覽

WebUI 與 Desktop 共用同一套本機擷取介面。主要區域如下：

| 區域 | 功能 |
| --- | --- |
| 外觀（Appearance）、語言（Language）、說明（Help） | 右上角工具列：切換外觀、語言或開啟離線指南。 |
| 裝置 / 資源（Device / Resource） | 儀器位址、掃描、支援裝置與型號選擇。 |
| 執行設定（Run Setup） | 量測、觸發模式與取樣限制。 |
| 輸出設定（Output Settings） | CSV 開關、路徑、格式與時間欄位。 |
| 量測選項（Measurement options） | 量程、積分時間與其他量測相關設定。 |
| 觸發選項（Trigger options） | 定時、軟體或硬體觸發的相關設定。 |
| 即時資料（Live data） | 最新讀值、趨勢圖表、最近取樣、取樣詳細資料與執行指標。 |
| 狀態（Status） | 執行日誌、結果與診斷詳細資料。 |

裝置 / 資源列預設展開，可收合為顯示目前執行模式的摘要。點擊掃描裝置（Scan Device）可搜尋實機；齒輪裝置選項（Device options）提供執行模式與型號選擇。

支援裝置（Supported devices）顯示由 Core 能力及支援資訊產生的連線清單。完整型號、連線及功能限制請參閱 [支援型號](../core/supported-models.zh-TW.md)。

## 語言

右上角的外觀與語言控制是各自帶標籤的設定項。使用地球與文字按鈕，在 English 與繁體中文之間切換。該按鈕會顯示目前語言：English 顯示 `English`，繁體中文顯示 `繁體中文`；螢幕閱讀器標籤則描述切換後的目的地語言。

首次載入時，頁面會依序使用有效的已儲存語系、瀏覽器語言，最後才使用 English。手動選擇會儲存在 `meters-tool.webui.locale`；瀏覽器偵測結果不會自動儲存。切換會立即生效，不重新載入頁面，也不會呼叫 runtime API。表單目前的值、作用中的作業、面板、狀態日誌、即時資料（Live data）選取項目、圖表設定、資源掃描與支援摘要都會保留。未知的診斷文字保持不變。

在繁體中文中，量測選項（Measurement options）控制項顯示 `自動量程（Auto range）`；摘要使用較短的 `自動量程`。選用標記在一般桌面寬度下會與欄位標題保持在一起，包括 AC 濾波器（AC filter）與電流端子（Current terminal）；在非常窄的螢幕上會自然換行。

## 說明

點擊右上角工具列的說明（Help）。在瀏覽器 WebUI 中，隨附的
使用指南會在新的瀏覽器分頁開啟；在 Desktop 中，則會使用系統預設瀏覽器開啟。
指南會依目前選取的 WebUI 語言顯示，兩種入口使用相同的隨附說明內容。若要使用
不同語言，請先切換 WebUI 語言，再開啟說明。

## 主題

使用語言（Language）旁的外觀（Appearance）按鈕，依序切換系統（System）、淺色（Light）與深色（Dark）。`系統` 會跟隨瀏覽器或作業系統的色彩配置，並在設定變更時同步更新。選取的偏好會儲存於介面中，之後再次開啟瀏覽器或啟動 Desktop 時會自動還原。切換主題會立即生效，不會重新載入頁面，也不會重設目前的表單、作業、即時資料（Live data）或狀態。

在 Electron Desktop 中，`系統` 也會讓原生視窗介面跟隨作業系統外觀。選取 `淺色` 或 `深色` 時，該偏好也會套用至原生視窗介面，並在之後啟動 Desktop 時還原。

## 選擇執行模式

開啟裝置選項（Device options），從執行模式（Execution mode）選擇一種模式：

| 模式 | 用途 | 儀器連線 |
| --- | --- | --- |
| 實機（Real） | 實際量測、觸發、擷取、CSV 輸出與停止。 | 使用指定的 VISA 資源，執行掃描、IDN 檢查及清理。 |
| 模擬（Simulate） | 在無硬體情況下完整模擬量測流程，包括即時資料、圖表、統計、停止及 CSV。 | 不使用或查詢真實 VISA 硬體。 |
| `Dry-run` | 驗證規劃，不啟動擷取（無硬體預覽）。 | 不建立作用中的作業、不執行實機 VISA I/O、不產生即時取樣。 |

- 模擬：必須在模擬型號（Simulation model）選擇 34460A 或 34461A。
- 模擬使用非自訂觸發模式時：最大取樣數（Max samples）留白時持續執行直到停止（Stop）；輸入筆數則在取得該筆數後自然結束。不會套用隱藏的取樣上限。自訂模式會隱藏最大取樣數，讀值筆數由觸發次數 × 取樣數決定。
- `Dry-run`：必須在規劃型號（Planning model）選擇型號。開始（Start）按鈕會改為預覽計畫（Preview plan），規劃結果顯示於狀態詳細資料；預覽會清除前次作業留在畫面上的取樣。

執行模式僅存在於目前頁面；開始、預覽或 Error Queue 處理中，以及執行期間，皆不可切換。重新載入頁面會回到實機模式。模擬與 `Dry-run` 適合無硬體檢查，但不能作為實機驗證證據。

## 首次執行

進行基本的立即量測（immediate measurement），請採用以下流程：

進行實機執行前，請確認沒有其他 Meters CLI、WebUI、logger、測試程序或外部 VISA 應用程式正在控制同一台實體儀器。同時控制可能干擾 SCPI 回應或儀器狀態。Meters Tool 不會以自動鎖定強制此前提。

1. 開啟 Keysight 34460A 或 34461A 電源並將其連接至電腦。
2. 啟動 Desktop 或瀏覽器 WebUI。
3. 點擊掃描裝置（Scan Device）。
4. 選取或將偵測到的 VISA 資源複製到 VISA 資源（VISA resource）欄位中。
5. 只有在需要強制指定型號時，才在裝置選項（Device options）中將預期型號（Expected model）改選要求 34460A（Require 34460A）或要求 34461A（Require 34461A）；否則請維持自動偵測（Auto-detect）。
6. 在量測（Measurement）選擇直流電壓（DC voltage）或其他與接線相符的量測類型，例如直流電流（DC current）。
7. 在輸出設定（Output Settings）中選擇 CSV 格式與路徑，使用選取（Select）挑選資料夾並產生帶有時間戳記的 CSV 路徑。
8. 在觸發模式（Trigger mode）明確選擇立即（Immediate），並在最大取樣數（Max samples）設定較小的上限。
9. 檢閱反白顯示的設定。
10. 點擊開始（Start）。
11. 觀察取樣（Sample）、狀態（Status）及即時資料（Live data）。
12. 當需要結束作業時，點擊停止（Stop）。
13. 啟用 CSV 的作業停止後，點擊開啟 CSV（Open CSV）以開啟已完成的 CSV 檔案。

一次只能執行一個作業。啟動新作業將會清除畫面上前次作業的最近取樣。

<a id="讀取-scpi-error-queue" name="讀取-scpi-error-queue"></a>

## `SCPI Error Queue`

1. 實機查詢時，請先選取或輸入 VISA 資源（VISA resource）。
2. 開啟裝置選項（Device options），依需求選擇 VISA 後端（VISA Backend）、執行模式（Execution mode）及型號。
3. 在 `SCPI Error Queue` 區域設定最大讀取次數（Max reads，預設 20）。
4. 點擊讀取 Error Queue（Read Error Queue）。
5. 在狀態（Status）檢查摘要，點擊顯示詳細資料（Show Details）查看錯誤碼、訊息與完整結果。

**注意：** 每次查詢會移除一筆佇列中的錯誤。讀到第一筆 No error 回覆或達到上限即停止；若最後一筆仍為錯誤，佇列可能還有其他錯誤。

請在兩次量測之間執行診斷。使用模擬（Simulate）或`Dry-run`時，選擇支援型號即可在不連接儀器的情況下讀取模擬佇列或預覽查詢。

## 選擇觸發模式

選擇觸發模式（Trigger mode）時，先判斷**由什麼事件開始擷取**，再決定需要一般讀值或自訂緩衝區擷取。

| 模式 | 適用情境 | 執行方式 |
| --- | --- | --- |
| 立即（Immediate） | 按下開始（Start）後立即取得讀值。 | 一般讀值，由最大取樣數控制。 |
| 軟體（Software） | 由操作人員或計時器決定取樣時機。 | 關閉定時觸發（Timer trigger）時，按下觸發（Trigger）；開啟時按設定間隔自動觸發。 |
| 外部（External） | 由治具、DUT、PLC 或其他硬體訊號同步量測。 | 每次外部觸發取得一般讀值（見下方外部觸發專節）。 |
| 立即自訂（Immediate custom） | 開始後立即擷取指定批次。 | 讀值儲存在儀器讀值記憶體，再分批讀回。 |
| 軟體自訂（Software custom） | 每次軟體觸發執行一組自訂擷取。 | 使用觸發按鈕控制自訂緩衝區擷取。 |
| 外部自訂（External custom） | 每個外部觸發事件執行一組自訂擷取。 | 每次外部觸發執行一組自訂緩衝區擷取（見下方外部觸發專節）。 |

選單亦會顯示原始模式識別碼，例如 `立即自訂（immediate-custom）`；識別碼不是另一個模式。第一次操作時，立即模式是最簡單的選擇。各型號與連線的實機支援範圍請參閱 [支援型號](../core/supported-models.zh-TW.md)。

### 軟體觸發控制項

在軟體（Software）模式中：

- 未勾選定時觸發（Timer trigger）：作業開始後，按下觸發（Trigger）送出每次軟體觸發。
- 勾選定時觸發：改為排程式軟體觸發，使用定時觸發間隔 s（Timer interval s）設定間隔。

定時觸發是軟體模式的一部分，不是另一種觸發模式。

在手動軟體觸發模式中，SW 最小間隔 ms（SW min interval ms）可限制軟體觸發被接受的最快間隔，
SW 佇列上限（SW queue max）則限制排隊等待處理的觸發工作。除非觸發來源或測試程序需要明確
節流或佇列控制，否則保持預設值。

觸發中繼資料 JSON（Trigger metadata JSON）可為手動軟體觸發附加選用的 JSON 物件。例如：

```json
{"batch":"A1"}
```

可用中繼資料標示 DUT、批次或測試步驟。它是觸發的中繼資料，不是儀器
指令，也不是可執行腳本。

<a id="custom-buffered-觸發控制項" name="custom-buffered-觸發控制項"></a>

### 自訂 / 緩衝區觸發控制項（Custom / Buffered Trigger Controls）

選擇任何自訂（Custom）觸發模式後，畫面會顯示觸發次數（Trigger count）、
取樣數（Sample count）、緩衝區排空大小（Buffer drain size）與允許緩衝區風險（Allow buffer risk）。

觸發次數是自訂序列中的儀器觸發事件數量；
取樣數是每次觸發取得的讀值數量。因此預期讀值總數為：

```text
trigger count x sample count
```

例如，觸發次數為 `10`、取樣數為 `100` 時，預期為 1000 筆讀值。

緩衝區排空大小（Buffer drain size）控制每次從儀器讀值記憶體取回多少筆緩衝區讀值。
除非測試程序需要特定排空大小，否則保持預設值。

#### 記憶體限制與資料遺失風險

如果預期讀值總數超過所選型號的讀值記憶體，允許緩衝區風險（Allow buffer risk）是繼續
執行前所需的明確確認。它**不會**增加儀器記憶體，也不會解除緩衝區排空的
硬限制。目前 34461A 的讀值記憶體為 10000 筆，34460A 為 1000 筆。
精確的目前支援與限制請參閱 [支援型號](../core/supported-models.zh-TW.md)。

**勾選允許緩衝區風險（Allow buffer risk），表示明確接受可能不可恢復的資料遺失，不代表保證資料完整。**
即使總筆數超過讀值記憶體，只要及時排空，仍可能取得所有讀值。
若擷取填入記憶體的速度超過排空速度，則可能遺失讀值。

#### 有限與無限擷取

無限觸發次數（Infinite trigger count）會讓自訂擷取持續執行，直到要求停止或發生錯誤，
必須勾選允許緩衝區風險（Allow buffer risk），並自動啟用溢位監測。有限自訂擷取不強制啟用監測；
監測緩衝區溢位（Monitor overflow）可觀察溢位，溢位時停止（Stop on overflow）則啟用監測並在偵測到溢位時停止。
監測不能恢復遺失的讀值。狀態面板會在執行中及停止後顯示
監測、溢位、最後排空與資料完整性狀態。使用 CSV 前請先檢查這些欄位。

#### 等待不足取樣時

**如果溢位造成讀值遺失，有限自訂作業可能在所有預定觸發完成後，仍持續等待不足的取樣。**
Worker 可能仍能正常回應並接受既有停止（Stop）按鈕的操作；持續等待不一定代表程式當機。
若取樣（Sample）計數停在預期筆數以下，請使用停止（Stop）並檢查顯示詳細資料（Show Details）中的狀態詳細資料。

#### 使用資料前的檢查

未啟用監測時，`overflow_detected=null` 表示沒有監測結果，不表示沒有溢位或資料遺失。
未監測的作業提前停止後，即使 Worker 摘要成功（`summary.ok=true`）且程序結束碼為 `0`，
擷取仍可能不完整。使用資料前，請在顯示詳細資料（Show Details）中的狀態詳細資料比較 `captured` 與 `expected_readings`，
並核對 `stop_reason`、`data_integrity`、`overflow_detected` 與 `final_drain_complete`。
緩衝區風險警告會出現在既有顯示詳細資料（Show Details）中的狀態詳細資料；`Dry-run`則會在預覽計畫的 `notes` 顯示。

這些注意事項適用於模擬（Simulate）與實機（Real）。Simulator 的行為不能證明實體儀器也會出現相同的等待情況。

#### 外部觸發：實機與模擬

在實機（Real）模式中，只有在實體觸發訊號已連接且儀器設定完成時，才使用外部觸發或外部自訂（External custom）。
HW 斜率（HW slope）選擇實體觸發邊緣，HW 延遲 s（HW delay s）設定觸發後到量測前
的延遲，觸發逾時 ms（Trigger timeout ms）則控制保護性的等待／重新待命路徑。硬體觸發逾時並不
自動代表量測失敗。

在模擬（Simulate）模式中，支援的外部觸發模式由 Core Simulator 自動產生虛擬觸發，
不需連接實體觸發訊號、手動送出觸發或額外設定模擬觸發間隔（Simulation Trigger Interval）。
外部自訂（External custom）每次虛擬觸發產生 `sample_count` 筆資料。WebUI 模擬維持既有
非 Streaming 執行方式；這些虛擬觸發不能當成實體外部觸發邊緣時序的驗證證據。

除非量測設定有此需求，且操作人員了解對儀器造成的影響，否則請勿更改觸發時序、
觸發延遲、NPLC、自動量程（Auto range）、自動歸零（Auto zero）、VM Comp 或
電流端子的設定。

## 設定參考

WebUI 會在啟動作業前檢查各項設定。如果開始（Start）被封鎖無法點擊，請閱讀狀態日誌並調整其指出的欄位。

### 裝置與資源

| 設定 | 用途 |
| --- | --- |
| VISA 資源（VISA resource） | 作業使用的儀器位址 |
| VISA 後端（VISA Backend） | 掃描、驗證及開始作業使用的通訊後端 |
| 即時資源（Live resource） | 用於辨識與選取回應裝置的最後一次掃描結果 |
| 預期型號（Expected model） | 裝置選項中的選用型號檢查 |

#### 選取儀器

優先使用掃描裝置（Scan Device）找到的資源，也可手動輸入由操作人員或測試程序提供的已知資源。先利用即時資源確認哪台儀器回應，再選取或複製。若可能連接多台儀器，請勿猜測資源位址。

#### 選擇 VISA 後端

| 後端 | 執行環境（Runtime） | 連線範圍摘要 |
| --- | --- | --- |
| System VISA（預設） | 需安裝 VISA runtime | 34460A USB；34461A USB 或 LAN/TCPIP |
| PyVISA-py（`@py`） | 隨程式提供 | 僅 34461A LAN/TCPIP |

在齒輪裝置選項（Device options）選擇後端，套用於 WebUI 與 Desktop 的掃描、資源驗證及開始作業。System VISA 不會靜默退回 `@py`。USB/`@py`、34460A TCPIP 與其他後端不受支援。

切換後端會清除先前掃描結果及資源位址；請重新掃描或輸入已知資源。開始／預覽／Error Queue 處理中及量測執行中會鎖定後端選擇。

支援裝置（Supported devices）面板有獨立後端篩選器。開啟時預設查看目前通訊後端；切換篩選器只改變型號／連線方式清單，不修改作業設定。

#### 選擇預期型號

| 選項 | 開始時的行為 |
| --- | --- |
| 自動偵測（Auto-detect） | 使用最新 IDN preflight 辨識連接的儀器 |
| 要求 34460A（Require 34460A）或要求 34461A（Require 34461A） | 最新 IDN 必須符合所選支援型號，否則失敗 |

掃描辨識出支援 IDN 後，WebUI 可能更新型號專屬顯示選項，同時將預期型號維持自動偵測。要求 34460A 時會隱藏 10 A 量程、電流端子選擇與外部觸發模式；其自訂模式讀值記憶體為 1000 筆。

**重要：** 預期型號是 IDN 防護及顯示上下文，而非能力覆寫。掃描結果或停用的 UI 控制項不會取代 Core 安全檢查或解鎖支援。精確支援範圍請參閱 [支援型號](../core/supported-models.zh-TW.md)。

### 執行與輸出設定

| 設定 | 說明 |
| --- | --- |
| 逾時 ms（Timeout ms） | 儀器指令與讀取的 VISA I/O 逾時。留白使用預設 `5000`，接受範圍 `100` 到 `600000`。這不是觸發等待（觸發逾時 ms（Trigger timeout ms）），也不是量測選項中頻率專用的逾時（Timeout）。 |
| 觸發逾時 ms（Trigger timeout ms） | 觸發工作流程進入保護性逾時／重新待命路徑前的等待時間。留白使用預設 `10000`；只在需要等待的觸發模式顯示。 |
| 最大取樣數（Max samples） | 僅非自訂觸發模式：留白持續執行直到停止，或輸入筆數在取得該筆數後結束。在檢查接線、量測類型與觸發行為時，請為新設定指定取樣數上限。自訂模式改由觸發次數 × 取樣數決定。 |
| CSV 輸出（CSV output）、CSV 路徑（CSV path） | 預設勾選；格式、時間欄位、路徑選取與開啟檔案見 [CSV 輸出](#csv-輸出)。 |

### 量測設定

可從量測（Measurement）選擇：

| 類型 | UI 選項 |
| --- | --- |
| 電壓 | 直流電壓（DC voltage）、交流電壓（AC voltage）、直流電壓比（DC voltage ratio） |
| 電流 | 直流電流（DC current）、交流電流（AC current） |
| 頻率／週期 | 頻率（Frequency）、週期（Period） |
| 電阻 | 二線式電阻（2-wire resistance）、四線式電阻（4-wire resistance） |

| 設定 | 說明 |
| --- | --- |
| 量測（Measurement） | 選擇量測類型，啟動前請確認與儀器實體接線相符。 |
| 自動量程（Auto range） | 讓儀器自行選擇量測量程。除非量測程序要求固定量程，否則首次執行時請保持啟用。 |
| 量程（Range） | 當自動量程停用時會使用**手動量程**欄位。請選擇一個能安全涵蓋預期訊號的量程。 |
| `NPLC` | 控制直流與電阻量測的積分時間。較高的數值速度較慢，但可能更穩定。AC、頻率與週期模式則改用其 AC 濾波器設定。 |
| 自動歸零（Auto zero） | 支援量測的偏移處理：開啟（On）、關閉（Off）或單次（Once）（見下方說明）。 |
| AC 濾波器（AC filter） | 適用於交流電壓、交流電流、頻率與週期（見下方說明）。 |
| 閘門時間（Gate time） | 僅適用於頻率與週期。預設為 `0.1 s`；可選項為 `0.01`、`0.1` 與 `1 s`。 |
| 逾時（Timeout） | 量測選項中的逾時僅適用於頻率。除非程序要求 `1 s` 行為，否則請保持自動（Auto）。週期會隱藏此控制項，且不會傳送逾時指令。 |
| 頻率與週期單位 | 頻率數值會以 `Hz` 顯示與儲存。週期數值會以 `s` 顯示與儲存；WebUI 不會自動縮放這些單位。 |
| 電流端子（Current terminal） | 適用於電流量測。啟動作業前，請確認實體導線已連接至相符的電流端子。 |
| DCV 輸入阻抗（DCV input Z） | 僅直流電壓與直流電壓比（見下方說明）。 |
| 直流電壓比（DC voltage ratio） | 特殊的量測模式，只有測試設定明確要求比值量測時才使用。34460A 僅在 USB / System VISA 開放。 |
| VM Comp 斜率（VM Comp slope） | 後面板 VM Comp 輸出脈衝的斜率（見下方說明）。 |

說明：

- 自動歸零（Auto zero）：直流電流、直流電壓與二線式電阻提供開啟（On）、關閉（Off）與單次（Once）；單次只執行一次歸零（偏移）量測，不在每筆讀值前重複歸零。直流電壓比僅提供開啟；交流、頻率、週期與四線式電阻不提供自動歸零。它可以提高精確度，但可能會減慢讀取速度；除非量測程序要求更改，否則保持正常設定值。
- AC 濾波器（AC filter）：交流電壓與交流電流選擇保留目前設定（Keep current setting）時，不改變儀器目前的濾波器設定；頻率與週期預設選取 `20 Hz`，摘要中可能會顯示為 `>20 Hz`。
- DCV 輸入阻抗（DCV input Z）：預設（Default）保留儀器目前設定，`10M` 選擇 10 MOhm，自動（Auto）啟用儀器的自動／高輸入阻抗行為。除非量測程序要求其他輸入阻抗，否則保持預設。
- VM Comp 斜率（VM Comp slope）：保持不變（Leave unchanged）保留目前設定；只有測試設定明確使用 VM Comp 輸出時，才選擇正（Pos）或負（Neg）。

### 觸發設定

| 設定 | 說明 |
| --- | --- |
| 觸發模式（Trigger mode） | 控制取樣的時間點。前面的「選擇觸發模式」章節說明了一般與自訂工作流程，以及各模式會顯示的設定欄位。 |
| HW 延遲 s（HW delay s） | 在實機（Real）模式中，此欄位設定外部觸發後、量測前的等待時間。除非外部設定需要延遲，否則請保持不變。 |
| 觸發逾時 ms（Trigger timeout ms） | 控制觸發工作流程在進入保護性逾時路徑前的等待時間。只有在量測設定刻意要等待更長時間時，才調高此值。 |
| HW 斜率（HW slope） | 在實機（Real）模式中，HW 斜率用於選擇實體觸發的邊緣（edge）。請與連接到儀器的訊號源保持一致。 |

<a id="即時資料圖表縮放-live-data-chart-scale" name="即時資料圖表縮放-live-data-chart-scale"></a>

## 即時資料圖表縮放（Live Data Chart Scale）

即時資料（Live data）面板的趨勢（Trend）區域提供刻度模式（Scale mode）控制項；這些控制項只改變圖表顯示，不會改變儀器設定、SCPI 指令、CSV 輸出或記錄值。Y 軸標籤位於每條網格線左側。

| 縮放模式 | 顯示基準 | 適合用途 |
| --- | --- | --- |
| 自動偏差（Auto deviation，預設） | 相對第一筆數值的偏差 | 漂移與穩定性 |
| 自動絕對值（Auto absolute） | 可見近期取樣的實際最小／最大值 | 量測範圍 |
| 手動跨度（Manual span） | 第一筆數值加減輸入的跨度 | 固定顯示尺度 |
| 量程步進（Range step） | 第一筆數值加減手動選取的量程 | 依量程設定顯示尺度 |

### 數值範例

| 模式 | 輸入範例 | 顯示方式 |
| --- | --- | --- |
| 自動偏差（Auto deviation） | 首筆 `5.0000 V`；後續 `5.0002 V`、`4.9998 V` | `+0.0002 V`、`-0.0002 V` |
| 自動絕對值（Auto absolute） | 可見取樣 `4.9998 V` 至 `5.0004 V` | 依實際範圍縮放 |
| 手動跨度（Manual span） | 首筆 `5.000 V`；跨度 `0.010 V` | `4.990 V` 至 `5.010 V` |
| 量程步進（Range step） | 首筆 `5.000 V`；手動量程 `0.010 V` | `4.990 V` 至 `5.010 V` |

### 顯示限制

- 自動偏差不是絕對 Y 軸圖表。
- 自動絕對值可能因極端值重新縮放，使微小變化看起來較平坦。
- 手動跨度使用原始單位（`V`、`A`、`Ohm`、`Hz`、`s`）的固定正數跨度；例如電壓的 `0.01` 代表 `0.01 V`，而非 `0.01 mV`。
- 量程步進僅在關閉自動量程（Auto range），並在量程（Range）選擇手動量程時可用。WebUI 不知道儀器自動選取的硬體量程，因此此模式不會顯示該量程。

**注意：** 手動跨度會將超出基準值加減指定跨度的數值裁切至圖表邊界；量程步進也可能裁切超出對應邊界的值。手動跨度不另顯示裁切指示。請檢查記錄的數值，而非從圖表推斷量測限制。

## CSV 輸出

輸出設定（Output Settings）位於執行設定（Run Setup）正下方，預設展開。

### 選擇輸出格式與時間欄位

| CSV 格式（CSV format） | 輸出內容 |
| --- | --- |
| `Data（量測資料）`（預設） | `timestamp_utc_plus_8,value,unit` |
| `Full（完整紀錄）` | 原有十欄：`timestamp_utc_plus_8,measurement_type,value,unit,trigger_id,trigger_source,trigger_metadata,measurement_metadata,resource_id,status`；需要觸發／量測 metadata、資源或每筆狀態時選用 |

時間欄位（Time columns）有兩個獨立選項，預設皆關閉：

| 選項 | CSV 欄位 | 第一筆數值 |
| --- | --- | --- |
| 經過時間（s）（Elapsed time (s)） | `elapsed_s` | `0.000` |
| 取樣間隔 Δt（s）（Sample interval Δt (s)） | `delta_t_s` | 空白 |

兩欄皆使用 PC Writer 單調時鐘，單位為秒，保留三位小數。同一緩衝區批次共用 PC 接收時間，不代表儀器 ADC 取樣間隔。

### 設定路徑及開啟檔案

1. 確認 CSV 輸出（CSV output）已勾選（預設）。
2. 點擊選取（Select），在執行 WebUI 的 Windows 電腦選擇資料夾。
3. 確認自動填入的時間戳記 CSV 路徑（CSV path）；也可在按下開始（Start）前手動編輯。
4. 作業停止並產生 CSV 路徑後，使用開啟 CSV（Open CSV）透過 Windows 預設應用程式開啟最後一次完成作業的檔案。

取消勾選 CSV 輸出會停用路徑、選取、格式及時間欄位控制，但保留設定；重新勾選即可恢復。停用 CSV 不影響即時資料、取樣、狀態、停止或清理。作業執行期間或未輸出 CSV 時，開啟 CSV 按鈕不可用。

## 停止與離開

### Desktop 應用程式

使用停止（Stop）來有意結束目前的擷取作業。完成 Desktop 操作後，請正常關閉
Desktop 應用程式視窗。Desktop 會在離開前要求優雅關閉並完成清理。如果 Desktop
顯示清理尚未完成，請等待清理完成後，再次關閉視窗。

### 瀏覽器 WebUI

使用停止（Stop）來停止目前的擷取作業。WebUI 會在作業停止後保留畫面上最新的讀值，
以供您檢視。接著在 Launcher 的小視窗中使用 `Quit`（結束），以停止本機 WebUI
伺服器並關閉 Launcher。僅關閉瀏覽器分頁不會停止伺服器。若 `Quit` 顯示
`Shutdown incomplete`，表示清理尚未完成、Launcher 會保留視窗：等待清理完成後，
再按一次 `Quit`。

## 常見問題

### 瀏覽器 WebUI 未開啟

請手動開啟 Launcher 視窗顯示的執行中 URL。預設起始網址為：

```text
http://127.0.0.1:8767/
```

如果頁面仍然無法載入，請回到啟動器並檢查是否顯示啟動錯誤。

### 啟動器顯示連接埠已被佔用

先確認是出現完整 Port 視窗（自動候選已用完），還是顯示 `Start failed` 後
Launcher 視窗關閉（固定 Port 衝突或其他 bind 錯誤）。Port 規則見上方
[瀏覽器 WebUI](#瀏覽器-webui)：在 fallback 視窗輸入其他合法 Port，或換一個
固定 Port 重新啟動。

<a id="scan-device-找不到任何裝置" name="scan-device-找不到任何裝置"></a>

### 掃描裝置（Scan Device）找不到任何裝置

若掃描裝置（Scan Device）找不到裝置，請檢查：

- 儀器電源已開啟。
- 已經接上支援的 USB 或 LAN 連線。
- VISA 驅動程式能看見該儀器。
- 沒有其他程式正在佔用該儀器的連線。

您仍然可以手動輸入已知的 VISA 資源。

<a id="scan-device-無法推斷型號" name="scan-device-無法推斷型號"></a>

### 掃描裝置（Scan Device）無法推斷型號

若掃描顯示這台儀器無法對應已註冊型號，Core 將拒絕不受支援的實機執行。請先確認
儀器型號、連線與後端都在支援範圍內（見
[支援型號](../core/supported-models.zh-TW.md)）。開始（Start）仍會執行新的 IDN
preflight，這只在掃描當下 IDN 暫時無法讀取、開始時已恢復時有幫助；若開始時仍
無法辨識 IDN，執行會被拒絕。改選要求 34460A（Require 34460A）或要求
34461A（Require 34461A）不能解鎖未辨識或不受支援的儀器。

<a id="start-顯示選取的型號與-idn-不符" name="start-顯示選取的型號與-idn-不符"></a>

### 開始（Start）時顯示選取的型號與 IDN 不符

若開始（Start）回報型號不符，從裝置選項（Device options）選擇訊息中命名的型號，或將預期型號（Expected model）設回自動偵測（Auto-detect）。這表示連接的儀器 IDN 明確匹配了與 WebUI 要求不同的支援型號。

<a id="start-被封鎖" name="start-被封鎖"></a>

### 開始（Start）按鈕無法操作

若開始（Start）或預覽計畫（Preview plan）無法操作，請依執行模式（Execution mode）檢查：

- 實機（Real）：確認已填寫 VISA 資源（VISA resource）。
- 模擬（Simulate）：確認已選擇模擬型號（Simulation model）。不需要 VISA 資源。
- `Dry-run`：確認已選擇規劃型號（Planning model），並使用預覽計畫（Preview plan）按鈕。不需要 VISA 資源。

另外，將游標停在停用的開始（Start）按鈕上：當目前連線、後端、量測或觸發組合
不在支援範圍時，按鈕提示（tooltip）會顯示停用原因，狀態日誌可能沒有訊息。請對照
[支援型號](../core/supported-models.zh-TW.md) 檢查支援裝置（Supported devices）與
VISA 後端（VISA Backend）選擇。其他被封鎖的設定，狀態日誌會顯示需要注意的反白欄位。

<a id="open-csv-按鈕被停用" name="open-csv-按鈕被停用"></a>

### 開啟 CSV（Open CSV）按鈕被停用

開啟 CSV（Open CSV）將被停用，直到啟用 CSV 的作業停止並產生完整的 CSV 路徑為止。在作業執行期間或取消勾選 CSV 輸出（CSV output）時，它也會保持停用狀態。

### 硬體觸發作業似乎在等待

在實機（Real）模式中，外部觸發模式會等待實體觸發訊號。如果觸發訊號遺失，作業可能會依照設定的逾時行為繼續等待或重新待命（re-arm）。

## 操作人員安全注意事項

執行前與執行中請逐項確認：

- [ ] 沒有其他 CLI、WebUI、logger、測試程序或 VISA 應用程式正在控制同一台儀器。
- [ ] 輸入接線與電流端子與所選量測相符。
- [ ] 新設定先用立即（Immediate）模式並保持自動量程（Auto range）啟用，除非需要固定量程。
- [ ] 實機（Real）模式中，外部觸發接線與極性是量測設定的一部分。
- [ ] 可行時，先停止作業再斷開儀器連接。
