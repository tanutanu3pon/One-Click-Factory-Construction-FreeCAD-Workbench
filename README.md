# ClickFactory Workbench for FreeCAD

**From rings to roads: 213 one-click tools for [FreeCAD](https://www.freecad.org/). Type the sizes, press the button, and get a real, editable solid.** Free and open source, in English and Japanese.

[日本語](#日本語説明) ・ [Install](#installation) ・ [Videos](https://www.youtube.com/@HoriLab) ・ [What's new](CHANGELOG.md) ・ [Download ZIP](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/archive/refs/heads/main.zip)

<!-- DEMO: 操作のGIF（img/demo.gif）と、印刷した実物の写真（img/printed.jpg）を入れたら、この行と DEMO END の行を消すと表示されます
<p align="center">
  <img src="img/demo.gif" width="560" alt="Making a mug in FreeCAD in 10 seconds">
  <img src="img/printed.jpg" width="280" alt="Parts printed from ClickFactory models">
</p>
DEMO END -->

![213 tools for FreeCAD, from rings to roads](img/title1_en.png)

### See it in action

<table>
<tr>
<td align="center"><a href="https://youtu.be/nrwlkMbbxgI"><img src="https://i.ytimg.com/vi/nrwlkMbbxgI/mqdefault.jpg" width="320" alt="A mug made with Click Factory without drawing a single line"></a><br><sub><b>A mug without drawing a single line</b> (Japanese)</sub></td>
<td align="center"><a href="https://youtu.be/iJF7HywiCrU"><img src="https://i.ytimg.com/vi/iJF7HywiCrU/mqdefault.jpg" width="320" alt="KOTOHORI: modeling in FreeCAD by talking to an AI"></a><br><sub><b>KOTOHORI: model by talking to an AI</b> (Japanese)</sub></td>
</tr>
</table>

### Three workbenches

| Workbench | For |
|---|---|
| **Click Factory** | Jewelry, tableware, tools, fishing gear, 3D printing parts, and export to VR, games and other CAD |
| **Construction** | Retaining walls, box culverts, roads, terrain, earthwork volumes, IFC and LandXML |
| **KOTOHORI** | Building models by talking to an AI: Claude, or Ollama completely offline |

### New in 2026.12.31-1025

- **Real terrain from a map (experimental)**: paste a Google Maps URL, choose the distance and the scale, and get a real mountain or town in Japan.
- **Take your models into games (experimental)**: Fortnite (UEFN), Roblox, Cities: Skylines I & II, Teardown, Unity, Godot and Unreal Engine.
- **Multicolor 3MF** for Bambu Studio and OrcaSlicer, and **SXF** drawings used for public works in Japan (both experimental).
- More than 20 tools corrected so that they give exactly the sizes you enter.

See the [changelog](CHANGELOG.md) for every version.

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
- **Teardown (experimental)**: Writes a mod folder you can play right away, with a material for each part, or a plain .vox file. Not an official Teardown product.
- **Roblox (experimental)**: Writes a GLB for Roblox Studio with colors in a small texture, sizes in studs and every part under the triangle limit. Not an official Roblox product.
- **Unity, Godot & Unreal Engine (experimental)**: OBJ with a setup script for Unity, and GLB for Godot 4 and Unreal Engine 5, with the collision you choose.
- **Cities: Skylines I & II (experimental)**: Writes everything the asset editors need: FBX, texture sets, LOD meshes and settings. Not an official product.
- **Fortnite / UEFN (experimental)**: FBX with an embedded color texture and box collision made from the shape. Not an official Fortnite product.
- **Multicolor 3MF Export (experimental)**: Turns the colors of objects and faces into parts and painted faces for multicolor 3D printing. You choose the filament number of each color and the printed scale.
- **SXF (.sfc / .p21) Import & Export (experimental)**: Reads drawings of Japanese public works at real size, grouped by layer. Writes plans, elevations and three-view drawings with the paper, scale and layer names (such as D-STR) you choose. Compliance with delivery rules is not certified, so check the file before an official delivery.
- **Jw_cad (.jww) Import & Export (experimental)**: Opens Jw_cad drawings directly at real size, without DXF. Writes lines, solids and meshes (plan, front, right side or three views) as a Jw_cad drawing with the paper and scale you choose.
- **VRoid / VRM Import**: Brings VRoid Studio characters (.vrm / .fvp) into FreeCAD as colored meshes.
- **Music**: Playable pan pipes and recorders with lengths and finger holes calculated from the scale, kalimba boxes with a tine cutting table, guitar picks, note name plates for keyboards, and sculptures of recorded sound waves.
- **Art**: Ring and gear rulers that draw flower-like patterns (previewed before creation), stencils with automatic bridges, and 41 plaster-like solids for drawing practice.
- **Presentation & Estimation**: Turntable camera orbit presentation with lighting/palette styling, and weight estimation for precious metals & 3D printing resins.

### 2. Construction (Civil Engineering, Terrain & BIM/CIM)
![Construction Features](img/title3.png)
- **Retaining Walls & Box Culverts**: Continuous generation of uniform-slope or twisted gravity retaining walls, multi-span box culverts with joint fillers, and automatic calculation of concrete volume and formwork surface area.
- **Infrastructure & Site Safety**: Multi-layer road modeling (asphalt, upper/lower base, center lines) with longitudinal slopes, roads that follow any drawn or DXF-imported line (clothoid transitions, superelevation, widening, road marking, cross-section lines with station numbers, quantities), wave-dissipating blocks (Tetrapods), and traffic cones/bars with automatic alignment along curves and closed boundaries.
- **Real Terrain from a Map (experimental)**: Paste a Google Maps URL (or latitude and longitude), set the distance from the center and the scale, and get a printable model, a real-size surface, or a smooth solid you can cut, drill and combine. Elevations come from the Geospatial Information Authority of Japan; places in Japan only. Not for surveying.
- **Terrain & Earthwork Volume**: 3D TIN surface mesh generation from Excel/CSV XYZ coordinates, solid boolean cut/fill volume calculation, and high-speed DEM earthwork calculation with boundary clipping, inpainting, and 7-color LOD heatmaps.
- **Survey Markers**: Survey nails with umbrellas, boundary plates, and boundary stakes.
- **BIM/CIM & Construction 3D Printing**: Standard IFC4 export, LandXML v1.2 / J-LandXML (Plane Rectangular CS Zones 1-19) surface export, and continuous spiral G-code slicing for construction 3D printers, with on-screen dimensions where the path rises to the next layer.
- **Drafting**: Draw lines like in a 2D CAD by typing lengths and angles, with ortho mode, trim, extend, offset and join. The lines can be used for roads and other tools.
- **DWG / DXF**: Import drawings from AutoCAD and others, and save the section lines of a model at a chosen height as a DWG or DXF drawing. DWG needs LibreDWG or ODA File Converter.

### 3. KOTOHORI (Build by Talking to an AI)
![KOTOHORI: tell the AI what you want, get a real solid, and keep it as a button](img/kotohori_en.png)

Type "Make a coaster 90 mm in diameter and 5 mm thick", and the solid appears in FreeCAD as an ordinary, editable model.

- **Claude**: Good for complex shapes and designing together. Needs the Claude desktop app and an internet connection. KOTOHORI registers itself with one button.
- **Ollama (offline)**: Good for simple shapes and data you cannot share. The AI runs only on your computer; the internet is needed only to download a model.
- **My Buttons**: Turns a finished solid into a button. Next time, type the sizes and it is rebuilt without any AI. Buttons are small data files that contain no program code, so they can be shared.
- **Safety**: The link accepts connections only from your own computer, with a new password each time it starts. The AI can use only 16 fixed modeling tools and cannot run code. Each action can be undone with Ctrl+Z.
- **Before you connect**: Connected AI agents act with your full user permissions. KOTOHORI warns you inside FreeCAD and asks you to check two Claude settings before it opens the link: model training off, and computer use off. It cannot limit other tools the AI app may have, such as file access or running code.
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

1. [Download the ZIP](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/archive/refs/heads/main.zip) (or click the `Code` button -> `Download ZIP`), then extract the whole ZIP file.
2. Close FreeCAD and double-click `install.bat` in the extracted folder. It copies the workbench to the `Mod` folder of the newest FreeCAD version you have used (start FreeCAD once beforehand if you have never used it). If a version is already installed there, it is kept as a backup (`Ring_backup_1` in `%APPDATA%\FreeCAD\v26-3`, and so on).
   - Windows may show a blue "Windows protected your PC" screen, because the file was downloaded from the internet. If you downloaded the ZIP from this page, choose **More info** -> **Run anyway**.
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

![FreeCADの213個のツール。指輪も、道路も。](img/title1.png)

### 動画で見る

<table>
<tr>
<td align="center"><a href="https://youtu.be/nrwlkMbbxgI"><img src="https://i.ytimg.com/vi/nrwlkMbbxgI/mqdefault.jpg" width="320" alt="線を1本も描かずにマグカップを作る動画"></a><br><sub><b>線を1本も描かずにマグカップを作る</b></sub></td>
<td align="center"><a href="https://youtu.be/iJF7HywiCrU"><img src="https://i.ytimg.com/vi/iJF7HywiCrU/mqdefault.jpg" width="320" alt="AIと会話しながらモデリングする動画"></a><br><sub><b>AIと会話しながらモデリング（KOTOHORI）</b></sub></td>
</tr>
</table>

ほかの動画は、YouTubeチャンネル [Hori Lab](https://www.youtube.com/@HoriLab) にあります。

### 2026.12.31-1025 の新しい点

- **本物の地形を作る（試験版）**: GoogleマップのURLを貼り、距離と縮尺を決めるだけで、日本の本物の山や町が立体になります。
- **作った物をゲームへ（試験版）**: フォートナイト（UEFN）、Roblox、Cities: Skylines（IとII）、Teardown、Unity・Godot・Unreal Engine
- **色分け3MF**（Bambu Studio・OrcaSlicer用）と、公共工事の図面 **SXF** の読み書き（どちらも試験版）
- 20個以上のツールで、入力したとおりの寸法になるように直しました。

これまでの版は [更新履歴](CHANGELOG.md#更新履歴日本語) にあります。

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
- **Teardown（試験版）**: 部品ごとに材質を選んで、そのまま遊べるMOD一式、またはVOXファイルを書き出し（Teardownの公式製品ではありません）
- **Roblox（試験版）**: 色・大きさ・三角形の数を整えて、Roblox Studio用のGLBを書き出し（Robloxの公式製品ではありません）
- **Unity・Godot・Unreal Engine（試験版）**: Unity用は自動設定スクリプト付きのOBJ、Godot 4とUnreal Engine 5用はGLB。当たり判定の種類も選べます。
- **Cities: Skylines I・II（試験版）**: アセットエディターに必要なFBX・画像一式・LOD・設定ファイルを書き出し（公式製品ではありません）
- **フォートナイト・UEFN（試験版）**: 色の画像と、形から作った当たり判定入りのFBXを書き出し（Fortniteの公式製品ではありません）
- **色分け3MFの書き出し（試験版）**: 物や面に付けた色を、多色の3Dプリント用に、部品と塗りに分けて渡します。色ごとのフィラメントの番号と、印刷する縮尺を選べます。
- **SXF（.sfc・.p21）の読み込みと書き出し（試験版）**: 公共工事の図面を、レイヤごとに分けて実寸で読み込み。平面図・正面図・右側面図・三面図を、用紙・縮尺・レイヤ名（D-STRなど）を選んで書き出し。電子納品の基準に合うことを保証する物ではないので、納品の前に確かめてください。
- **Jw_cad（.jww）の読み込みと書き出し（試験版）**: 図面をDXFに変えずにそのまま実寸で読み込み。線・立体・メッシュ（平面図・正面図・右側面図・三面図）を、用紙と縮尺を選んでJw_cadの図面に書き出し
- **VRoid・VRMの読み込み**: VRoid Studioのキャラクター（.vrm / .fvp）を、色の付いたメッシュとして読み込み
- **音楽**: 音階から長さや指穴の位置を計算した、吹いて鳴らせるパンパイプと縦笛、棒を切る長さの表が付くカリンバ、ギターピック、鍵盤の音名ガイド、録音した音の波のオブジェ
- **アート**: 花のような模様が描ける歯車定規（作る前に模様を確認）、つなぎが自動で入るステンシル、41種類のデッサン用の立体
- **演出・重量試算**: 光源調整・カラーパレット着色・カメラ旋回演出プレゼンター、貴金属および3Dプリント樹脂の重量計算

#### 2. Construction (土木構造物・地形解析・BIM/CIM)
![Construction の機能](img/title3.png)

- **擁壁・ボックスカルバート・数量計算**: 勾配統一/ねじれ変断面の重力式擁壁連続生成、目地材付きボックスカルバート自動割付け、コンクリート体積・型枠面積の自動算出
- **インフラ・保安施設**: 多層構造（舗装・上層/下層路盤・白線）および縦断勾配対応の連続道路生成、描いた線やDXFの線に沿った道路の作成（クロソイド・片勾配・拡幅・白線・横断面の線と測点・数量計算）、消波ブロック（テトラポッド）生成、カラーコーン＆バー作成および線分・閉曲線への自動整列配置
- **本物の地形を作る（試験版）**: GoogleマップのURL（または緯度・経度）を貼り、中心からの距離と縮尺を決めると、本物の山や町が、印刷できる模型、実寸の面、または穴あけや切り取りができるソリッドになります。標高は国土地理院のデータで、日本国内だけに対応しています。測量には使えません
- **地形・切盛土量計算**: Excel/CSVのXYZ座標からの3D地形（TINメッシュ）構築、基準GLソリッド化ブーリアン土量計算、境界クリッピング・欠損補間・7色LODヒートマップ対応の高速DEM土量計算
- **測量・境界標**: 測量鋲と傘、境界プレート、境界杭の作成
- **BIM/CIM出力・建設3Dプリント**: IFC4エクスポート、LandXML v1.2 / J-LandXML（平面直角座標系 第1系～第19系対応）エクスポート、建設3Dプリンター向け完全一筆書きスパイラルGコードスライサー（段が上がる箇所の寸法表示付き）
- **作図**: 長さや角度を打ちながら、2D CADのように線を引く道具。直交モード、トリム、延長、オフセット、結合に対応。描いた線は、道路の作成などに使えます。
- **DWG・DXF**: AutoCADなどの図面の読み込みと、モデルを指定した高さで切った線のDWG・DXFへの書き出し（DWGにはLibreDWGかODA File Converterが必要）

#### 3. KOTOHORI (AIと話して作る)
![KOTOHORI: AIに話すと立体ができ、ボタンにして残せます](img/kotohori_ja.png)

「直径90mm、厚さ5mmのコースターを作って」と書くと、FreeCADに立体ができます。できるのは、あとから寸法を変えられる普通のモデルです。

- **Claude**: 複雑な形や、相談しながらの設計向き。Claudeのパソコン用アプリとインターネットが必要です。登録はボタン1つです。
- **Ollama（オフライン）**: 簡単な形や、外に出せないデータ向き。AIはこのパソコンの中だけで動き、インターネットが必要なのはモデルを入手するときだけです。
- **マイボタン**: できた物をボタンにします。次からは、寸法を入れるだけで、AIなしで作れます。ボタンはプログラムを含まない小さなデータなので、人に配れます。
- **安全のしくみ**: 接続を受けるのは自分のパソコンの中からだけで、合言葉は始めるたびに変わります。AIが使えるのは決められた16個の道具だけで、プログラムは実行できません。操作は1回ごとに Ctrl+Z で戻せます。
- **つなぐ前の確認**: つないだAIアプリは、あなたと同じ権限で動きます。連携を始める前に、FreeCADの中で注意を表示し、Claudeの2つの設定（学習への利用がOFF、パソコンの操作がOFF）の確認をお願いします。AIアプリがほかに持つ道具（ファイルの操作やプログラムの実行など）は、KOTOHORIでは制限できません。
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
1. [最新版のZIP](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/archive/refs/heads/main.zip)をダウンロードし（`Code` ボタンの **Download ZIP** でも同じです）、ZIPファイルをすべて展開します。
2. FreeCADを閉じて、展開したフォルダの中の `install.bat` をダブルクリックします。お使いのFreeCADのうち、一番新しい版の `Mod` フォルダへコピーされます（FreeCADを一度も起動していない場合は、先に一度起動して閉じてください）。すでに入っている場合、前の版は `%APPDATA%\FreeCAD\v26-3` の中の `Ring_backup_1` などに保存されます。
   - インターネットからダウンロードしたファイルのため、「WindowsによってPCが保護されました」という青い画面が出ることがあります。このページからダウンロードしたZIPなら、**詳細情報** → **実行** を選びます。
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

## Feedback / 感想・不具合

- Bugs and requests: [Issues](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/issues) (English or Japanese)
- Show us what you made: [Discussions](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/discussions)
- 不具合や要望はIssuesへ、作品の写真はDiscussionsへ。日本語でどうぞ。


## License

Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)

著作権者: Hori Lab（代表 堀島健司）

This program is free software, licensed under the GNU General Public License version 3 or later (GPL-3.0-or-later), with additional terms under section 7 of that license. It comes with ABSOLUTELY NO WARRANTY.

- Full license text: [LICENSE](LICENSE)
- Additional terms (author attribution, origin, names and trademarks): [ADDITIONAL_TERMS.md](ADDITIONAL_TERMS.md)
- 3D models that you create with this workbench are yours. You may use and sell them freely.
- Exception: models made with "Real Terrain from a Map" contain data from the Geospatial Information Authority of Japan. Follow its terms of use and show the credit. Some uses require an application to the Authority.

QR Code is a registered trademark of DENSO WAVE INCORPORATED. / QRコードは株式会社デンソーウェーブの登録商標です。

本プログラムは GPL-3.0-or-later で提供します。第7条に基づく追加条件（作者名の表示、出どころ、名前と商標の扱い）は [ADDITIONAL_TERMS.md](ADDITIONAL_TERMS.md) をご覧ください。このワークベンチで作成した3Dモデルは、作成した方が自由に利用・販売できます。

ただし、「本物の地形を作る」で作ったモデルには、国土地理院のデータが入っています。国土地理院の利用規約に従い、出典を書いてください。使い方によっては、国土地理院への申請が必要です。

Version 1.1.3 and earlier were released under LGPL-2.1-or-later.

Bundled fonts (M PLUS 1p, Noto Sans JP, Noto Serif JP, Roboto) are licensed under the SIL Open Font License 1.1. See `OFL.txt` in each font folder.
