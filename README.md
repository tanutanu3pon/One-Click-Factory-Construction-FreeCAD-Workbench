# ClickFactory Workbench for FreeCAD

*[日本語の説明はこちら (Click here for Japanese Description)](#-日本語説明)*

A multi-functional 3D modeling extension package for FreeCAD. It provides three workbenches: **"Click Factory"** for jewelry, tableware, and daily goods, **"Construction"** for civil engineering structures, terrain volume analysis, and BIM/CIM exports, and **"KOTOHORI"** for building models by talking to an AI.

Designed for both beginners and professionals, it generates accurate 3D models in seconds through intuitive parametric dialogs.

![ClickFactory Overview](img/title1.png)

---

## What's New in 2027.01.02
- **New workbench: KOTOHORI**. Describe a part in plain words and an AI builds it in FreeCAD. Use the Claude desktop app, or Ollama completely offline. Turn the result into a button and rebuild it in other sizes without any AI.
- **New Music menu**: guitar picks, kalimbas, pan pipes, recorders, keyboard note guides and sound wave art.
- **New Art menu**: spiral pattern rulers, stencils and drawing practice solids.
- **Drafting tools in Construction**: draw lines by typing numbers, and trim, extend, offset and join them.
- **DWG / DXF**: import drawings, and export the lines at any height of a model.

### 2027.01.01
- **Jw_cad (.jww) import and export (experimental)**: opens drawings of Jw_cad, a popular 2D CAD in Japan, directly at real size, and writes plans, elevations and three-view drawings. No DXF needed.
- Three-view drawings also work with free-form surfaces and meshes, such as VRoid characters.

### 2026.12.31
- **Road along a line**: follows any drawn or DXF-imported line, with clothoid transitions, superelevation, widening, road marking and quantities.
- **New Import / Export menu**: VRoid / VRM characters in color, VR (VRChat, cluster, Resonite, Quest browser), other CAD software (STEP for SolidWorks, Fusion 360 and Rhinoceros; STEP and board outline DXF for KiCad), and Minecraft on a PC (experimental).
- Undo now takes back a whole operation in one step in 9 more tools.
- The category buttons move to a second row by themselves when the window is narrow.

### 2026.12.30
- New tools: braille plates, QR code plates, survey markers, rulers & triangular scales, and photo to 3D scan (experimental).
- 45 tools that create several parts now put them in one Part container. Thanks to SedatK for the suggestion.
- The G-code slicer shows dimensions where the path rises to the next layer.

---

## Features & Capabilities

### 1. Click Factory (Jewelry, Tableware & Daily Goods)
![Click Factory Features](img/title2.png)
- **Jewelry & Ring Design**: Precision ring generation based on JIS sizes, custom cross-sections, polygon diamond creation, side-fit boolean setting, and inner-wall variable-pitch engraving (Japanese, English, Numbers).
- **3D Text, Stamps & Image Modeling**: Multi-line 3D text/nameplates with die-cut bases, traditional Japanese seals & stamps (`Inkan`) from text or images, color image K-Means 3D segmentation, auto-traced cookie cutters, braille plates with JIS T 0921 dimensions (Japanese kana / uncontracted English), and QR code plates.
- **Tableware & Kitchen Items**: Customizable mugs, wavy teacups, sake cups, wine glasses, bowls/plates, spoons, forks, chopsticks, chopstick rests, patterned coasters, and 3D-printable assembly pizza cutters.
- **Daily Goods, Desk & Mechanical Parts**: Gap-fit storage boxes with drop-proof lids, battery holders (D/AA/AAA), S-hooks, clothing buttons, card stands, receipt spikes, spiral vases, packaging bounding-box calculators, and planetary gears with live animation control.
- **Charms, Nature & Fishing Gear**: Magatama beads, water drops, crescents, 3D hearts, stars, acorns, flowers/petals, pill bugs (`Dangomushi`), slimes, spine-curve 3D fish, trout spoon lures, and watertight hollow fishing floats (`Uki`).
- **Measuring & 3D Scan (experimental)**: Rulers and triangular scales in any length, and a rough outer shape of a small object carved from phone photos taken on a cutting mat with a printed grid (140 x 210 mm frame). Holes, dents and fine details are not reproduced.
- **Import & Export (VR)**: One-click export for VRChat (OBJ for Unity), cluster, Resonite (GLB), and the Quest browser (a single HTML file with a built-in WebXR viewer; walk on your own road at real size).
- **Other CAD Software**: STEP with colors for SolidWorks, Fusion 360 and Rhinoceros, plus STEP and board outline DXF for KiCad.
- **Minecraft (experimental)**: Turns your models into blocks and exports files for Java and Bedrock (Windows) that build them with one command. Not an official Minecraft product.
- **Jw_cad (.jww) Import & Export (experimental)**: Opens Jw_cad drawings directly at real size, without DXF. Writes lines, solids and meshes (plan, front, right side or three views) as a Jw_cad drawing with the paper and scale you choose.
- **VRoid / VRM Import**: Brings VRoid Studio characters (.vrm / .fvp) into FreeCAD as colored meshes.
- **Music**: Playable pan pipes and recorders with lengths and finger holes calculated from the scale, kalimba boxes with a tine cutting table, guitar picks, note name plates for keyboards, and sculptures of recorded sound waves.
- **Art**: Ring and gear rulers that draw flower-like patterns (previewed before creation), stencils with automatic bridges, and 41 plaster-like solids for drawing practice.
- **Presentation & Estimation**: Turntable camera orbit presentation with lighting/palette styling, and weight estimation for precious metals & 3D printing resins.

### 2. Construction (Civil Engineering, Terrain & BIM/CIM)
![Construction Features](img/title3.png)
- **Retaining Walls & Box Culverts**: Continuous generation of uniform-slope or twisted gravity retaining walls, multi-span box culverts with joint fillers, and automatic calculation of concrete volume and formwork surface area.
- **Infrastructure & Site Safety**: Multi-layer road modeling (asphalt, upper/lower base, center lines) with longitudinal slopes, roads that follow any drawn or DXF-imported line (clothoid transitions, superelevation, widening, road marking, quantities), wave-dissipating blocks (Tetrapods), and traffic cones/bars with automatic alignment along curves and closed boundaries.
- **Terrain & Earthwork Volume**: 3D TIN surface mesh generation from Excel/CSV XYZ coordinates, solid boolean cut/fill volume calculation, and high-speed DEM earthwork calculation with boundary clipping, inpainting, and 7-color LOD heatmaps.
- **Survey Markers**: Survey nails with umbrellas, boundary plates, and boundary stakes.
- **BIM/CIM & Construction 3D Printing**: Standard IFC4 export, LandXML v1.2 / J-LandXML (Plane Rectangular CS Zones 1-19) surface export, and continuous spiral G-code slicing for construction 3D printers, with on-screen dimensions where the path rises to the next layer.
- **Drafting**: Draw lines like in a 2D CAD by typing lengths and angles, with ortho mode, trim, extend, offset and join. The lines can be used for roads and other tools.
- **DWG / DXF**: Import drawings from AutoCAD and others, and save the section lines of a model at a chosen height as a DWG or DXF drawing. DWG needs LibreDWG or ODA File Converter.

### 3. KOTOHORI (Build by Talking to an AI)
Type "Make a coaster 90 mm in diameter and 5 mm thick", and the solid appears in FreeCAD as an ordinary, editable model.

- **Claude**: Good for complex shapes and designing together. Needs the Claude desktop app and an internet connection. KOTOHORI registers itself with one button.
- **Ollama (offline)**: Good for simple shapes and data you cannot share. The AI runs only on your computer; the internet is needed only to download a model.
- **My Buttons**: Turns a finished solid into a button. Next time, type the sizes and it is rebuilt without any AI. Buttons are small data files that contain no program code, so they can be shared.
- **Safety**: The link accepts connections only from your own computer, with a new password each time it starts. The AI can use only 16 fixed modeling tools and cannot run code. Each action can be undone with Ctrl+Z.
- **Self-Test**: Builds shapes with known volumes to check that everything works.

When you use Claude, model names, sizes and images of the view are sent to Claude. AI can make mistakes, so check sizes and strength before you make the part. KOTOHORI is an independent project and is not affiliated with Anthropic, Ollama or the FreeCAD project.

---

## Highlights
- **Bilingual UI (Japanese & English)**: Automatically adapts to FreeCAD's language preference.
- **One-Click Dependency Installer**: Automatically prompts and installs optional Python libraries (`opencv-python-headless`, `scipy`, `numpy`) into FreeCAD when needed.
- **Stable Execution**: Built-in progress bar management and transaction error recovery prevent UI freezes during heavy loft and boolean operations.

---

## Installation

### Addon Manager (recommended: Windows, macOS, Linux)

1. In FreeCAD, open *Edit* -> *Preferences* -> *Addon Manager* -> *Addon Manager Options* (on macOS: *FreeCAD* -> *Preferences*).
2. Under **Custom repositories**, press the green **+** button, enter the following, and press **OK**:
   - Repository URL: `https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench`
   - Branch: `main`
3. Open *Tools* -> *Addon Manager*, search for **ClickFactory**, and press **Install**.
4. Restart FreeCAD. **"Click Factory"**, **"Construction"** and **"KOTOHORI"** will appear in the workbench selector. Later updates can also be installed from the Addon Manager.

If you installed an earlier version with `install.bat` or by hand, remove the `Ring` folder from the `Mod` folder first. Two copies must not be installed at the same time.

### Windows (easy install)

1. Click the `Code` button -> `Download ZIP`, then extract the whole ZIP file.
2. Close FreeCAD and double-click `install.bat` in the extracted folder. It copies the workbench to the `Mod` folder of the newest FreeCAD version you have used (start FreeCAD once beforehand if you have never used it). If a version is already installed there, it is kept as a backup (`Ring_backup_1` in `%APPDATA%\FreeCAD\v26-3`, and so on).
3. Start FreeCAD. **"Click Factory"**, **"Construction"** and **"KOTOHORI"** will appear in the workbench selector dropdown menu.

### Manual install (Windows, macOS, Linux)

1. Download this repository as a ZIP file (click the `Code` button -> `Download ZIP`) or clone it via `git clone`.
2. Extract the archive, rename the folder that contains `InitGui.py` to `Ring`, and place it into your FreeCAD `Mod` directory:
   - **Windows**: `%APPDATA%\FreeCAD\v26-3\Mod\` (or `C:\Users\<Username>\AppData\Roaming\FreeCAD\v26-3\Mod\`)
   - **macOS**: `~/Library/Application Support/FreeCAD/v26-3/Mod/`
   - **Linux**: `~/.local/share/FreeCAD/v26-3/Mod/`
   - Create the `Mod` folder if it does not exist. These paths are for FreeCAD 26.3. For another version, change `v26-3` (for example, `v1-1` for FreeCAD 1.1). FreeCAD 1.1.1 or later is required.
   - If the workbenches do not appear, enter `FreeCAD.getUserAppDataDir()` in FreeCAD's Python console (*View* -> *Panels* -> *Python console*) and use the `Mod` folder inside the folder it shows.
3. Restart FreeCAD. **"Click Factory"**, **"Construction"** and **"KOTOHORI"** will appear in the workbench selector dropdown menu.

---

## 日本語説明

FreeCAD向けの多機能3Dモデリング拡張パッケージです。ジュエリー・食器・生活雑貨を作成する **「Click Factory」** 、土木構造物・地形土量解析・BIM/CIM出力を行う **「Construction」**、AIと話してモデルを作る **「KOTOHORI」** の3つのワークベンチが含まれています。

初心者から実務者まで、ダイアログからのパラメータ入力だけで実用的な3Dモデルを短時間で正確に生成できます。

![ClickFactory 全体紹介](img/title1.png)

### 2027.01.02 の新しい点
- **新しいワークベンチ「KOTOHORI」**: 作りたい物を言葉で伝えると、AIがFreeCADで形にします。Claudeのパソコン用アプリか、完全オフラインのOllamaが使えます。できた物は「ボタン」にして、次からはAIなしで、寸法を入れるだけで作れます。
- **「音楽」メニューを新設**: ギターピック、カリンバ、パンパイプ、縦笛、鍵盤の音名ガイド、音の波のオブジェ
- **「アート」メニューを新設**: 模様が描ける歯車定規、ステンシル（型紙）、デッサン用の立体
- **Constructionに作図の道具を追加**: 数値を打って線を引き、トリム・延長・オフセット・結合ができます。
- **DWG・DXF**: 図面の読み込みと、モデルを指定した高さで切った線の書き出し

### 2027.01.01 の新しい点
- **Jw_cad（.jww）の読み込みと書き出し（試験版）**: DXFに変えずに、図面を実寸でそのまま読み込み。平面図・正面図・右側面図・三面図をJw_cadの図面として書き出し
- 三面図は、滑らかな曲面の物や、VRoidのキャラクターなどのメッシュにも対応しました。

### 2026.12.31 の新しい点
- **線に沿って道路を作成**: 描いた線やDXFの線に沿った道路。クロソイド曲線・片勾配・拡幅・白線・数量計算に対応しました。
- **「読込・書出」メニューを新設**: VRoid・VRMのキャラクターを色付きで読み込み、VR（VRChat・cluster・Resonite・Questのブラウザー）、ほかのCAD（SolidWorks・Fusion 360・ライノセラス用のSTEP、KiCad用のSTEPと基板外形DXF）、パソコン版マインクラフト（試験版）への書き出し
- さらに9個のツールで、「元に戻す」1回で作業をまとめて取り消せるようにしました。
- 画面の幅が狭いとき、分類のボタンが自動で2段に並ぶようにしました。

### 2026.12.30 の新しい点
- 新しいツール: 点字プレート、QRコードプレート、測量鋲・境界標、定規・三角スケール、写真から3Dスキャン（試験版）
- 複数の部品ができる45個のツールで、部品を1つのPart（入れ物）にまとめるようにしました（SedatKさんのご提案）。
- Gコードスライサーに、段が上がる箇所の寸法を表示するようにしました。

### 主な機能

#### 1. Click Factory (ジュエリー・食器・生活雑貨)
![Click Factory の機能](img/title2.png)

- **指輪・ジュエリー設計**: JIS規格（号数）・断面指定のリング生成、多角形ダイヤモンド作成、リング側面への自動フィット減算結合、リング内壁への可変ピッチ文字刻印（日本語・英数字）
- **3Dテキスト・印鑑・画像造形**: フォントプレビュー＆ダイカット台座対応の3D文字・銘板作成、文字/画像からの印鑑・持ち手付きスタンプ作成、カラー画像の色別3Dセグメント成形、画像からのクッキー型枠自動トレース、JIS T 0921の寸法に合わせた点字プレート作成（かな・数字・英字）、QRコードプレート作成
- **食器・キッチン用品**: マグカップ・湯呑み・おちょこ・ワイングラス、茶碗・お皿、スプーン、フォーク、お箸、箸置き、模様入りコースター、3Dプリント組立対応ピザカッター
- **生活雑貨・デスク・機構パーツ**: 落ちないふた付き隙間収納ケース、電池ボックス（単1/単3/単4）、S字フック、服飾ボタン、カードスタンド、レシート刺し、スパイラル壺、梱包外包体積計算、アニメーション制御付き遊星ギア
- **チャーム・自然・釣具モデル**: 勾玉、水滴、三日月、立体ハート、立体星、どんぐり、花びら・花、ダンゴムシ、スライム、背骨ラインからの魚類3D生成、トラウト用スプーンルアー、水密中空ウキ（浮き）
- **計測・3Dスキャン（試験版）**: 長さを自由に決められる定規・三角スケール、方眼付きカッティングマット（枠140×210mm）の上でスマホ撮影した写真からの、小物の大まかな外形づくり（穴・くぼみ・細かい凹凸は再現できません）
- **読込・書出（VR）**: VRChat（Unity用のOBJ）・cluster・Resonite（GLB）・Questのブラウザー（HTML 1つ。作った道路の上を実物大で歩けます）へのワンクリック書き出し
- **ほかのCADへの書き出し**: SolidWorks・Fusion 360・ライノセラス用の色付きSTEP、KiCad用のSTEPと基板外形DXF
- **マインクラフト（試験版）**: 作った物をブロックに置き換え、Java版・統合版（Windows）で命令1つで建てられるファイルを書き出し（Minecraftの公式製品ではありません）
- **Jw_cad（.jww）の読み込みと書き出し（試験版）**: 図面をDXFに変えずにそのまま実寸で読み込み。線・立体・メッシュ（平面図・正面図・右側面図・三面図）を、用紙と縮尺を選んでJw_cadの図面に書き出し
- **VRoid・VRMの読み込み**: VRoid Studioのキャラクター（.vrm / .fvp）を、色の付いたメッシュとして読み込み
- **音楽**: 音階から長さや指穴の位置を計算した、吹いて鳴らせるパンパイプと縦笛、棒を切る長さの表が付くカリンバ、ギターピック、鍵盤の音名ガイド、録音した音の波のオブジェ
- **アート**: 花のような模様が描ける歯車定規（作る前に模様を確認）、つなぎが自動で入るステンシル、41種類のデッサン用の立体
- **演出・重量試算**: 光源調整・カラーパレット着色・カメラ旋回演出プレゼンター、貴金属および3Dプリント樹脂の重量計算

#### 2. Construction (土木構造物・地形解析・BIM/CIM)
![Construction の機能](img/title3.png)

- **擁壁・ボックスカルバート・数量計算**: 勾配統一/ねじれ変断面の重力式擁壁連続生成、目地材付きボックスカルバート自動割付け、コンクリート体積・型枠面積の自動算出
- **インフラ・保安施設**: 多層構造（舗装・上層/下層路盤・白線）および縦断勾配対応の連続道路生成、描いた線やDXFの線に沿った道路の作成（クロソイド・片勾配・拡幅・白線・数量計算）、消波ブロック（テトラポッド）生成、カラーコーン＆バー作成および線分・閉曲線への自動整列配置
- **地形・切盛土量計算**: Excel/CSVのXYZ座標からの3D地形（TINメッシュ）構築、基準GLソリッド化ブーリアン土量計算、境界クリッピング・欠損補間・7色LODヒートマップ対応の高速DEM土量計算
- **測量・境界標**: 測量鋲と傘、境界プレート、境界杭の作成
- **BIM/CIM出力・建設3Dプリント**: IFC4エクスポート、LandXML v1.2 / J-LandXML（平面直角座標系 第1系～第19系対応）エクスポート、建設3Dプリンター向け完全一筆書きスパイラルGコードスライサー（段が上がる箇所の寸法表示付き）
- **作図**: 長さや角度を打ちながら、2D CADのように線を引く道具。直交モード、トリム、延長、オフセット、結合に対応。描いた線は、道路の作成などに使えます。
- **DWG・DXF**: AutoCADなどの図面の読み込みと、モデルを指定した高さで切った線のDWG・DXFへの書き出し（DWGにはLibreDWGかODA File Converterが必要）

#### 3. KOTOHORI (AIと話して作る)
「直径90mm、厚さ5mmのコースターを作って」と書くと、FreeCADに立体ができます。できるのは、あとから寸法を変えられる普通のモデルです。

- **Claude**: 複雑な形や、相談しながらの設計向き。Claudeのパソコン用アプリとインターネットが必要です。登録はボタン1つです。
- **Ollama（オフライン）**: 簡単な形や、外に出せないデータ向き。AIはこのパソコンの中だけで動き、インターネットが必要なのはモデルを入手するときだけです。
- **マイボタン**: できた物をボタンにします。次からは、寸法を入れるだけで、AIなしで作れます。ボタンはプログラムを含まない小さなデータなので、人に配れます。
- **安全のしくみ**: 接続を受けるのは自分のパソコンの中からだけで、合言葉は始めるたびに変わります。AIが使えるのは決められた16個の道具だけで、プログラムは実行できません。操作は1回ごとに Ctrl+Z で戻せます。
- **自己診断**: 体積の分かっている形を作り、正しく動くか確かめます。

Claudeを使うと、モデルの名前、寸法、画面の画像がClaudeへ送られます。AIは間違えることがあるため、作る前に寸法と強さを確かめてください。KOTOHORIは個人の開発で、Anthropic、Ollama、FreeCADプロジェクトとは関係ありません。

### 特徴
- **日英バイリンガル対応**: FreeCAD本体の言語設定に合わせて日本語・英語表示を自動適用します。
- **不足ライブラリのワンクリック導入**: 画像処理（OpenCV）や地形補間（SciPy）が必要なツールでは、未導入時にダイアログから自動インストールが可能です。
- **高耐久な処理と保護機構**: 重いブーリアン演算やロフト処理中も画面フリーズを防ぎ、エラー時のトランザクション復旧を自動で行います。

### インストール方法

#### アドオンマネージャー（おすすめ。Windows・macOS・Linux）
1. FreeCADの「編集」→「設定」→「アドオンマネージャー」（Addon Manager Options）を開きます。
2. **Custom repositories（カスタムリポジトリ）** の緑の **＋** を押し、次の2つを入力して **OK** を押します。
   - Repository URL: `https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench`
   - Branch: `main`
3. 「ツール」→「アドオンマネージャー」を開き、**ClickFactory** を探して **インストール** を押します。
4. FreeCADを再起動すると、ワークベンチ選択メニューに **「Click Factory」**、**「Construction」**、**「KOTOHORI」** が追加されます。以後の更新も、アドオンマネージャーからできます。

以前に `install.bat` や手動で入れた方は、先に `Mod` フォルダの中の `Ring` フォルダを取り除いてください。2つ同時には入れられません。

#### Windows（かんたんインストール）
1. `Code` ボタンから **Download ZIP** を選び、ZIPファイルをすべて展開します。
2. FreeCADを閉じて、展開したフォルダの中の `install.bat` をダブルクリックします。お使いのFreeCADのうち、一番新しい版の `Mod` フォルダへコピーされます（FreeCADを一度も起動していない場合は、先に一度起動して閉じてください）。すでに入っている場合、前の版は `%APPDATA%\FreeCAD\v26-3` の中の `Ring_backup_1` などに保存されます。
3. FreeCADを起動すると、ワークベンチ選択メニューに **「Click Factory」**、**「Construction」**、**「KOTOHORI」** が追加されます。

#### 手動インストール（Windows・macOS・Linux）
1. 本リポジトリの `Code` ボタンから **Download ZIP** を選択するか、`git clone` でダウンロードします。
2. 解凍し、`InitGui.py` が入っているフォルダの名前を `Ring` に変えて、FreeCAD の `Mod` ディレクトリへ配置します。
   - **Windows**: `%APPDATA%\FreeCAD\v26-3\Mod\`（`C:\Users\<ユーザー名>\AppData\Roaming\FreeCAD\v26-3\Mod\`）
   - **macOS**: `~/Library/Application Support/FreeCAD/v26-3/Mod/`
   - **Linux**: `~/.local/share/FreeCAD/v26-3/Mod/`
   - `Mod` フォルダがない場合は作成してください。上記は FreeCAD 26.3 の場所です。ほかの版では `v26-3` の部分を読み替えてください（FreeCAD 1.1 なら `v1-1`）。FreeCAD 1.1.1 以上が必要です。
   - ワークベンチが表示されない場合は、FreeCADのPythonコンソール（「表示」→「パネル」→「Pythonコンソール」）に `FreeCAD.getUserAppDataDir()` と入力し、表示されたフォルダの中の `Mod` に配置してください。
3. FreeCADを再起動すると、ワークベンチ選択メニューに **「Click Factory」**、**「Construction」**、**「KOTOHORI」** が追加されます。

---

## License

Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)

著作権者: Hori Lab（代表 堀島健司）

This program is free software, licensed under the GNU General Public License version 3 or later (GPL-3.0-or-later), with additional terms under section 7 of that license. It comes with ABSOLUTELY NO WARRANTY.

- Full license text: [LICENSE](LICENSE)
- Additional terms (author attribution, origin, names and trademarks): [ADDITIONAL_TERMS.md](ADDITIONAL_TERMS.md)
- 3D models that you create with this workbench are yours. You may use and sell them freely.

QR Code is a registered trademark of DENSO WAVE INCORPORATED. / QRコードは株式会社デンソーウェーブの登録商標です。

本プログラムは GPL-3.0-or-later で提供します。第7条に基づく追加条件（作者名の表示、出どころ、名前と商標の扱い）は [ADDITIONAL_TERMS.md](ADDITIONAL_TERMS.md) をご覧ください。このワークベンチで作成した3Dモデルは、作成した方が自由に利用・販売できます。

Version 1.1.3 and earlier were released under LGPL-2.1-or-later.

Bundled fonts (M PLUS 1p, Noto Sans JP, Noto Serif JP, Roboto) are licensed under the SIL Open Font License 1.1. See `OFL.txt` in each font folder.
