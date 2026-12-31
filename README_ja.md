<table>
  <thead>
    <tr>
      <th style="text-align:center"><a href="README_ja.md">日本語</a></th>
      <th style="text-align:center"><a href="README.md">English</a></th>
    </tr>
  </thead>
</table>

# Kukkiri for Mac

Apple Silicon搭載のMacで、動画のモザイク部分をAIで復元するアプリです。
[treehog2/kukkiri](https://github.com/treehog2/kukkiri) をもとに、PyTorchとMetalを使って
Mac上で処理できるようにした実験版です。モザイクの動きを追い、生成した映像を元の動画に合成します。音声も引き継ぎます。

まずは処理の速い **kiyo-v4** がおすすめです。ユニファイドメモリが **24 GB以上** のMacで、
大きなモザイクの細部を描き込みたい場合は、青い **「詳細設定」→「モデル」** から **kiyo-ltx-v1.2** を選べます。

## 2つのモデルを比較する

<p align="center">
  <img src="githubreadme/strawberry-mac-comparison.gif" width="480" alt="チョコレートがかかるイチゴ。上段は元映像とモザイク加工後の入力、下段は左がkiyo-v4、右がkiyo-ltx-v1.2の復元結果。">
</p>

上段はAIで生成した元映像と、そこにモザイクをかけた入力映像です。下段では、Macで処理した2本の動画を同じ範囲で切り出し、同期させています。
チョコレートの横にあるイチゴの粒に注目すると、LTXでは輪郭がくっきり見えますが、粒の位置は元映像と異なります。
**どちらのモデルも、モザイクの下にあった画素を特定することはできません。細部はAIによる推定です。**

| Macで使うモデル | 向いている用途 | 初回ダウンロード量¹ | 動画8秒の処理時間 |
| --- | --- | ---: | ---: |
| **kiyo-v4**（初期設定） | 仕上がりの確認や長い動画 | 約321 MB | 20秒 |
| **kiyo-ltx-v1.2** | 大きなモザイクの細部を重視する場合 | 約16.5 GB | 8分22秒 |

¹ 保存済みのモデルがない場合の目安です。実行環境と出力動画のための空き容量も必要です。

処理時間は、Mac mini M4（メモリ24 GB）のアプリ画面に表示された所要時間です。
[サンプル動画](docs/media/strawberry.mp4) は3画面を横に並べた映像（全体で2304 × 768、24 fps）で、
中央にだけモザイクがあります。GIFの下段には、両モデルの出力の2.5秒から5.5秒までを同じ範囲で切り出して使いました。
サンプル動画の右端は、旧モデルのkiyo-ltx-v1を使った作例です。
どちらも検出モデルはv2、検出感度は「標準」です。LTXの復元強度は1.0、最小領域サイズは9%です。
実際の処理時間はモザイクの大きさや数によって変わります。

## インストール

### Mac（Apple Silicon、実験版）

1. [Homebrew](https://brew.sh/ja/) をインストールし、ターミナルで `brew install uv ffmpeg` を実行します。
2. このページの **「Code」→「Download ZIP」** からダウンロードして展開します。すでに手元にある場合は、そのフォルダを使えます。
3. Finderでフォルダ内の [Kukkiri.command](Kukkiri.command) をダブルクリックします。
   初回はフォルダ内の `.venv` にPython 3.13の実行環境を作り、両モデルに必要なパッケージをインストールします。
   `Kukkiri.command` はフォルダから移動せずに使ってください。
4. 画面右上の言語メニューで **「日本語」** を選びます。次回起動時にも選択が引き継がれます。

各モデルを初めて使うときに、必要なファイルを [Hugging Face](https://huggingface.co/treehog/kukkiri) からダウンロードします。
通常の保存先は `~/.cache/kukkiri/weights/` です。**「詳細設定」→「モデルの保存先」** から変更できます。
LTXでは処理中にINT8の重みをブロック単位で繰り返し読み込むため、高速なローカルSSDをおすすめします。
詳しくは [MacでのLTXのメモリ使用量](docs/kiyo-ltx.md#apple-silicon) と [モデルの手動配置](docs/weights.md) を参照してください。

## 使い方

1. **「動画を追加」** または **「フォルダを追加」** をクリックします。動画を一覧にドロップしても追加できます。
   初めての方は同梱の `docs/media/strawberry.mp4` で試せます。
2. 一覧の下にある青い **「詳細設定」** を押して **「モデル」** を選びます。必要に応じて **「出力先」** も指定します。
   **「設定を閉じる」** を押しても、選んだモデルは保存されます。
3. 一部だけを試すときは、動画の行にあるハサミのアイコンを押し、開始位置と長さを入力します。
   4K動画でメモリ使用量を抑えたいときは **「1080pに制限」** を選びます。出力解像度も下がります。
4. **「開始」** を押し、必要に応じてモデルのダウンロードを承認します。**「再生」** が使えるようになると、処理中でも映像を確認できます。
   完了した行をダブルクリックすると出力動画が開きます。
   出力先を指定しなければ、入力動画と同じフォルダに `strawberry.kukkiri-kiyo-v4.mp4` のような名前で保存されます。

<p align="center">
  <a href="githubreadme/kukkiri-mac-queue-ja.png"><img src="githubreadme/kukkiri-mac-queue-ja.png" width="480" alt="Mac版の処理完了画面。一覧の右端に所要時間の20秒と8分22秒、一覧の下に青い詳細設定ボタンが見える。"></a>
</p>

*一覧の下、中央にある青いボタンが「詳細設定」です。処理が終わると一覧の右端に所要時間が表示されます。*

### 途中保存して、Macの再起動後に続ける

処理の開始前に **「詳細設定」→「途中保存・再開」** をオンにし、保存間隔を1分単位で選びます。
初期設定はオフ、間隔は5分（最短1分）です。間隔は元動画の再生時間で数えます。最後に保存した位置は画面下のログで確認できます。
例えば5分間隔で動画の38分まで処理して停止すると、35分付近から再開します。
最初の区間が完了する前に停止した場合は、先頭からやり直します。

- **「停止」** を押すと、完了した区間が残ります。アプリを開き直して **「再開可能」** と表示されたら **「再開」** を押します。
  保存済みの動画には前回の設定と出力先を使います。設定をオフにしても、新しく処理する動画にだけ反映されます。
- **「一時停止」** はアプリを開いたまま使う機能です。そのまま **「再開」** すれば停止位置から続きます。
- 出力先に一時保存用の空き容量が必要です。元動画と出力先の `.kukkiri-job` フォルダは移動・変更しないでください。
  完成すると区間のデータは自動で消えます。やり直す場合は一覧から **「除外」** し、途中データの削除を確認してから再度追加します。
- パッチファイルの作成とは併用できません。

### コマンドライン

初回起動後、プロジェクトのフォルダでターミナルを開きます。最初のコマンドで同梱のサンプルを試せます。
ほかの例では `input.mp4` や `movies/` を手元の動画やフォルダに置き換えてください。

```sh
.venv/bin/kukkiri restore docs/media/strawberry.mp4 --model kiyo-v4 -o strawberry-v4.mp4
.venv/bin/kukkiri restore input.mp4 --model kiyo-ltx-v1.2 --max-1080p
.venv/bin/kukkiri restore input.mp4 --save-progress --part-minutes 5 -o restored.mp4
.venv/bin/kukkiri restore input.mp4 -o section.mp4 --start 37:45 --duration 30
.venv/bin/kukkiri restore movies/ -o restored/
```

コマンドラインでモデルを省略すると、アプリの保存設定にかかわらず `kiyo-v4` が使われます。
フォルダを指定するとサブフォルダも検索し、過去のKukkiriの出力は除外します。
処理できないファイルがあっても、残りの動画の処理は続きます。

`--save-progress` を付けた場合は、同じコマンドを再実行すると最後に保存した区間の続きから処理します。
途中データを破棄して最初から処理するときは、同じコマンドに `--restart` を追加します。

動画全体の復元では、出力形式に対応する字幕を引き継ぎます。画像形式の字幕を残すには `-o restored.mkv` を指定します。
区間を指定すると字幕は引き継がれません。MP4では、指定位置より前のキーフレームから始まることがあります。

### 主な設定

| オプション | 効果 |
| --- | --- |
| `--sensitivity high` または `low` | 「検出感度」の「高」は薄いモザイクや小さいモザイクも検出し、「低」は誤検出を抑えます。 |
| `--ltx-strength 0.7` | 細部が不自然なときは「kiyo-ltx の復元強度」を下げます。初期値は1.0、推奨範囲は0.7〜1.2です。 |
| `--ltx-min-size 9` | 動画の高さの9%より小さい領域にはkiyo-v4を使います。「kiyo-ltx の最小領域サイズ」を下げるとLTXが処理する範囲が増え、時間がかかります。 |
| `--keep-fps` | LTXで高フレームレートを維持します。通常は59.94 fpsの動画を29.97 fpsで処理します。 |
| `--codec hevc` | ファイルサイズを抑えるためにHEVCを使います。初期設定は再生互換性の高いH.264です。 |
| `--quality smaller` または `higher` | 出力ビットレートを下げるか上げます。初期値の `same` は元動画のビットレートを目安にします。 |
| `--previews` | 復元前後を並べた透かし入りの短い比較動画を最大3本保存します。 |
| `--patch` | [元動画から復元結果を再作成するための差分](docs/patches.md) も保存します。元の解像度で動画全体を処理する場合に使える試験機能です。 |
| `--skip-check` | 事前確認で復元対象が見つからなくても処理します。 |

`--model` には以前のモデル `kiyo-v3`、`kiyo-ltx-v1`、`kiyo-ltx-v1.1` も指定できます。
[独自の検出モデルやLoRA](docs/weights.md#custom-models) も使用できます。

### モザイクを追加する

```sh
.venv/bin/kukkiri add-mosaic input.mp4
```

kiyo-v4の検出モデルを使い、結果を `input.kukkiri-mosaic.mp4` に保存します。
ブロックの大きさは `--block` でピクセル単位で指定できます。検出漏れが起きることがあるため、共有前に映像全体を確認してください。

## 困ったときは

- **起動できない場合**　`uv`、`ffmpeg`、`ffprobe` がインストールされているか確認します。
  Finderから起動できなければ、プロジェクトのフォルダで `zsh Kukkiri.command` を実行してください。
- **LTXが遅い、またはメモリが足りない場合**　「システムチェック」で環境を確認し、メモリを多く使うアプリを閉じて、短い区間を1080pで試します。
  最初のフレームが出る前でも、ログでブロックごとの進捗を確認できます。メモリが24 GB未満のMacではkiyo-v4を使ってください。
- **ダウンロードに失敗する場合**　空き容量とHugging Faceへの接続を確認します。
  `--weights` でローカルの保存先を指定するか、`HF_ENDPOINT` でミラーを設定できます。
- **処理がスキップされる場合**　モザイクがない動画や、すでに復元された動画は事前確認で除外されます。
  以前の処理で塗りつぶされた細部は元に戻せません。通常の復元では、顔と判定されたモザイクはそのまま残します。

ターミナルでGPUとモデルファイルを確認するには `.venv/bin/kukkiri check --model kiyo-ltx-v1.2` を実行します。
ログは **「ログを保存」** または `~/.cache/kukkiri/logs/` から取得できます。共有前に個人情報が含まれていないか確認してください。
開発元の [ディスカッション](https://github.com/treehog2/kukkiri/discussions) と [不具合報告](https://github.com/treehog2/kukkiri/issues) も参照できます。

## ほかの環境と連携ツール

開発元では [Windows版](docs/windows.md#install)、[Linux版](docs/linux.md#install)、
[Dockerイメージ](docs/linux.md#docker)、[ComfyUI用ノード](https://github.com/treehog2/ComfyUI-kukkiri) も提供しています。
各環境の設定は [WindowsのAMD対応](docs/windows.md#amd-gpus-alpha) と [Linuxの複数GPU設定](docs/linux.md#several-gpus) を参照してください。
Mac版は [VR](docs/vr.md) と [フレーム全体の再描画](docs/kiyo-ltx.md#full-frame) には対応していません。

## ライセンスと謝辞

Copyright © 2026 kukkiri authors. コードとkiyoの重みには [GPL-3.0-only](LICENSE) と
[NVIDIAライブラリに関する追加許諾](LICENSE-EXCEPTION.md) が適用されます。
同梱のBasicVSR++コードは [Apache-2.0](licenses/APACHE-2.0.txt) です。
[第三者の著作物に関する通知](NOTICE.md) と [名称・ロゴの扱い](CONTRIBUTING.md#the-kukkiri-name-and-logo) もご確認ください。

kiyo-ltxの重みには [LTX-2.x Community License](docs/kiyo-ltx.md#licence) が適用されます。
生成結果を公開する前に、利用制限とAI生成であることの表示に関する条件をご確認ください。

[処理の仕組み](docs/how-it-works.md) では、[RF-DETR](https://github.com/roboflow/rf-detr)、
[MMagic](https://github.com/open-mmlab/mmagic) 由来の [BasicVSR++](https://arxiv.org/abs/2104.13371)、
[LTX-2](https://github.com/Lightricks/LTX-2) の役割を説明しています。
開発元の皆さん、[Lada](https://github.com/ladaapp/lada)、テスターのsecretsecretさんに感謝します。
