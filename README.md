# PetsKTV

把自己的電腦變成 KTV：匯入歌曲、分離人聲與伴奏，在瀏覽器裡點歌、調整升降 Key，或逐句校正字幕時間。歌庫存在本機；不同瀏覽器分頁共用歌曲，各自保留播放佇列。

## 啟動

安裝 Docker Compose 2.30 以上版本和 [Go Task](https://taskfile.dev/)，在主機的專案根目錄執行指令。開發版和正式版可以同時運行，兩者使用獨立的 Compose 專案、網路、SQLite 資料庫和媒體目錄。

| 操作 | 開發版 | 正式版 |
| --- | --- | --- |
| 啟動或更新 | `task dev` | `task gpu` 或 `task cpu` |
| 開啟網頁 | [127.0.0.1:5173](http://127.0.0.1:5173/) | [127.0.0.1:8765](http://127.0.0.1:8765/) |
| 歌曲與日誌 | `data-dev/` | `data/` |
| 查看日誌 | `task dev:logs` | `task logs` |
| 停止並保留資料 | `task dev:down` | `task down` |

原有的歌曲留在正式版。開發版不會自動複製正式歌庫。從舊版共用歌庫的配置升級時，如果舊容器仍占用 5173，先在主機執行一次 `docker compose -p ktv -f compose.dev.yaml rm -sf frontend backend`，再執行 `task dev`。

兩套服務都只開放本機連線。正式版 CPU 和 GPU 模式共用同一歌庫和連接埠，切換時會自動停止另一模式。開發版和 GPU 正式版需要支援 CUDA 12.8 的 NVIDIA 驅動和 GPU 容器支援。同時處理歌曲時會共用 GPU 記憶體。

修改前端時 Vite 會自動更新。修改後端 Python 時 Uvicorn 會自動重啟，可能中斷開發版正在處理的工作。前端型別提示由 IDE 提供。修改依賴或 Dockerfile 後重新執行 `task dev`。

首次建置時，Docker 會自動執行 `scripts/download_models.py`，下載並驗證約 1.08 GB 的模型與發音資源。CPU 與 GPU 版共用模型建置階段，可重用 Docker 快取。映像內含 FFmpeg、ffprobe、Deno 和 yt-dlp。匯入 YouTube 影片與搜尋 LRCLIB 歌詞仍需要網路。

## 第一次唱歌

1. 在歌庫匯入歌曲，選擇是否產生字幕。可搜尋或貼上歌詞，系統會清理文字再對齊人聲。
2. 把歌曲加入佇列，在播放器切換人聲與伴奏、調整音量與升降 Key。
3. 字幕對不上時，開啟歌詞編輯器，對照波形調整字幕時間。

## 使用 VS Code Dev Containers

在主機安裝 VS Code 的 Dev Containers 擴充套件。工作區使用與 GPU 版相同的 CUDA 環境，需要 Docker 能存取 NVIDIA GPU。

1. 在主機的專案目錄執行 `task dev`，啟動前後端服務。
2. 在 VS Code 開啟專案根目錄，按 Ctrl+Shift+P，選擇 `Dev Containers: Reopen in Container`。
3. 開啟 [開發頁](http://127.0.0.1:5173/)。工作區直接讀寫主機專案，存檔後由原本的 Vite 和 Uvicorn 接收變更。

工作區與前後端服務各自獨立。關閉 VS Code 不會停止服務。工作區未掛載 Docker socket，因此容器終端機無法直接控制主機 Docker。

在同一個 VS Code 視窗按 Ctrl+Shift+P，選擇 `Terminal: Create New Integrated Terminal (Local)`。若開啟 Windows PowerShell，先執行 `wsl` 進入安裝 Go Task 的 Linux 環境。切換到主機的專案目錄後，執行 `task dev`、`task dev:logs` 或 `task dev:down`。

容器內可使用 Git、SSH、curl、rg、fzf、fd、jq。Python 解譯器位於 `/app/.venv/bin/python`，模型位於 `/app/.tools`。各環境的專案根目錄都是 `/app/project`。工作區的前端套件放在上層 `/app/node_modules`，只需掛載一次專案。工作區可以直接編輯整個專案，包括兩個資料目錄。請勿在工作區另啟後端操作同一份資料庫。修改依賴清單或鎖定檔後，在主機重新執行 `task dev`，並在 VS Code 選擇 `Dev Containers: Rebuild Container`。

在 VS Code 的容器終端機中可執行以下指令。

```sh
rg 'create_app' server
fd -e vue . web/src | fzf
python -c "import torch; print(torch.cuda.is_available())"
(cd web && deno task build)
```
