# ClickFactory Workbench for FreeCAD

**From rings to roads: 414 one-click tools for [FreeCAD](https://www.freecad.org/). Type the sizes, press the button, and get a real, editable solid.** Free and open source, in English and Japanese.

[日本語](#日本語説明) ・ [Install](#installation) ・ [Videos](https://www.youtube.com/@HoriLab) ・ [What's new](CHANGELOG.md) ・ [Download ZIP](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/releases/latest)

<!-- DEMO: 操作のGIF（img/demo.gif）と、印刷した実物の写真（img/printed.jpg）を入れたら、この行と DEMO END の行を消すと表示されます
<p align="center">
  <img src="img/demo.gif" width="560" alt="Making a mug in FreeCAD in 10 seconds">
  <img src="img/printed.jpg" width="280" alt="Parts printed from ClickFactory models">
</p>
DEMO END -->

![414 tools for FreeCAD, from rings to roads](img/title1_en.png)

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

### New in 2027.01.02-1817

- **For surveying and road work**: distances and angles for total stations, and road heights every meter from station heights.
- **For water mains**: thrust block design from the pressure, pipe size and soil.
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
- **Earrings & Lockets**: Pairs of earring charms (hoop, drop, flower, hexagon, leaf and fan) with a jump ring hole or a pad for glue-on findings, and hinged photo lockets (round, oval, heart, rounded square) with engraved lids.
- **Studs**: Pyramid, spike, dome, star, heart and other studs for leather and cloth, fastened with prongs, screws, rivets, glue, thread or an earring post.
- **Round Brilliant Cut**: The same 57 or 58 facets as a real stone, with adjustable table and angles, seven gemstones and the carat weight.
- **3D Text, Stamps & Image Modeling**: Multi-line 3D text/nameplates with die-cut bases, traditional Japanese seals & stamps (`Inkan`) from text or images, color image K-Means 3D segmentation, auto-traced cookie cutters, braille plates with JIS T 0921 dimensions (Japanese kana / uncontracted English), QR code plates, price tag stands with changeable numbers, 3D business cards with a QR code, stands for business cards and leaflets up to A4, and Greek letters (tags, ornaments, a chart of all 24).
- **Hollow Out Text**: Click a face of solid text and set the depth and wall thickness to hollow out the letters.
- **Tableware & Kitchen Items**: Customizable mugs, wavy teacups, sake cups, wine glasses, 15 kinds of bowls and plates (rice, soup, small, donburi, ramen and matcha bowls, soy sauce dishes, square plates and more), spoons (regular, baby, Chinese soup and ice cream), forks (regular, baby and cake), chopsticks, chopstick rests, patterned coasters, and 3D-printable assembly pizza cutters.
- **Kitchen Helpers**: A stand that holds a nearly empty mayonnaise bottle upside down, and egg trays for the refrigerator in any number, stackable up to four layers.
- **Noodle Maker**: A screw press with six dies that squeezes out noodles when you turn the handle, for play dough or (in food-safe material) for cooking, with a Play button that shows the noodles coming out.
- **Takoyaki Pan**: A real pan to be made in cast iron or aluminum (with weight, batter and casting shrinkage), or a printable pretend-play set with takoyaki, picks and a boat plate.
- **Chocolates**: 14 designs (hearts, cat, bear, paw, gem cuts, gear, star, rose, swirl, chrysanthemum, gift box and bars with your own text) for a chocolate 3D printer, or as a master for making a food-grade silicone mold on a regular printer.
- **Vegetables & Fruit**: 10 vegetables and 11 kinds of fruit for display or play, from eggplant and peas in a pod to pineapple and melon.
- **Kitchen Helpers**: Sponge holders, and a squeezer that empties food pouches, with a cutter to open them.
- **Aquarium**: Vented cases for air pumps, fish houses (cottage, cave, pipes, castle) with openings sized to your fish, hose joints (reducers, elbows, tees, wyes, crosses, manifolds, plugs) for six hose sizes or your own, ball check valves, a fish feeder dial (by hand or motor), a wheel turned by bubbles, a fish training set (hoops, slalom, soccer goal), and a stand for a "sky tank" where fish swim above the water surface.
- **Pets**: Slow feeders, tilted bowls and raised stands for dogs, cats, rabbits, hamsters and birds, treat balls, roly-poly toys and foraging trays, hamster wheels, tunnels, bird swings and ladders, poop bag holders, food scoops and combs.
- **Plant Pots**: Round, square, hexagonal and long planters in Japanese sizes 3 to 10, with ribs, facets or a twist, and a saucer, side slits, a self-watering tank or hanging holes. Shows the soil volume and the weight after watering.
- **Gardening**: Plant labels, seedling trays, seed spacing plates, dibbers, mini scoops and forks, soil sieves, watering spikes and shower heads for plastic bottles, trellises, plant clips, garden stake connectors (for mini greenhouses), pot feet, hanging pot holders and flower bed edging that bends at the joints.
- **Medical & Daily Living Aids**: Pill organizers with a separate case for each day, blister pill poppers, eye drop guides, tube squeezers, thick grips for cutlery and pens, key turners, door knob levers, sock aids, button hooks, cane holders, peg boards for finger exercises, face shield frames, test tube racks, mask cases and ear guards. None of them is a medical device.
- **Stationery & Measuring**: Pencil extenders (clamp ring, push-in, joiner), paper clips (classic, picture, label and U clips), pen and pencil caps, slope rulers for earthwork and roofs (set square, drawing fan, plumb-line gauge), and protractors with survey bearings.
- **Lures**: Topwater lures (popper, pencil bait, darter, propeller bait, crawler, cicada), lipless and sinking lures (vibration, sinking pencil, tail spinner, banana plug), minnows, crankbaits, jointed lures and squid jigs. The new ones place the weights and estimate whether the lure floats.
- **Beauty**: Lipstick stands, makeup brush stands and drying stands, nail polish racks, sponge stands, makeup palettes, cotton pad dispensers, eyebrow stencils, hair tie stands, hair rollers, ponytail cuffs, hair dryer holders, mirror stands, draining soap dishes and bath bomb molds.
- **Finishing Tools**: Sealant spatulas (flat, round, slanted, stepped, corner card, offset) in sets of up to six widths, and plastic plaster trowels in seven types (square, pool, pointed, notched, inside and outside corner, jointing) that share one slide-on handle.
- **Daily Goods, Desk & Mechanical Parts**: Gap-fit storage boxes with drop-proof lids, battery holders (D/AA/AAA), S-hooks, clothing buttons, a cylinder puzzle box that opens only when you solve its maze, card stands, receipt spikes, spiral vases, packaging bounding-box calculators, and planetary gears with live animation control.
- **Machine Parts**: Meshing spur gear pairs, timing belt pulleys (GT2, HTD 5M, T2.5, T5, XL), shaft couplings (sleeve, clamp, Oldham, jaw), disc cams, ratchets, Geneva drives, bearing blocks, and M6 to M24 bolts and nuts with real threads. Planetary gears, ball bearings, rack and pinion, impellers and motor mounts too.
- **Eye Bolts & Wave Washers**: Eye bolts and eye nuts (JIS, M6 to M64) with rated loads, and wave washers for screws and bearings with an estimate of the spring force.
- **U-Bolts, Wing Nuts & Springs**: U-bolts in round, square and V shapes, wing nuts and bolts, and compression, extension, torsion, conical, disc, spiral and leaf springs with an estimate of the spring rate.
- **Crown Gears & Internal Gears**: Calculated tooth shapes that mesh with the spur gears.
- **Drill Bits**: 31 diameters for metal, wood and masonry with round, hex and SDS-plus shanks (for display).
- **Charms, Nature & Fishing Gear**: Magatama beads, water drops, crescents, 3D hearts, stars, acorns, flowers/petals, pill bugs (`Dangomushi`), slimes, spine-curve 3D fish, trout spoon lures, and watertight hollow fishing floats (`Uki`).
- **Caterpillars**: Chubby, swallowtail, inchworm and hairy caterpillars, and a wiggly one whose segments move as printed.
- **Honeycomb Cross-Section**: The inside of a honeybee comb with honey and larvae, and a hornet nest cut in half.
- **Books, Doors & Daily Goods**: Page holders, bookends and reading stands, hands-free door openers, tape dispensers, toilet brush cases, cord bands, tie pins, clock dials and crystal ball stands.
- **Models**: Tires and wheels, NACA airplane wings (solid or ribs and spars), propellers and ship hulls. Shows the stall speed and whether the hull floats.
- **Cosplay & Sports**: Cat and rabbit ear headbands, a squeaky toy hammer with bellows, and shoelace locks.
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
- **LandXML / J-LandXML Import (experimental)**: Reads surfaces, alignments (lines, arcs, clothoids), vertical profiles, cross sections and points. Draws station marks and can build the design surface through the cross sections.
- **Point Cloud Import (experimental)**: Turns LAS, LAZ or text point clouds from drones and laser surveys into a ground surface for the earthwork tools, with a rough filter for trees and buildings. LAZ installs a small helper library once.
- **PLATEAU Import (experimental)**: Paste a Google Maps URL to get real buildings, bridges, roads and ground from Japan's official 3D city models, or open a downloaded .zip or .gml. Show the credit "3D city models by Project PLATEAU, MLIT Japan" when you publish the model.
- LandXML, SIMA, point clouds and PLATEAU can be lined up on the same survey coordinates.
- **SIMA (.sim) Import**: Draws the points, names, lots and routes of Japanese survey files. The total station, site area, terrain and road height tools read SIMA too.
- **SXF (.sfc / .p21) Import & Export (experimental)**: Reads drawings of Japanese public works at real size, grouped by layer. Writes plans, elevations and three-view drawings with the paper, scale and layer names (such as D-STR) you choose. Compliance with delivery rules is not certified, so check the file before an official delivery.
- **Jw_cad (.jww) Import & Export (experimental)**: Opens Jw_cad drawings directly at real size, without DXF. Writes lines, solids and meshes (plan, front, right side or three views) as a Jw_cad drawing with the paper and scale you choose.
- **VRoid / VRM Import**: Brings VRoid Studio characters (.vrm / .fvp) into FreeCAD as colored meshes.
- **Music**: Playable pan pipes and recorders with lengths and finger holes calculated from the scale, kalimba boxes with a tine cutting table, guitar picks, note name plates for keyboards, sculptures of recorded sound waves, a hand-cranked music box for your own tune, kazoo, slide whistle, water bird whistle, ratchet noisemaker and rain stick.
- **Art**: Ring and gear rulers that draw flower-like patterns (previewed before creation), stencils with automatic bridges, 41 plaster-like solids for drawing practice, a geared drawing machine with a preview of its pattern, a 3D zoetrope that comes alive on video, text that changes with the viewing side, and modeling tools for clay (spatulas, sticks, combs, loops, rolling pins and stamps) sized for children or adults.
- **Presentation & Estimation**: Turntable camera orbit presentation with lighting/palette styling, and weight estimation for precious metals & 3D printing resins.

### 2. Construction (Civil Engineering, Terrain & BIM/CIM)
![Construction Features](img/title3.png)
- **Railway Track**: Conventional lines, private railways (1,435 / 1,067 / 1,372 / 762 mm), Shinkansen (ballasted or slab track) and trams, laid along any straight or curved line. With rails, sleepers, fasteners, ballast, cant and transition curves, single or double track, plus rail weight, sleeper count, ballast volume and an Excel export.
- **Tunnels**: Mountain (NATM horseshoe), straight-wall arch, shield and cut-and-cover tunnels along any straight or curved line, with simple portals. Gives the excavation volume in place and loose, truck loads, and quantities of lining, shotcrete, rock bolts and steel arches, with an Excel export. Cut-and-cover excavation can follow a terrain in the drawing. For planning; a qualified engineer must design the supports.
- **Retaining Walls & Box Culverts**: Continuous generation of uniform-slope or twisted gravity retaining walls, multi-span box culverts with joint fillers, and automatic calculation of concrete volume and formwork surface area.
- **Thrust Blocks for Water Mains**: Enter the pressure, pipe size, bend angle, cover and soil, and get the thrust, the smallest block that passes sliding, uplift and ground pressure checks, a 3D model, and a calculation report in Excel. Bends, tees, dead ends, reducers, closed valves and vertical bends. A second tool handles steps, under-crossings and over-crossings, sizing a block for every vertical bend at once.
- **Site Tests**: Sand replacement test (JIS A 1214) for soil density and degree of compaction with pass/fail checks, and aggregate moisture by pan drying (JIS A 1125) with concrete batch correction. Print a blank form in Excel, fill it in on site, and import it.
- **Infrastructure & Site Safety**: Multi-layer road modeling (asphalt, upper/lower base, center lines) with longitudinal slopes, roads that follow any drawn or DXF-imported line (clothoid transitions, superelevation, widening, road marking, cross-section lines with station numbers, quantities), four-legged wave-dissipating blocks, and traffic cones/bars with automatic alignment along curves and closed boundaries.
- **Road Heights (Vertical Profile)**: Enter station numbers and heights, and get the road height every meter, with parabolic vertical curves at crests and sags, checks against the Japanese road standard for the design speed, edge heights, an Excel list and a profile drawing. "Road Along a Line" can use the saved profile.
- **Real Terrain from a Map (experimental)**: Paste a Google Maps URL (or latitude and longitude), set the distance from the center and the scale, and get a printable model, a real-size surface, or a smooth solid you can cut, drill and combine. Elevations come from the Geospatial Information Authority of Japan; places in Japan only. Not for surveying.
- **Total Station Setout**: Click the station, the backsight and any number of targets in a drawing (or import CSV, Excel or SIMA coordinates) to get distances and clockwise angles, corrected for map scale and elevation. The correction can come from a Japanese prefecture, a Google Maps location anywhere in the world, or the grid coordinates themselves. Export an A4 field sheet to Excel, then import your measured values to get coordinates and offsets from the design.
- **Terrain & Earthwork Volume**: 3D TIN surface mesh generation from Excel/CSV XYZ coordinates, solid boolean cut/fill volume calculation, and high-speed DEM earthwork calculation with boundary clipping, inpainting, and 7-color LOD heatmaps.
- **Survey Markers**: Survey nails with umbrellas, boundary plates, and boundary stakes.
- **[Pictures of all 414 tools](CompletedImages/README.md)**: see what each button makes.
- **L-shaped Retaining Walls**: L, reverse L and inverted T walls, precast or cast in place, along a line with mitered corners. Weep holes and bedding included. Exports quantities, layout and a stability guide to Excel.
- **Kenchi Block Walls**: 11 block types (rectangular, square, hexagonal, large) in diagonal or level bond, with a 1:0.3 to 1:0.5 or custom batter. The footing is shaped to match the batter. Core, backing, backfill, cap and weep pipes are included, and quantities go to Excel.
- **Stone Masonry Walls**: 15 stone types from dressed kenchi stone to cobbles and field stone, mortared or dry, in diagonal, level or random bond.
- **Concrete Block Fences**: Lay concrete blocks on a line you have drawn. Choose the block, courses, bond, rebar, cap, footing and buttresses. Follows corners, curves and slopes, checks the Japanese size rules for block fences, and exports quantities with a rebar list to Excel.
- **Block Retaining Walls**: Form block walls with an L, reverse L or inverted T base, weep pipes and drainage stone. Calculates overturning, sliding, bearing pressure and the strength of the rebar and concrete, with an optional earthquake case, finds sizes that pass, and exports the calculation to Excel. For planning; a qualified engineer must verify the design.
- **Manholes**: 8 precast sizes (600 to 2200 mm and oval) or cast in place. Enter the depth and the parts are chosen so that no pipe hole hits a joint. Up to four pipes at any angle, curved benching, drop pipes, steps, cover and base. Quantities, part levels and invert levels go to Excel.
- **Catch Basins**: Nine kinds (square, curb inlet, round, infiltration, channeled, deep with step irons, precast, four-way, open) with pipes, ditches and side inlets on any side. Concrete, formwork, crushed stone, excavation and backfill go to Excel.
- **Concrete Stairs**: Straight, U-turn and spiral stairs with handrails. Shows the concrete volume and checks the sizes against the Japanese building code.
- **Roadside Gutters**: U-gutters (JIS sizes), variable-slope gutters and cast-in-place gutters, with concrete covers, gratings and base. Shows quantities and flow capacity.
- **Pipes & Fittings**: Straight pipes, double flanged pipes, flanges, tees, crosses, wyes, reducers and bends in steel, stainless, ductile iron, PVC and PE, plus concrete pipes. Pick a nominal size and the JIS sizes are filled in. Flanges in 5K, 7.5K, 10K, 16K and 20K with gaskets and bolts. Shows the mass.
- **Pipe Supports**: U-bolts, U-bands, saddles, wall bands, hanger bands and support blocks sized for the pipe.
- **Concrete Inserts & Nails**: Six types of inserts (formwork, steel deck, insulation, ceramic, skirted, anchor bar) and eleven types of nails.
- **Concrete Anchors**: Pin-drive, drop-in, wedge and adhesive anchors, and cast-in L, J and plate bolts, with drill sizes and an estimate of concrete cone failure.
- **Tactile Paving**: Warning and guide tiles laid out in straight, corner, T, crossing and in-front-of-crossing patterns.
- **Batter Boards**: From the road center line, planned heights and existing ground (typed, a terrain model, or SIMA points), get cut or fill, slope tops and toes, stake positions, board heights and marks for every station. Creates stakes and boards in 3D, a field sheet in Excel and a SIMA file.
- **Plank Retaining Wall**: Posts and horizontal planks sized from the height, soil and load. Exports a quantity table and a calculation sheet to Excel.
- **Site Offices, Toilets and Safety Facilities**: 26 offices, shelters and storage units, 10 portable toilets, and 77 fences, barricades, gates, lights, notice boards, waste containers and more. Edit the size and options, turn the preview, and place them at points or along lines. Exports a schedule to Excel.
- **Signs**: 305 signs in 12 groups: construction notices, arrow boards and detours, keep out, safety, waste, legal notices, Japanese road signs, and traffic mirrors. Edit the text, choose a stand, tubes or a pole, and place them at points or along a line. Exports full-size SVG files for printing and a sign schedule. Pictograms are simplified, not the official artwork.
- **Trench Shoring**: Sheets, walers and struts, or a drag box, along a trench line. Checks every digging stage and sizes the members for trenches up to about 3 m. Exports a calculation report and quantities. For planning; a qualified engineer must verify the design.
- **Large Sandbags**: Stack bulk bags along a line with your choice of bag, soil, slope and tiers. On curves, dimension lines show how far to shift each bag. Soil volume and bag counts export to Excel.
- **Road Intersections**: Select crossing or connected lines and get a crossroads, T-junction or Y-junction. Pick the class from the Japanese Road Structure Ordinance, then set corner cuts, right-turn and left-turn lanes, slip lanes with triangular islands, crosswalks, stop lines, lane arrows, zebra hatching, medians, sidewalks and traffic signals by number. Values outside the standard are pointed out.
- **Road Kerbs & Gutter Apron**: Kerb blocks with driveways and curves, and the concrete apron in front with joints and inlets. Shows quantities.
- **Wheel Stops, Bollards & Lane Delineators**: Parking stops, posts that keep cars out, and the orange posts at the center of roads.
- **Utility Poles & Bus Stops**: Poles with transformer, wires and guy wires, and bus stops with your own stop name, shelter and benches.
- **Street Lights**: Eight types (straight arm, curved pole, two arms, globe, old style, bollard, solar, and security light on a utility pole), lined up at the spacing you choose.
- **Park Equipment**: Swings, slides, sandboxes, jungle gyms, horizontal bars, seesaws and monkey bars, each in several types, with the safety zone and a check for gaps that could trap a head.
- **Vehicle Swept Path**: Wheel tracks and swept area for 24 vehicles, from taxis and buses to semitrailers and cranes. Set the entry angle, speed, steering and reversing, preview the drive, and check the clearance to curbs and buildings.
- **Scaffolding**: Frame scaffolds along a line, with frames run through the corners and straight tubes and planks only between frames, stairs, guardrails, toe boards, wall ties and raking struts, plus a quantity list in Excel. The top level and end guardrails are planned and counted separately, dimensions can be added, and single parts can be erased by double-clicking. Brackets with planks and catch fans can be added at any height.
- **Pipe Guards**: Guard pipes (12 types of Gp-C, B and A), crossing barriers, fall prevention railings, arch barriers and scaffold tube fences along any line, with counts, mass and footing concrete in Excel. A guide to shape and quantity; performance is not checked.
- **Guardrails**: W-beam guardrails (Gr-C, B, A and SC, in soil or concrete) along any line, bending with curves. Curved end pieces, beams on both sides, and a list of posts, beams and mass in Excel. A guide to shape and quantity; performance is not checked.
- **Chain-Link Fences**: Mesh fences 1200 to 3000 mm high along any line, with diamond or grid mesh, a gate, barbed wire arms and footings. Lists posts, mesh area, rails and concrete in Excel. Wind loads are not calculated.
- **BIM/CIM & Construction 3D Printing**: Standard IFC4 export, LandXML v1.2 / J-LandXML (Plane Rectangular CS Zones 1-19) surface export, and continuous spiral G-code slicing for construction 3D printers, with on-screen dimensions where the path rises to the next layer.
- **Drafting**: Draw lines like in a 2D CAD by typing lengths and angles, with ortho mode, trim, extend, offset and join. Draw circles, ellipses and arcs. Move, copy and mirror solids or lines. Copy items in a grid, in concentric circles or along a curve, mark changes with revision clouds, and add speech bubbles, leaders and numbered circles in any font. The lines can be used for roads and other tools.
- **DWG / DXF**: Import drawings from AutoCAD and others, and save the section lines of a model at a chosen height as a DWG or DXF drawing. DWG needs LibreDWG or ODA File Converter.

### 3. KOTOHORI (Build by Talking to an AI)
![KOTOHORI: tell the AI what you want, get a real solid, and keep it as a button](img/kotohori_en.png)

Type "Make a coaster 90 mm in diameter and 5 mm thick", and the solid appears in FreeCAD as an ordinary, editable model.

- **Claude**: Good for complex shapes and designing together. Needs the Claude desktop app and an internet connection. KOTOHORI registers itself with one button.
- **Ollama (offline)**: Good for simple shapes and data you cannot share. The AI runs only on your computer; the internet is needed only to download a model.
- **My Buttons**: Turns a finished solid into a button. Next time, type the sizes and it is rebuilt without any AI. Buttons are small data files that contain no program code, so they can be shared. You can keep named sets of sizes, resize what a button made, go back to earlier versions, sort buttons with groups and search, put favorites on the toolbar, and save them all to one file.
- **Safety**: The link accepts connections only from your own computer, with a new password each time it starts. The AI can use only 17 fixed modeling tools and cannot run code. Each action can be undone with Ctrl+Z.
- **Before you connect**: Connected AI agents act with your full user permissions. KOTOHORI warns you inside FreeCAD and asks you to check two Claude settings before it opens the link: model training off, and computer use off. It cannot limit other tools the AI app may have, such as file access or running code.
- **Self-Test**: Builds shapes with known volumes to check that everything works.

When you use Claude, model names, sizes and images of the view are sent to Claude. AI can make mistakes, so check sizes and strength before you make the part. KOTOHORI is an independent project and is not affiliated with Anthropic, Ollama or the FreeCAD project.

---

## Highlights
- **Seven languages**: Japanese, English, German, French, Italian, Spanish and Russian. Follows FreeCAD's language preference.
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

1. Open the [latest release](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/releases/latest), download `ClickFactory-....zip` under **Assets** at the bottom of the page, then extract the whole ZIP file.
2. Close FreeCAD and double-click `install.bat` in the extracted folder. It copies the workbench to the `Mod` folder of the newest FreeCAD version you have used (start FreeCAD once beforehand if you have never used it). If a version is already installed there, it is kept as a backup (`Ring_backup_1` in `%APPDATA%\FreeCAD\v26-3`, and so on).
   - Windows may show a blue "Windows protected your PC" screen, because the file was downloaded from the internet. If you downloaded the ZIP from that release page, choose **More info** -> **Run anyway**.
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

![FreeCADの414個のツール。指輪も、道路も。](img/title1.png)

### 動画で見る

<table>
<tr>
<td align="center"><a href="https://youtu.be/nrwlkMbbxgI"><img src="https://i.ytimg.com/vi/nrwlkMbbxgI/mqdefault.jpg" width="320" alt="線を1本も描かずにマグカップを作る動画"></a><br><sub><b>線を1本も描かずにマグカップを作る</b></sub></td>
<td align="center"><a href="https://youtu.be/iJF7HywiCrU"><img src="https://i.ytimg.com/vi/iJF7HywiCrU/mqdefault.jpg" width="320" alt="AIと会話しながらモデリングする動画"></a><br><sub><b>AIと会話しながらモデリング（KOTOHORI）</b></sub></td>
</tr>
</table>

ほかの動画は、YouTubeチャンネル [Hori Lab](https://www.youtube.com/@HoriLab) にあります。

### 2027.01.02-1817 の新しい点

- **測量と道路の計算**: 光波測距儀の距離と夾角、測点の高さから1 mごとの道路の高さを計算します。
- **上水の配管**: 水圧と管の太さから、スラストブロックの大きさを計算します。
- **本物の地形を作る（試験版）**: GoogleマップのURLを貼り、距離と縮尺を決めるだけで、日本の本物の山や町が立体になります。
- **作った物をゲームへ（試験版）**: フォートナイト（UEFN）、Roblox、Cities: Skylines（IとII）、Teardown、Unity・Godot・Unreal Engine
- **色分け3MF**（Bambu Studio・OrcaSlicer用）と、公共工事の図面 **SXF** の読み書き（どちらも試験版）
- 20個以上のツールで、入力したとおりの寸法になるように直しました。

これまでの版は [更新履歴](CHANGELOG.md#更新履歴日本語) にあります。

### 主な機能

#### 1. Click Factory (ジュエリー・食器・生活雑貨)
![Click Factory の機能](img/title2.png)

- **指輪・ジュエリー設計**: JIS規格（号数）・断面指定のリング生成、多角形ダイヤモンド作成、リング側面への自動フィット減算結合、リング内壁への可変ピッチ文字刻印（日本語・英数字）
- **ピアス・ロケット**: フープ・しずく・花・六角・葉・扇のピアスやイヤリングの飾り（丸カンで下げる型と、裏に金具を貼る型）、写真を入れて開け閉めできるロケットペンダント（丸・だ円・ハート・四角、ふたに文字）
- **スタッズ**: 革や布に付ける飾りびょう。ピラミッド・スパイク・丸・星・ハートなど10の形と、つめ・ねじ・カシメ・接着・縫い穴・ピアスの留め方
- **ブリリアンカット**: 本物と同じ 57～58 面。テーブルの大きさと角度を変えられ、7種類の宝石とカラット数が出ます
- **3Dテキスト・印鑑・画像造形**: フォントプレビュー＆ダイカット台座対応の3D文字・銘板作成、文字/画像からの印鑑・持ち手付きスタンプ作成、カラー画像の色別3Dセグメント成形、画像からのクッキー型枠自動トレース、JIS T 0921の寸法に合わせた点字プレート作成（かな・数字・英字）、QRコードプレート作成、値札立て（数字のこまを差し替え・税込み計算）、QRコード入りの立体の名刺、名刺・チラシ立て（A4まで、段と列を増やせる）、ギリシャ文字（名札・置物・24文字の一覧・こま）
- **文字のくり抜き**: 作った文字の面をクリックし、深さと壁の厚みを決めて、中をくり抜きます
- **食器・キッチン用品**: マグカップ・湯呑み・おちょこ・ワイングラス、茶碗・鉢・お皿（小鉢、醤油皿、どんぶり、ラーメン鉢、抹茶碗、とんすい、角皿など15種類）、スプーン（ふつう・赤ちゃん用・レンゲ・アイス用）、フォーク（ふつう・赤ちゃん用・ケーキ用）、お箸、箸置き、模様入りコースター、3Dプリント組立対応ピザカッター
- **チョコレート**: ハート・ねこ・くま・肉球・宝石カット・歯車・星・バラ・うずまき・菊・リボンの箱・板チョコ（文字入りも）の14種類。チョコレート用の3Dプリンターで作る形と、食品用シリコーンの型を作るための原型
- **野菜・フルーツ**: なす・トマト・ネギ・さや付きのえんどう豆など野菜10種類と、ぶどう・バナナ・パイナップル・メロンなどフルーツ11種類
- **台所の道具**: スポンジ入れと、レトルト袋を絞り切る道具（口を切るカッター付き）
- **台所の便利グッズ**: 残りが少なくなったマヨネーズをさかさまに立てる台と、冷蔵庫の中で卵を受ける台（数は自由、4段まで重ねられます）
- **製麺機**: ハンドルを回すと麺が出てくる、ねじ式の製麺機（口金は6種類）。粘土遊び用と、食品に使える材料で作る調理用があり、再生ボタンで麺が出てくる様子を見られます
- **たこ焼き器**: 鋳鉄かアルミで作ってもらう本物の形（重さ・生地の量・鋳物の縮みしろ）と、たこ焼き・ピック・舟皿の付いた、印刷して遊ぶおままごとセット
- **熱帯魚・アクアリウム**: 熱を逃がす穴の付いた空気入れ（エアーポンプ）のケース、魚の大きさに出入口を合わせる隠れ家（おうち・どうくつ・土管・お城）、ホースのつなぎ手（レデューサー・L形・T形・Y形・十字・多分岐・止め栓。ホース6種類か自由な寸法）、玉でふさぐ逆止弁、えさやりダイヤル（手回し・モーター）、泡で回る水車、魚の芸の練習セット（輪くぐり・スラローム・サッカーゴール）、魚が水面より上まで泳ぐ「空中水槽」の台
- **ペット**: 犬・猫・うさぎ・ハムスター・小鳥の食器（早食い防止・傾いた皿・名前を彫れる台）、おやつボール・起き上がりこぼし・手さぐりトレー、回し車・トンネル・ブランコ・はしご、ふん袋のケース・フードスクープ・くし
- **植木鉢**: 丸・四角・六角・長いプランターを、3号から10号までの大きさで作れます。縦リブ・ダイヤ・ねじりの模様、水受け皿、スリット、底面給水のタンク、吊り下げ穴も選べ、土の量と水やり後の重さも出ます。
- **ガーデニング**: 植物ラベル、育苗トレー、種まき板、穴あけ棒、ミニスコップ・フォーク・土入れ、土ふるい、ペットボトルを使う水やりスパイクとじょうろの口、トレリス、茎クリップ、支柱のつなぎ（ミニ温室の角など）、鉢の足（ねこの足も）、壁掛け鉢ホルダー、つなげて曲げられる花壇の柵。
- **医療・毎日の動作を助ける道具**: 薬のケース（1日分ずつ取り外せます）、錠剤の押し出し器、目薬の補助具、チューブ絞り、スプーンやペンの太い柄、鍵回し、ドアノブのレバー、靴下の補助具、ボタンかけの補助具、杖ホルダー、指先の運動に使うペグボード、フェイスシールドの枠、試験管立て、マスクケース、イヤーガード。どれも医療機器ではありません。
- **文房具・計測**: 鉛筆の補助軸（輪で締める・差し込む・2本つなぐ）、クリップ（ゼム・絵の形・名札付き・U字）、ペンと鉛筆のキャップ、勾配定規（のり面・屋根・％。三角定規、線を引く扇形、糸とおもりで測る型）、分度器（測量の方位角にも対応）
- **ルアー**: トップウォーター（ポッパー・ペンシルベイト・ダーター・スイッシャー・ノイジー・セミ）、バイブレーション・シンキングペンシル・スピンテール・バナナ形、ミノー、クランク、ジョイント、エギ。トップウォーターと沈むルアーは、おもりの位置と浮き沈みも計算
- **美容**: 口紅スタンド、メイクブラシ立て、ブラシ乾燥スタンド、マニキュア棚、スポンジ・パフスタンド、メイクパレット、コットンケース、眉テンプレート、ヘアゴムスタンド、ヘアカーラー、ヘアカフス、ドライヤーホルダー、鏡スタンド、水の切れる石けん置き、バスボムの型。
- **仕上げの工具**: シーリング用のヘラ（平・丸・斜め・段付き・隅用・曲がり）を、幅を変えて最大6本まとめて作れます。左官用のプラスチックのこては7種類（角・プール・剣先・くし・入隅・出隅・目地）で、柄は差し込み式で使い回せます。
- **生活雑貨・デスク・機構パーツ**: 落ちないふた付き隙間収納ケース、電池ボックス（単1/単3/単4）、S字フック、服飾ボタン、迷路を解かないと開かないからくり箱、カードスタンド、レシート刺し、スパイラル壺、梱包外包体積計算、アニメーション制御付き遊星ギア
- **機械部品**: かみ合う平歯車の組、タイミングプーリー（GT2・HTD 5M・T2.5・T5・XL）、軸継手（筒形・割り締め形・オルダム形・かみ合い形）、円板カム、ラチェット、ゼネバ機構、軸受台、本物のねじ山つきのボルト・ナット（M6～M24）。遊星歯車・玉軸受・ラックとピニオン・インペラー・モーター台も作れます。
- **アイボルト・ウェーブワッシャー**: JISの寸法と使用荷重の出るアイボルト（M6～M64）とアイナット、ねじやベアリングに合う波形の座金（ばねの強さのめやす付き）
- **Uボルト・蝶ナット・ばね**: 丸形・角形・V形のUボルト、蝶ナットと蝶ボルト、圧縮・引張り・ねじり・円すい・皿・うず巻き・重ね板のばね（ばねの強さのめやす付き）
- **クラウンギア・内歯車**: 平歯車とかみ合う歯の形を計算します
- **ドリルビット**: 31種類の径。鉄工用・木工用・コンクリート用、丸軸・六角軸・SDSプラス（形を見せるための模型）
- **チャーム・自然・釣具モデル**: 勾玉、水滴、三日月、立体ハート、立体星、どんぐり、花びら・花、ダンゴムシ、スライム、背骨ラインからの魚類3D生成、トラウト用スプーンルアー、水密中空ウキ（浮き）
- **芋虫**: いもむし・アゲハの幼虫・しゃくとり虫・毛虫と、印刷したまま節が動く、くねくね芋虫
- **ハチの巣の断面**: ハチミツや幼虫の入ったミツバチの巣板と、半分に切ったスズメバチの巣
- **本・ドア・生活の道具**: ブックホルダー、ブックスタンド、ドアオープナー、セロハンテープ台、トイレブラシケース、コードバンド、ネクタイピン、時計の文字盤、水晶玉のスタンド
- **模型**: タイヤとホイール、NACA 翼型の飛行機の翼（詰まった翼・リブと棒の骨組み）、プロペラ、船体。失速する速さや、浮くかどうかも出ます
- **コスプレ・スポーツ**: 猫耳・ウサギ耳のカチューシャ、じゃばら付きのピコピコハンマー、靴ひもを止める道具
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
- **LandXML・J-LandXMLの読み込み（試験版）**: 面、中心線（直線・円・クロソイド）、縦断、横断面、座標点を読みます。測点のしるしを描き、横断面をつないで設計の面も作れます。
- **点群の読み込み（試験版）**: ドローンやレーザー測量の LAS・LAZ・テキストを間引いて、土量計算に使える地形の面にします。木や建物もおおまかに取り除きます。LAZは、初めの1回だけ小さな部品を入れます。
- **PLATEAUの読み込み（試験版）**: GoogleマップのURLを貼ると、国土交通省の3D都市モデルから、本物の建物・橋・道路・地形を読み込みます。ダウンロード済みの .zip・.gml も開けます。作った物を公開するときは「国土交通省 Project PLATEAU の3D都市モデル」と出典を書いてください。
- LandXML・SIMA・点群・PLATEAUは、同じ測量座標で位置を合わせて重ねられます。
- **SIMA（.sim）の読み込み**: 測量データの点・点名・画地・路線を図面に描きます。光波測距儀・面積・地形・道路の高さのツールも、SIMAを直接読めます。
- **SXF（.sfc・.p21）の読み込みと書き出し（試験版）**: 公共工事の図面を、レイヤごとに分けて実寸で読み込み。平面図・正面図・右側面図・三面図を、用紙・縮尺・レイヤ名（D-STRなど）を選んで書き出し。電子納品の基準に合うことを保証する物ではないので、納品の前に確かめてください。
- **Jw_cad（.jww）の読み込みと書き出し（試験版）**: 図面をDXFに変えずにそのまま実寸で読み込み。線・立体・メッシュ（平面図・正面図・右側面図・三面図）を、用紙と縮尺を選んでJw_cadの図面に書き出し
- **VRoid・VRMの読み込み**: VRoid Studioのキャラクター（.vrm / .fvp）を、色の付いたメッシュとして読み込み
- **音楽**: 音階から長さや指穴の位置を計算した、吹いて鳴らせるパンパイプと縦笛、棒を切る長さの表が付くカリンバ、ギターピック、鍵盤の音名ガイド、録音した音の波のオブジェ、好きな曲を鳴らす手回しオルゴール、カズー、スライドホイッスル、小鳥の水笛、ガラガラ（ラチェット）、レインスティック
- **アート**: 花のような模様が描ける歯車定規（作る前に模様を確認）、つなぎが自動で入るステンシル、41種類のデッサン用の立体、描ける模様を先に見られるお絵かきマシン、動画に撮ると模型が動いて見える円盤（立体ゾートロープ）、見る向きで変わる文字、子どもの手に合う粘土の道具（ヘラ・棒・くし・輪・のばし棒・スタンプ）
- **演出・重量試算**: 光源調整・カラーパレット着色・カメラ旋回演出プレゼンター、貴金属および3Dプリント樹脂の重量計算

#### 2. Construction (土木構造物・地形解析・BIM/CIM)
![Construction の機能](img/title3.png)

- **軌道（線路）**: 在来線、私鉄（軌間 1,435・1,067・1,372・762 mm）、新幹線（バラスト軌道・スラブ軌道）、路面電車の線路を、直線やカーブに沿って作ります。レール、枕木、締結装置、砂利の道床、カント、緩和曲線付きで、単線と複線を選べます。レールの重さ・枕木の数・道床の量を出し、エクセルに保存できます。
- **トンネル**: 山岳（NATM・馬蹄形）、壁がまっすぐなアーチ形、シールド、開削の4種類を、直線やカーブに沿って作ります。簡単な坑門付き。掘る土の量（地山・ほぐれた土）、ダンプの台数、覆工・吹付け・ロックボルト・鋼アーチの数量を出し、エクセルに保存できます。開削は、図面の地形に合わせて土量を計算できます。計画の目安なので、支保は専門の技術者の設計が要ります
- **擁壁・ボックスカルバート・数量計算**: 勾配統一/ねじれ変断面の重力式擁壁連続生成、目地材付きボックスカルバート自動割付け、コンクリート体積・型枠面積の自動算出
- **スラストブロックの計算（上水の配管）**: 水圧・管の太さ・曲がる角度・土被り・土の種類を入れると、水が管を押す力と、滑り・浮き上がり・沈下を満たす一番小さいコンクリートの大きさが出ます。曲管・T字管・栓・片落管・仕切弁・上下の曲管に対応し、立体とExcelの計算書も作れます。段差・伏せ越し・上越しなど、縦に曲がりが続く配管をまとめて計算するツールもあります。
- **現場の試験の計算**: 砂置換法（JIS A 1214）の土の密度・締固め度と合否、フライパン法（JIS A 1125）の骨材の含水率・表面水率と、コンクリートの現場配合への直しに対応します。現場で書くExcelの用紙を作り、書いた用紙をそのまま読み込めます。
- **[全部のボタンの完成イメージ](CompletedImages/README.md)**: 414個のボタンでできる物を、絵で見られます。
- **L形擁壁**: L形・逆L形・逆T形の擁壁を、プレキャストか現場打ちで線に沿って並べます。角は自動で合わせ、水抜き穴と基礎も作ります。数量・割付・安定のめやすをExcelに出します。
- **間知ブロック積み**: 長方形・正方形・六角・大型の11種類から選び、谷積みか布積みで積みます。勾配は3分・4分・5分か自由な値です。勾配に合わせた形の基礎コンクリート、胴込め、裏込め、天端、水抜きも作り、数量をExcelに出します。
- **石積み**: 間知石・割石・雑割石・雑石・玉石・野面石の15種類。練石積みと空石積み、谷積み・布積み・乱積みを選べます。
- **ブロック塀**: 先に引いた線の上に、コンクリートブロックを積みます。ブロックの種類・段数・積み方・鉄筋・笠木・基礎・控え壁（羽）を選べます。角・カーブ・坂に対応し、建築基準法の塀の寸法の決まりを確かめ、数量と鉄筋の内訳をExcelに出します。
- **ブロック積み土留め**: 型枠状ブロックなどの壁に、L形・逆L形・逆T形の底版、水抜き管、裏込め砕石を付けます。転倒・滑動・地盤の反力と、鉄筋・コンクリートの強さを計算し（地震も選べます）、満たす寸法を探して、計算書をExcelに出します。計画用の計算なので、工事の前に設計者の確認が必要です。
- **人孔（マンホール）**: 組立人孔8種類（ミニ・0号～5号・楕円）と現場打ち。深さを入れると、管の穴が継ぎ目にかからないように部材を選びます。管は4本まで好きな角度でつなげ、曲がったインバート・副管・足掛金物・ふた・基礎も作ります。数量・部材の高さ・管底高をExcelに出します。
- **集水桝**: 角桝・街渠桝・丸桝・浸透桝・インバート桝・深い桝（足掛け付き）・組立式・合流桝・ふたのない桝の9種類。管・側溝・横の取入口を4つの面につなげます。コンクリート・型枠・砕石・床掘り・埋戻しの数量をExcelに書き出せます
- **階段**: まっすぐ・折り返し・らせんのコンクリート階段（手すり付き）。コンクリートの量と、建築基準法の寸法に合うかを示します
- **側溝**: U形側溝（JIS の寸法）・VS側溝（自由勾配側溝）・現場打ち。コンクリートのふた、グレーチング、基礎まで作り、数量と流せる水の量が出ます
- **パイプと継手**: 直管・ダブルフランジ管・フランジ・T字管・十字管・Y字管・レデューサー・ベンド管。鋼管・ステンレス管・ダクタイル鋳鉄管・塩ビ管・ポリエチレン管（直管はヒューム管も）から選び、呼び径を選ぶとJISなどの寸法が入ります。フランジは5K・7.5K・10K・16K・20Kで、ガスケットとボルトも。重さも出ます
- **配管止め**: Uボルト・Uバンド・サドルバンド・立てバンド・つりバンド・置き台。管に合う寸法が入ります
- **インサート・くぎ**: 型枠用・デッキ用・断熱材用・セラミックス製・スカート形・アンカー筋付きのインサートと、11種類のくぎ
- **コンクリートアンカー**: 芯棒打込み式・めねじ・ウェッジ・接着系と、先に埋めるL形・J形・定着板付き。穴の径と、コンクリートがこわれる力のめやすも出ます
- **点字ブロック**: 点状と線状を、まっすぐ・曲がり角・T字・十字・横断歩道の手前の形に並べます
- **丁張り計算**: 道路の中心線・計画高・現況高（表・地形のモデル・SIMAの点）から、測点ごとに切土か盛土か、法肩・法尻、杭の位置、貫板の高さと印の位置を出します。杭と貫板を3Dで立て、現場用のExcelとSIMAを出します。
- **板柵土留めの計算**: 杭と横板の大きさ・根入れを、高さ・土・荷重から決めます。数量表と計算書を Excel に出せます
- **詰所・仮設トイレ・保安施設**: 詰所・現場事務所・倉庫など26種類、仮設トイレ10種類、フェンス・仮囲い・ゲート・照明・掲示板・産廃コンテナなど77種類。大きさと色を直し、回して見ながら、点や線に沿って置けます。数量表はExcelで出ます。
- **看板・標識**: 工事看板、矢印板・迂回路、立入禁止、安全、産業廃棄物、法令の掲示、交通標識、カーブミラーなど305種類。文字を書き換えて、点や線に沿って置けます。スタンド・単管・標識の柱を選べ、印刷用の実寸のSVGと、数量表のExcelが出ます。標識の絵は簡略な物で、法令の標準の図そのものではありません。
- **簡易土留め**: 溝の線に沿って、矢板・腹起し・切梁や、たて込み簡易土留めを組みます。掘削の段階ごとに計算して、部材を選びます（深さ3mくらいまで）。計算書と数量はExcelで出ます。計画用の簡易計算なので、施工の前に技術者が確かめてください。
- **大型土のう**: 線に沿って大型土のうを積みます。普通・耐候性の袋、土の状態、勾配、段数を選べ、カーブで1袋ずつずらす長さを寸法線で書きます。必要な土量と袋の枚数はExcelで出ます。
- **交差点**: 交わる線や、つながった線を選んで押すだけで、十字路・T字路・Y字路になります。道路構造令の区分（第3種・第4種）を選ぶと標準の幅が入り、隅切り、右折・左折車線、左折導流路（三角の島つき）、横断歩道、停止線、矢印、ゼブラ、中央帯、歩道、信号機（車・歩行者・右折の矢印）を数値で決められます。基準と違う所は、その場で知らせます。
- **歩車道境界ブロック・エプロン（街渠）**: 乗入れ部と曲線もできる境界ブロックと、その前のコンクリート（目地・集水口付き）。数量が出ます
- **車止め・乗り入れ禁止ポール・車線分離標**: 駐車場の車止め、車の進入を防ぐポール、センターのオレンジのポール
- **電柱・バス停**: 変圧器・電線・支線付きの電柱と、停留所の名前を入れられるバス停（上屋・ベンチ付き）
- **街灯**: まっすぐな腕・曲がった柱・両側に腕・丸い灯り・昔風・足もと灯・ソーラー式・防犯灯の8種類を、決めた間隔で並べます
- **公園の遊具**: ブランコ・すべり台・砂場・ジャングルジム・鉄棒・シーソー・うんてい。それぞれ数種類あり、安全領域の広さと、頭がはさまるすき間を確かめます
- **車両の軌跡図**: 乗用車・タクシー・バス・トラック・トレーラー・クレーンなど24種類の車が曲がるときの、車輪と車体の通り道を描きます。進入角度・速さ・ハンドル操作・バックを変えられ、縁石や建物までの余裕も調べます。
- **足場**: 線を中心線にして枠組足場（ビティ枠）を建て、角は枠を通し、枠と枠の間だけをまっすぐな単管と足場板でつなぎます。階段・手すり・幅木・壁つなぎ・控えも付き、部材の数量がExcelで出ます。最上段と妻側の手すりは別に計画・集計し、幅・延長・高さの寸法線も付きます。建てたあと、2回クリックした部材だけを消せます。ブラケットと足場板、アサガオも、好きな高さに付けられます。
- **パイプガード**: 線に沿って、ガードパイプ（Gp の C・B・A 種、12形式）、横断防止柵、転落防止柵、アーチ形の車止め、単管の柵を並べます。本数・質量・基礎のコンクリート量がExcelで出ます。形と数量のめやすで、性能の確認はしていません。
- **ガードレール**: 波形のビームのガードレール（Gr の C・B・A・SC 種、土中とコンクリート）を線に沿って作ります。カーブでは曲がり、袖ビームや両側のビームも付けられ、支柱・ビームの数と質量がExcelで出ます。形と数量のめやすで、性能の確認はしていません。
- **金網フェンス**: 高さ 1200～3000 mm の金網フェンスを線に沿って作ります。ひし形か縦横の金網、門扉、忍び返し、基礎を選べ、支柱の数・金網の面積・パイプ・コンクリートの量がExcelで出ます。風の計算はしていません。
- **インフラ・保安施設**: 多層構造（舗装・上層/下層路盤・白線）および縦断勾配対応の連続道路生成、描いた線やDXFの線に沿った道路の作成（クロソイド・片勾配・拡幅・白線・横断面の線と測点・数量計算）、消波ブロック生成、カラーコーン＆バー作成および線分・閉曲線への自動整列配置
- **道路の高さを計算（縦断計画）**: 測点と高さを入れるだけで、上り・下り・山・谷を放物線（縦断曲線）でつなぎ、1 mごとの高さを出します。設計速度に合わせた道路構造令の確認、左右の端の高さ、Excelの一覧、縦断図にも対応し、「線に沿って道路を作成」でその高さの道路を作れます。
- **本物の地形を作る（試験版）**: GoogleマップのURL（または緯度・経度）を貼り、中心からの距離と縮尺を決めると、本物の山や町が、印刷できる模型、実寸の面、または穴あけや切り取りができるソリッドになります。標高は国土地理院のデータで、日本国内だけに対応しています。測量には使えません
- **光波測距儀の距離と夾角の計算**: 図面の機械点・バック点・対象点をクリックするだけで（座標のCSV・Excel・SIMAも可）、距離と右回りの夾角をまとめて計算します。縮尺係数と標高による距離の補正は、都道府県、世界中の場所（GoogleマップのURL）、図面の座標のどれからでも計算できます。現場に持っていくA4の表をExcelに書き出せます。現場で測った距離と夾角から、点の座標と設計とのずれを出すこともできます。
- **地形・切盛土量計算**: Excel/CSVのXYZ座標からの3D地形（TINメッシュ）構築、基準GLソリッド化ブーリアン土量計算、境界クリッピング・欠損補間・7色LODヒートマップ対応の高速DEM土量計算
- **測量・境界標**: 測量鋲と傘、境界プレート、境界杭の作成
- **BIM/CIM出力・建設3Dプリント**: IFC4エクスポート、LandXML v1.2 / J-LandXML（平面直角座標系 第1系～第19系対応）エクスポート、建設3Dプリンター向け完全一筆書きスパイラルGコードスライサー（段が上がる箇所の寸法表示付き）
- **作図**: 長さや角度を打ちながら、2D CADのように線を引く道具。直交モード、トリム、延長、オフセット、結合に対応。円・だ円とその弧。立体や線の移動・コピー・ミラー、格子状・同心円状・線に沿った配列複写、雲マーク、フォントを選べる吹き出し・引出線・丸番号もあります。描いた線は、道路の作成などに使えます。
- **DWG・DXF**: AutoCADなどの図面の読み込みと、モデルを指定した高さで切った線のDWG・DXFへの書き出し（DWGにはLibreDWGかODA File Converterが必要）

#### 3. KOTOHORI (AIと話して作る)
![KOTOHORI: AIに話すと立体ができ、ボタンにして残せます](img/kotohori_ja.png)

「直径90mm、厚さ5mmのコースターを作って」と書くと、FreeCADに立体ができます。できるのは、あとから寸法を変えられる普通のモデルです。

- **Claude**: 複雑な形や、相談しながらの設計向き。Claudeのパソコン用アプリとインターネットが必要です。登録はボタン1つです。
- **Ollama（オフライン）**: 簡単な形や、外に出せないデータ向き。AIはこのパソコンの中だけで動き、インターネットが必要なのはモデルを入手するときだけです。
- **マイボタン**: できた物をボタンにします。次からは、寸法を入れるだけで、AIなしで作れます。ボタンはプログラムを含まない小さなデータなので、人に配れます。寸法の組に名前を付けて残す、作った物の寸法をあとから変える、前の内容に戻す、分類と検索、よく使う物をツールバーに出す、全部を1つのファイルに控える、ができます。
- **安全のしくみ**: 接続を受けるのは自分のパソコンの中からだけで、合言葉は始めるたびに変わります。AIが使えるのは決められた17個の道具だけで、プログラムは実行できません。操作は1回ごとに Ctrl+Z で戻せます。
- **つなぐ前の確認**: つないだAIアプリは、あなたと同じ権限で動きます。連携を始める前に、FreeCADの中で注意を表示し、Claudeの2つの設定（学習への利用がOFF、パソコンの操作がOFF）の確認をお願いします。AIアプリがほかに持つ道具（ファイルの操作やプログラムの実行など）は、KOTOHORIでは制限できません。
- **自己診断**: 体積の分かっている形を作り、正しく動くか確かめます。

Claudeを使うと、モデルの名前、寸法、画面の画像がClaudeへ送られます。AIは間違えることがあるため、作る前に寸法と強さを確かめてください。KOTOHORIは個人の開発で、Anthropic、Ollama、FreeCADプロジェクトとは関係ありません。

### 特徴
- **7つの言語に対応**: 日本語・英語・ドイツ語・フランス語・イタリア語・スペイン語・ロシア語。FreeCAD本体の言語設定に合わせて表示します。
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
1. [最新版のページ](https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench/releases/latest)を開き、いちばん下の **Assets** にある `ClickFactory-....zip` をダウンロードして、すべて展開します。
2. FreeCADを閉じて、展開したフォルダの中の `install.bat` をダブルクリックします。お使いのFreeCADのうち、一番新しい版の `Mod` フォルダへコピーされます（FreeCADを一度も起動していない場合は、先に一度起動して閉じてください）。すでに入っている場合、前の版は `%APPDATA%\FreeCAD\v26-3` の中の `Ring_backup_1` などに保存されます。
   - インターネットからダウンロードしたファイルのため、「WindowsによってPCが保護されました」という青い画面が出ることがあります。その最新版のページからダウンロードしたZIPなら、**詳細情報** → **実行** を選びます。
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
