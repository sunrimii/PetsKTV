# PetsKTV

把自己的電腦變成 KTV：匯入歌曲、分離人聲與伴奏，在瀏覽器裡點歌、調整升降 Key，或逐句校正字幕時間。歌庫存在本機；不同瀏覽器分頁共用歌曲，各自保留播放佇列。

## 下載與安裝

到 **[最新版本](https://github.com/sunrimii/PetsKTV/releases/latest)** 下載安裝包，不必下載 Source code。

| 系統 | 安裝包 | 如何啟動 |
| --- | --- | --- |
| Windows x64 | [PetsKTV-Setup.exe](https://github.com/sunrimii/PetsKTV/releases/latest/download/PetsKTV-Setup.exe) | 安裝後從開始功能表開啟 PetsKTV。 |
| macOS Apple Silicon | [PetsKTV-macOS-arm64.zip](https://github.com/sunrimii/PetsKTV/releases/latest/download/PetsKTV-macOS-arm64.zip) | 先安裝 [Homebrew](https://brew.sh/)，解壓縮後將 **PetsKTV.app** 拖到「應用程式」，雙擊開啟。不需要 Terminal 視窗。 |

播放器啟動後會自動開啟瀏覽器。Windows 安裝時、Mac 首次啟動時需要連網下載元件。Mac App 未經 Apple 公證，不支援 Intel Mac。

## 第一次唱歌

1. 在歌庫匯入歌曲。第一次使用人聲分離或字幕生成功能時會下載所需模型；三個模型合計約 4.2 GB，之後會重用。
2. 把歌曲加入佇列，在播放器切換人聲與伴奏、調整音量與升降 Key。
3. 字幕對不上時，開啟歌詞編輯器，對照波形調整字幕時間。

## 從原始碼執行

準備 [uv](https://docs.astral.sh/uv/)、Deno 2.9+ 和 Python 3.11。在專案根目錄依平台選一行安裝相依套件：

```sh
uv sync --locked --python 3.11 --extra cpu   # Windows / Linux
uv sync --locked --python 3.11 --extra cuda  # Windows / Linux，使用相容 NVIDIA GPU
uv sync --locked --python 3.11               # Apple Silicon
```

```sh
(cd web && deno install --frozen && deno task build)
uv run --no-sync python -m server.ktv.main --open-browser
```

影片匯入需要 FFmpeg 和 ffprobe；歌詞整理需要 llama-server。請將工具加入 PATH。開發版的歌庫存放在 `data/`，模型快取在 `.tools/`。

維護者：推送 `v主版.次版.修訂版` 格式的 tag，[發布流程](.github/workflows/release.yml) 會建置兩個平台的安裝包，全部成功後才發布。
