# Changelog

*[日本語の更新履歴はこちら](#更新履歴日本語)*

From `2026.12.31-0708` on, the version is the date of release in Japan time (`2027.01.15`). If that date is already used by another version, the time follows: `2027.01.15-0904` is 9:04. Older versions keep the number they were published with, so `2027.01.02` below is older than `2026.12.31-0708`. The latest version is always here: [Download ZIP](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/archive/refs/heads/main.zip).

## English

### 2026.12.31-1025
- **Real terrain from a map (experimental)**: paste a Google Maps URL, or type a latitude and longitude, then choose the distance from the center and the scale (or the finished width). Makes a printable model with a base, a real-size surface for roads and earthwork, or a smooth solid that you can cut, drill and combine. Elevations are downloaded from the Geospatial Information Authority of Japan. Places in Japan only.
- **Road along a line**: cross-section lines at any interval, and station numbers (No.1+5.5 or 0+025.5) to the left of each line. Both can be switched off, or hidden later in the model tree. Station coordinates are stored in the road properties.

### 2026.12.31-0753
- **KOTOHORI**: before the link opens, FreeCAD now warns that connected AI agents act with your full user permissions, lists two Claude settings to check (model training off, computer use off), and asks for your consent.

### 2026.12.31-0731
- **Libraries declared**: the Addon Manager now checks for NumPy and SciPy when you install or update, and offers to install them if they are missing.
- Clearer installation guide, and license notices in the KOTOHORI icons.

### 2026.12.31-0708
- **Multicolor 3MF export (experimental)**: colors of objects and faces become filament (AMS) numbers in Bambu Studio and OrcaSlicer.
- **SXF import and export (experimental)**: reads and writes .sfc and .p21, the drawing formats used for public works deliveries in Japan.
- **Smash It in Teardown (experimental)**: turns a model into 10 cm voxels with real materials (concrete, wood, glass, metal and more) and writes a ready-to-play Teardown mod, or a .vox file for MagicaVoxel and other software.
- **Roblox export (experimental)**: a GLB file with the colors and the size (28 cm = 1 stud) ready for Roblox Studio. Large models are divided to stay under the triangle limit.
- **Unity, Godot and Unreal Engine export (experimental)**: real size, colors and collision (none, exact, simple or a moving object) set up for each engine.
- **Cities: Skylines export (experimental)**: buildings and props for both games, with FBX files, textures and lighter versions for the distance.
- **Fortnite (UEFN) export (experimental)**: an FBX in centimeters with colors and collision that keeps holes open.
- **Many corrections**: ring sizes, sinker weights, JIS keyways, LandXML, and more than 20 other tools now give the sizes you enter.

### 2027.01.02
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

## 更新履歴（日本語）

`2026.12.31-0708` から、版の番号は公開した日です（`2027.01.15`）。その日付の番号がすでに使われているときは、うしろに時刻を付けます。`2027.01.15-0904` は9時4分です。それより前の版は公開したときの番号のままなので、下の `2027.01.02` は `2026.12.31-0708` より古い版です。最新版は、いつでも [ZIPでダウンロード](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/archive/refs/heads/main.zip) できます。

### 2026.12.31-1025
- **本物の地形を作る（試験版）**: GoogleマップのURLか緯度・経度を入れ、中心からの距離と縮尺（またはできあがりの幅）を決めると、本物の地形ができます。底の付いた印刷用の模型と、道路や土量計算に使える実寸の面、穴あけや切り取りができるソリッドから選べます。標高は国土地理院からダウンロードします。日本国内だけに対応しています。
- **線に沿って道路を作成**: 好きな間隔で横断面の線を入れ、その左横に測点（No.1+5.5 または 0+025.5）を書けるようにしました。どちらも入れない設定にでき、作った後もモデル一覧で表示・非表示を切り替えられます。測点の座標は、道路のプロパティに残ります。

### 2026.12.31-0753
- **KOTOHORI**: 連携を始める前に、つないだAIアプリが利用者と同じ権限で動くことと、確認してほしいClaudeの設定（学習への利用がOFF、パソコンの操作がOFF）を表示し、同意を確かめるようにしました。

### 2026.12.31-0731
- **使っているライブラリの宣言**: アドオンマネージャーで入れるときや更新するときに、NumPyとSciPyがあるか確かめ、足りなければ導入を案内します。
- インストールの説明を分かりやすくし、KOTOHORIのアイコンにライセンス表記を入れました。

### 2026.12.31-0708
- **色分け3MFの書き出し（試験版）**: 物や面の色を、Bambu StudioやOrcaSlicerのフィラメント（AMS）の番号にして渡します。
- **SXFの読み込みと書き出し（試験版）**: 公共工事の電子納品で使う図面（.sfc・.p21）を読み書きします。
- **Teardownで壊して遊ぶ（試験版）**: 作った物を10cmのマスに置き換え、コンクリート・木・ガラス・金属などの材質を付けて、そのまま遊べるTeardownのMODにします。MagicaVoxelなどで使えるVOXファイルだけの書き出しもできます。
- **Robloxに書き出す（試験版）**: 色と大きさ（28cm=1スタッド）を合わせたGLBを、Roblox Studioで読み込めます。細かい形は、三角形の上限に収まるように自動で分けます。
- **ゲーム制作ソフトに書き出す（試験版）**: Unity・Godot・Unreal Engine用に、大きさ・色・当たり判定（なし・形どおり・かんたん・物理で動く）を整えて渡します。
- **Cities: Skylinesに書き出す（試験版）**: 街づくりゲーム（IとII）の建物・小物として、FBX・画像・遠くから見たとき用の軽い形をまとめて作ります。
- **フォートナイト（UEFN）に書き出す（試験版）**: 色と当たり判定を付けたFBXを作ります。穴を通れる当たり判定も、自動で作れます。
- **多数の修正**: 指輪の号数、オモリの重さ、JISキー溝、LandXMLなど、20個以上のツールで、入力したとおりの寸法になるように直しました。

### 2027.01.02
- **新しいワークベンチ「KOTOHORI」**: 作りたい物を言葉で伝えると、AIがFreeCADで形にします。Claudeのパソコン用アプリか、完全オフラインのOllamaが使えます。できた物は「ボタン」にして、次からはAIなしで、寸法を入れるだけで作れます。
- **「音楽」メニューを新設**: ギターピック、カリンバ、パンパイプ、縦笛、鍵盤の音名ガイド、音の波のオブジェ
- **「アート」メニューを新設**: 模様が描ける歯車定規、ステンシル（型紙）、デッサン用の立体
- **Constructionに作図の道具を追加**: 数値を打って線を引き、トリム・延長・オフセット・結合ができます。
- **DWG・DXF**: 図面の読み込みと、モデルを指定した高さで切った線の書き出し

### 2027.01.01
- **Jw_cad（.jww）の読み込みと書き出し（試験版）**: DXFに変えずに、図面を実寸でそのまま読み込み。平面図・正面図・右側面図・三面図をJw_cadの図面として書き出し
- 三面図は、滑らかな曲面の物や、VRoidのキャラクターなどのメッシュにも対応しました。

### 2026.12.31
- **線に沿って道路を作成**: 描いた線やDXFの線に沿った道路。クロソイド曲線・片勾配・拡幅・白線・数量計算に対応しました。
- **「読込・書出」メニューを新設**: VRoid・VRMのキャラクターを色付きで読み込み、VR（VRChat・cluster・Resonite・Questのブラウザー）、ほかのCAD（SolidWorks・Fusion 360・ライノセラス用のSTEP、KiCad用のSTEPと基板外形DXF）、パソコン版マインクラフト（試験版）への書き出し
- さらに9個のツールで、「元に戻す」1回で作業をまとめて取り消せるようにしました。
- 画面の幅が狭いとき、分類のボタンが自動で2段に並ぶようにしました。

### 2026.12.30
- 新しいツール: 点字プレート、QRコードプレート、測量鋲・境界標、定規・三角スケール、写真から3Dスキャン（試験版）
- 複数の部品ができる45個のツールで、部品を1つのPart（入れ物）にまとめるようにしました（SedatKさんのご提案）。
- Gコードスライサーに、段が上がる箇所の寸法を表示するようにしました。
