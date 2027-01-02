# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Controller.py
import os
import re
import sys
import importlib
import importlib.util
import FreeCAD
import FreeCADGui

from Core.Language import localize, tr as _t
from Core.QtCompat import QtWidgets, QtCore, QtGui

_QAction = getattr(QtGui, "QAction", None) or getattr(QtWidgets, "QAction", None)

RING_CATEGORIES = [
    {
        "folder": "Jewelry",
        "id": "Ring_Cat_Jewelry",
        "label_ja": "装飾・ジュエリー",
        "label_en": "Jewelry",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeRing",
        "tools": [
            {"module": "MakeRing", "id": "Ring_MakeRing"},
            {"module": "Tyoukoku", "id": "Ring_Tyoukoku"},
            {"module": "Daiya", "id": "Ring_Daiya"},
            {"module": "MakeBrilliant", "id": "Ring_MakeBrilliant"},
            {"module": "Connect", "id": "Ring_Connect"},
            {"module": "Magatama", "id": "Ring_Magatama"},
            {"module": "Suiteki", "id": "Ring_Suiteki"},
            {"module": "Mikazuki", "id": "Ring_Mikazuki"},
            {"module": "Heart", "id": "Ring_Heart"},
            {"module": "Hoshi", "id": "Ring_Hoshi"},
            {"module": "MakeBangle", "id": "Ring_MakeBangle"},
            {"module": "MakeBezel", "id": "Ring_MakeBezel"},
            {"module": "MakeChain", "id": "Ring_MakeChain"},
            {"module": "MakeBail", "id": "Ring_MakeBail"},
            {"module": "MakeCross", "id": "Ring_MakeCross"},
            {"module": "MakeCrown", "id": "Ring_MakeCrown"},
            {"module": "MakeCrystalStand", "id": "Ring_MakeCrystalStand"},
            {"module": "MakeEarring", "id": "Ring_MakeEarring"},
            {"module": "MakeLocket", "id": "Ring_MakeLocket"},
            {"module": "MakeStuds", "id": "Ring_MakeStuds"},
        ],
    },
    {
        "folder": "Tableware",
        "id": "Ring_Cat_Tableware",
        "label_ja": "食器・キッチン",
        "label_en": "Tableware",
        "icon_file": "",
        "icon_from_cmd": "Ring_Mug",
        "tools": [
            {"module": "MakeMug", "id": "Ring_Mug"},
            {"module": "MakeSara", "id": "Ring_MakeSara"},
            {"module": "MakeSpoon", "id": "Ring_MakeSpoon"},
            {"module": "MakeFork", "id": "Ring_MakeFork"},
            {"module": "MakeHashi", "id": "Ring_MakeHashi"},
            {"module": "MakeHashioki", "id": "Ring_MakeHashioki"},
            {"module": "MakeCoaster", "id": "Ring_MakeCoaster"},
            {"module": "MakePizzaCutter", "id": "Ring_MakePizzaCutter"},
            {"module": "MakeCookie", "id": "Ring_MakeCookie"},
            {"module": "MakeTeapot", "id": "Ring_MakeTeapot"},
            {"module": "MakeJuicer", "id": "Ring_MakeJuicer"},
            {"module": "MakeTray", "id": "Ring_MakeTray"},
            {"module": "MakeDripper", "id": "Ring_MakeDripper"},
            {"module": "MakeMeasureSpoon", "id": "Ring_MakeMeasureSpoon"},
            {"module": "MakeFunnel", "id": "Ring_MakeFunnel"},
            {"module": "MakeMayoStand", "id": "Ring_MakeMayoStand"},
            {"module": "MakeEggHolder", "id": "Ring_MakeEggHolder"},
            {"module": "MakeNoodleMachine", "id": "Ring_MakeNoodleMachine"},
            {"module": "MakeSpongeHolder", "id": "Ring_MakeSpongeHolder"},
            {"module": "MakeRetortSqueezer", "id": "Ring_MakeRetortSqueezer"},
            {"module": "MakeTakoyaki", "id": "Ring_MakeTakoyaki"},
        ],
    },
    {
        "folder": "Food",
        "id": "Ring_Cat_Food",
        "label_ja": "食べ物",
        "label_en": "Food",
        "icon_file": "grape.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakeChocolate", "id": "Ring_MakeChocolate"},
            {"module": "MakeVegetable", "id": "Ring_MakeVegetable"},
            {"module": "MakeFruit", "id": "Ring_MakeFruit"},
        ],
    },
    {
        "folder": "Goods",
        "id": "Ring_Cat_Goods",
        "label_ja": "服飾・雑貨",
        "label_en": "Fashion & Goods",
        "icon_file": "",
        "icon_from_cmd": "Ring_Button",
        "tools": [
            {"module": "Button", "id": "Ring_Button"},
            {"module": "Box", "id": "Ring_Box"},
            {"module": "MakeSHook", "id": "Ring_MakeSHook"},
            {"module": "MakeCardHolder", "id": "Ring_MakeCardHolder"},
            {"module": "MakeReceiptSpike", "id": "Ring_MakeReceiptSpike"},
            {"module": "MakeVase", "id": "Ring_Vase"},
            {"module": "MakeBuckle", "id": "Ring_MakeBuckle"},
            {"module": "MakeTiePin", "id": "Ring_MakeTiePin"},
            {"module": "MakeHairComb", "id": "Ring_MakeHairComb"},
            {"module": "MakeShoeHorn", "id": "Ring_MakeShoeHorn"},
            {"module": "MakeScarfHanger", "id": "Ring_MakeScarfHanger"},
            {"module": "MakePhoneStand", "id": "Ring_MakePhoneStand"},
            {"module": "MakeCordBand", "id": "Ring_MakeCordBand"},
            {"module": "MakeBookStand", "id": "Ring_MakeBookStand"},
            {"module": "MakeBookHolder", "id": "Ring_MakeBookHolder"},
            {"module": "MakeDoorOpener", "id": "Ring_MakeDoorOpener"},
            {"module": "MakeBrushCase", "id": "Ring_MakeBrushCase"},
            {"module": "MakePenStand", "id": "Ring_MakePenStand"},
            {"module": "MakeDeskHook", "id": "Ring_MakeDeskHook"},
            {"module": "MakeScrewCase", "id": "Ring_MakeScrewCase"},
            {"module": "MakeMazeBox", "id": "Ring_MakeMazeBox"},
        ],
    },
    {
        "folder": "Stationery",
        "id": "Ring_Cat_Stationery",
        "label_ja": "文房具",
        "label_en": "Stationery",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakePencilHolder",
        "tools": [
            {"module": "MakePencilHolder", "id": "Ring_MakePencilHolder"},
            {"module": "MakeClip", "id": "Ring_MakeClip"},
            {"module": "MakePenCap", "id": "Ring_MakePenCap"},
            {"module": "MakeTapeStand", "id": "Ring_MakeTapeStand"},
        ],
    },
    {
        "folder": "MechElec",
        "id": "Ring_Cat_MechElec",
        "label_ja": "機械・電子",
        "label_en": "Mech & Elec",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakePlanetaryGear",
        "tools": [
            {"module": "BatteryBox", "id": "Ring_BatteryBox"},
            {"module": "MakePlanetaryGear", "id": "Ring_MakePlanetaryGear"},
            {"module": "MakeJig", "id": "Ring_MakeJig"},
            {"module": "MakeBallBearing", "id": "Ring_MakeBallBearing"},
            {"module": "MakeRackPinion", "id": "Ring_MakeRackPinion"},
            {"module": "MakeImpeller", "id": "Ring_MakeImpeller"},
            {"module": "MakeMotorMount", "id": "Ring_MakeMotorMount"},
            {"module": "MakeSpurGears", "id": "Ring_MakeSpurGears"},
            {"module": "MakeCrownGear", "id": "Ring_MakeCrownGear"},
            {"module": "MakeRingGear", "id": "Ring_MakeRingGear"},
            {"module": "MakeTimingPulley", "id": "Ring_MakeTimingPulley"},
            {"module": "MakeShaftCoupling", "id": "Ring_MakeShaftCoupling"},
            {"module": "MakeCam", "id": "Ring_MakeCam"},
            {"module": "MakeRatchet", "id": "Ring_MakeRatchet"},
            {"module": "MakeGeneva", "id": "Ring_MakeGeneva"},
            {"module": "MakePillowBlock", "id": "Ring_MakePillowBlock"},
            {"module": "MakeBoltNut", "id": "Ring_MakeBoltNut"},
            {"module": "MakeEyeBolt", "id": "Ring_MakeEyeBolt"},
            {"module": "MakeUBolt", "id": "Ring_MakeUBolt"},
            {"module": "MakeWingNut", "id": "Ring_MakeWingNut"},
            {"module": "MakeWaveWasher", "id": "Ring_MakeWaveWasher"},
            {"module": "MakeSpring", "id": "Ring_MakeSpring"},
        ],
    },
    {
        "folder": "TextStamp",
        "id": "Ring_Cat_TextStamp",
        "label_ja": "文字・印鑑",
        "label_en": "Text & Stamps",
        "icon_file": "",
        "icon_from_cmd": "Ring_Make3DText",
        "tools": [
            {"module": "Make3DText", "id": "Ring_Make3DText"},
            {"module": "HollowText", "id": "Ring_HollowText"},
            {"module": "MakeGreekLetters", "id": "Ring_MakeGreekLetters"},
            {"module": "Inkan", "id": "Ring_Inkan"},
            {"module": "MakeImage3D", "id": "Ring_MakeImage3D"},
            {"module": "MakeBraille", "id": "Ring_MakeBraille"},
            {"module": "MakeQRCode", "id": "Ring_MakeQRCode"},
            {"module": "MakeClockDial", "id": "Ring_MakeClockDial"},
            {"module": "MakePriceTag", "id": "Ring_MakePriceTag"},
            {"module": "MakeBusinessCard", "id": "Ring_MakeBusinessCard"},
            {"module": "MakeLeafletStand", "id": "Ring_MakeLeafletStand"},
        ],
    },
    {
        "folder": "Nature",
        "id": "Ring_Cat_Nature",
        "label_ja": "自然・生き物",
        "label_en": "Nature",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeFlower",
        "tools": [
            {"module": "MakeFlower", "id": "Ring_MakeFlower"},
            {"module": "MakeDonguri", "id": "Ring_MakeDonguri"},
            {"module": "Dangomushi", "id": "Ring_Dangomushi"},
            {"module": "MakeSlime", "id": "Ring_MakeSlime"},
            {"module": "MakeSnail", "id": "Ring_MakeSnail"},
            {"module": "MakeCaterpillar", "id": "Ring_MakeCaterpillar"},
            {"module": "MakeHoneycomb", "id": "Ring_MakeHoneycomb"},
            {"module": "MakeStarfish", "id": "Ring_MakeStarfish"},
            {"module": "MakePinecone", "id": "Ring_MakePinecone"},
            {"module": "MakeMushroom", "id": "Ring_MakeMushroom"},
            {"module": "MakeScallop", "id": "Ring_MakeScallop"},
            {"module": "MakeCactus", "id": "Ring_MakeCactus"},
            {"module": "MakeSnowflake", "id": "Ring_MakeSnowflake"},
            {"module": "MakeLeafTray", "id": "Ring_MakeLeafTray"},
            {"module": "MakeBamboo", "id": "Ring_MakeBamboo"},
            {"module": "MakeButterfly", "id": "Ring_MakeButterfly"},
            {"module": "MakeDolphin", "id": "Ring_MakeDolphin"},
        ],
    },
    {
        "folder": "Garden",
        "id": "Ring_Cat_Garden",
        "label_ja": "ガーデニング",
        "label_en": "Gardening",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakePlanter",
        "tools": [
            {"module": "MakePlanter", "id": "Ring_MakePlanter"},
            {"module": "MakePlantLabel", "id": "Ring_MakePlantLabel"},
            {"module": "MakeSeedTray", "id": "Ring_MakeSeedTray"},
            {"module": "MakeSeedPlate", "id": "Ring_MakeSeedPlate"},
            {"module": "MakeDibber", "id": "Ring_MakeDibber"},
            {"module": "MakeHandTool", "id": "Ring_MakeHandTool"},
            {"module": "MakeSoilSieve", "id": "Ring_MakeSoilSieve"},
            {"module": "MakeWateringSpike", "id": "Ring_MakeWateringSpike"},
            {"module": "MakeBottleShower", "id": "Ring_MakeBottleShower"},
            {"module": "MakeTrellis", "id": "Ring_MakeTrellis"},
            {"module": "MakeStemClip", "id": "Ring_MakeStemClip"},
            {"module": "MakePoleJoint", "id": "Ring_MakePoleJoint"},
            {"module": "MakePotFeet", "id": "Ring_MakePotFeet"},
            {"module": "MakePotHanger", "id": "Ring_MakePotHanger"},
            {"module": "MakeGardenEdge", "id": "Ring_MakeGardenEdge"},
        ],
    },
    {
        "folder": "Fishing",
        "id": "Ring_Cat_Fishing",
        "label_ja": "釣り",
        "label_en": "Fishing",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeFish",
        "tools": [
            {"module": "MakeFish", "id": "Ring_MakeFish"},
            {"module": "MakeLureSpoon", "id": "Ring_MakeLureSpoon"},
            {"module": "MakeUki", "id": "Ring_MakeUki"},
            {"module": "MakeMinnow", "id": "Ring_MakeMinnow"},
            {"module": "MakeTopwater", "id": "Ring_MakeTopwater"},
            {"module": "MakeLiplessLure", "id": "Ring_MakeLiplessLure"},
            {"module": "MakeJointLure", "id": "Ring_MakeJointLure"},
            {"module": "MakeEgi", "id": "Ring_MakeEgi"},
            {"module": "MakeWormMold", "id": "Ring_MakeWormMold"},
            {"module": "MakeBaitCage", "id": "Ring_MakeBaitCage"},
            {"module": "MakeSinker", "id": "Ring_MakeSinker"},
            {"module": "MakeHookRemover", "id": "Ring_MakeHookRemover"},
            {"module": "MakeFishGrip", "id": "Ring_MakeFishGrip"},
            {"module": "MakeRodStand", "id": "Ring_MakeRodStand"},
            {"module": "MakeLineSpool", "id": "Ring_MakeLineSpool"},
            {"module": "MakeLureCase", "id": "Ring_MakeLureCase"},
            {"module": "MakeFishMeasure", "id": "Ring_MakeFishMeasure"},
        ],
    },
    {
        "folder": "Aquarium",
        "id": "Ring_Cat_Aquarium",
        "label_ja": "熱帯魚・アクアリウム",
        "label_en": "Aquarium",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeFishHouse",
        "tools": [
            {"module": "MakeAirPumpCase", "id": "Ring_MakeAirPumpCase"},
            {"module": "MakeFishHouse", "id": "Ring_MakeFishHouse"},
            {"module": "MakeHoseJoint", "id": "Ring_MakeHoseJoint"},
            {"module": "MakeCheckValve", "id": "Ring_MakeCheckValve"},
            {"module": "MakeFishFeeder", "id": "Ring_MakeFishFeeder"},
            {"module": "MakeBubbleWheel", "id": "Ring_MakeBubbleWheel"},
            {"module": "MakeFishTricks", "id": "Ring_MakeFishTricks"},
            {"module": "MakeSkyTank", "id": "Ring_MakeSkyTank"},
        ],
    },
    {
        "folder": "Pet",
        "id": "Ring_Cat_Pet",
        "label_ja": "ペット",
        "label_en": "Pets",
        "icon_file": "pet_bowl.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakePetBowl", "id": "Ring_MakePetBowl"},
            {"module": "MakePetToy", "id": "Ring_MakePetToy"},
            {"module": "MakeSmallPetToy", "id": "Ring_MakeSmallPetToy"},
            {"module": "MakePetCare", "id": "Ring_MakePetCare"},
        ],
    },
    {
        "folder": "Medical",
        "id": "Ring_Cat_Medical",
        "label_ja": "医療",
        "label_en": "Medical",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeEarGuard",
        "tools": [
            {"module": "MakeEarGuard", "id": "Ring_MakeEarGuard"},
            {"module": "MakePillCase", "id": "Ring_MakePillCase"},
            {"module": "MakePillPusher", "id": "Ring_MakePillPusher"},
            {"module": "MakeEyeDropGuide", "id": "Ring_MakeEyeDropGuide"},
            {"module": "MakeTubeSqueezer", "id": "Ring_MakeTubeSqueezer"},
            {"module": "MakeEasyGrip", "id": "Ring_MakeEasyGrip"},
            {"module": "MakeKeyTurner", "id": "Ring_MakeKeyTurner"},
            {"module": "MakeDoorLever", "id": "Ring_MakeDoorLever"},
            {"module": "MakeSockAid", "id": "Ring_MakeSockAid"},
            {"module": "MakeButtonAid", "id": "Ring_MakeButtonAid"},
            {"module": "MakeCaneHolder", "id": "Ring_MakeCaneHolder"},
            {"module": "MakePegBoard", "id": "Ring_MakePegBoard"},
            {"module": "MakeFaceShield", "id": "Ring_MakeFaceShield"},
            {"module": "MakeTubeRack", "id": "Ring_MakeTubeRack"},
            {"module": "MakeMaskCase", "id": "Ring_MakeMaskCase"},
        ],
    },
    {
        "folder": "Beauty",
        "id": "Ring_Cat_Beauty",
        "label_ja": "美容",
        "label_en": "Beauty",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeLipstickStand",
        "tools": [
            {"module": "MakeLipstickStand", "id": "Ring_MakeLipstickStand"},
            {"module": "MakeBrushStand", "id": "Ring_MakeBrushStand"},
            {"module": "MakeBrushDryer", "id": "Ring_MakeBrushDryer"},
            {"module": "MakePolishRack", "id": "Ring_MakePolishRack"},
            {"module": "MakePuffStand", "id": "Ring_MakePuffStand"},
            {"module": "MakeMakeupPalette", "id": "Ring_MakeMakeupPalette"},
            {"module": "MakeCottonCase", "id": "Ring_MakeCottonCase"},
            {"module": "MakeBrowStencil", "id": "Ring_MakeBrowStencil"},
            {"module": "MakeHairTieStand", "id": "Ring_MakeHairTieStand"},
            {"module": "MakeHairRoller", "id": "Ring_MakeHairRoller"},
            {"module": "MakePonyCuff", "id": "Ring_MakePonyCuff"},
            {"module": "MakeDryerHolder", "id": "Ring_MakeDryerHolder"},
            {"module": "MakeMirrorStand", "id": "Ring_MakeMirrorStand"},
            {"module": "MakeSoapDish", "id": "Ring_MakeSoapDish"},
            {"module": "MakeBathBombMold", "id": "Ring_MakeBathBombMold"},
        ],
    },
    {
        "folder": "Utility",
        "id": "Ring_Cat_Utility",
        "label_ja": "計測・演出",
        "label_en": "Utilities",
        "icon_file": "",
        "icon_from_cmd": "Ring_Weight",
        "tools": [
            {"module": "Weight", "id": "Ring_Weight"},
            {"module": "ModelPresenter", "id": "Ring_ModelPresenter"},
            {"module": "MakeRuler", "id": "Ring_MakeRuler"},
            {"module": "MakeSlopeRuler", "id": "Ring_MakeSlopeRuler"},
            {"module": "MakeProtractor", "id": "Ring_MakeProtractor"},
            {"module": "PhotoScan", "id": "Ring_PhotoScan"},
        ],
    },
    {
        "folder": "HandTools",
        "id": "Ring_Cat_HandTools",
        "label_ja": "工具",
        "label_en": "Hand Tools",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeSpanner",
        "tools": [
            {"module": "MakeSpanner", "id": "Ring_MakeSpanner"},
            {"module": "MakeBitDriver", "id": "Ring_MakeBitDriver"},
            {"module": "MakeSocketWrench", "id": "Ring_MakeSocketWrench"},
            {"module": "MakeKnobBolt", "id": "Ring_MakeKnobBolt"},
            {"module": "MakeCapOpener", "id": "Ring_MakeCapOpener"},
            {"module": "MakeCClamp", "id": "Ring_MakeCClamp"},
            {"module": "MakeMiniVise", "id": "Ring_MakeMiniVise"},
            {"module": "MakeCornerClamp", "id": "Ring_MakeCornerClamp"},
            {"module": "MakeSpringClamp", "id": "Ring_MakeSpringClamp"},
            {"module": "MakeVBlock", "id": "Ring_MakeVBlock"},
            {"module": "MakeDrillGuide", "id": "Ring_MakeDrillGuide"},
            {"module": "MakeDrillBit", "id": "Ring_MakeDrillBit"},
            {"module": "MakeMiterBox", "id": "Ring_MakeMiterBox"},
            {"module": "MakeScraper", "id": "Ring_MakeScraper"},
            {"module": "MakeSealantSpatula", "id": "Ring_MakeSealantSpatula"},
            {"module": "MakePlasterTrowel", "id": "Ring_MakePlasterTrowel"},
            {"module": "MakeSandingBlock", "id": "Ring_MakeSandingBlock"},
            {"module": "MakeToolHolder", "id": "Ring_MakeToolHolder"},
        ],
    },
    {
        "folder": "Printer3D",
        "id": "Ring_Cat_Printer3D",
        "label_ja": "3Dプリンタ",
        "label_en": "3D Printing",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeSpoolHolder",
        "tools": [
            {"module": "MakeSpoolHolder", "id": "Ring_MakeSpoolHolder"},
            {"module": "MakeFilamentGuide", "id": "Ring_MakeFilamentGuide"},
            {"module": "MakeDesiccantBox", "id": "Ring_MakeDesiccantBox"},
            {"module": "MakeFilamentSplice", "id": "Ring_MakeFilamentSplice"},
            {"module": "MakeBedAligner", "id": "Ring_MakeBedAligner"},
            {"module": "MakeNozzleJig", "id": "Ring_MakeNozzleJig"},
            {"module": "MakeFanDuct", "id": "Ring_MakeFanDuct"},
            {"module": "MakeCableChain", "id": "Ring_MakeCableChain"},
            {"module": "MakeAntiVibFoot", "id": "Ring_MakeAntiVibFoot"},
            {"module": "MakeLevelingPad", "id": "Ring_MakeLevelingPad"},
            {"module": "MakeCamLightMount", "id": "Ring_MakeCamLightMount"},
            {"module": "MakePurgeBin", "id": "Ring_MakePurgeBin"},
            {"module": "MakeDeburrTool", "id": "Ring_MakeDeburrTool"},
            {"module": "MakeSpoolTag", "id": "Ring_MakeSpoolTag"},
            {"module": "MakeCalibBlock", "id": "Ring_MakeCalibBlock"},
        ],
    },
    {
        "folder": "HomeDIY",
        "id": "Ring_Cat_HomeDIY",
        "label_ja": "住まい補修",
        "label_en": "Home Repair",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeLBracket",
        "tools": [
            {"module": "MakeLBracket", "id": "Ring_MakeLBracket"},
            {"module": "MakeShelfPin", "id": "Ring_MakeShelfPin"},
            {"module": "MakeDoorStopper", "id": "Ring_MakeDoorStopper"},
            {"module": "MakeCabinetHandle", "id": "Ring_MakeCabinetHandle"},
            {"module": "MakeLegCap", "id": "Ring_MakeLegCap"},
            {"module": "MakeCornerGuard", "id": "Ring_MakeCornerGuard"},
            {"module": "MakeDrainStrainer", "id": "Ring_MakeDrainStrainer"},
            {"module": "MakeCurtainRunner", "id": "Ring_MakeCurtainRunner"},
            {"module": "MakePipeSaddle", "id": "Ring_MakePipeSaddle"},
            {"module": "MakeGapCover", "id": "Ring_MakeGapCover"},
            {"module": "MakeHingeRepair", "id": "Ring_MakeHingeRepair"},
            {"module": "MakeTileSpacer", "id": "Ring_MakeTileSpacer"},
            {"module": "MakeWallAnchor", "id": "Ring_MakeWallAnchor"},
            {"module": "MakeSlideLatch", "id": "Ring_MakeSlideLatch"},
            {"module": "MakeHoseAdapter", "id": "Ring_MakeHoseAdapter"},
        ],
    },
    {
        "folder": "Gadgets",
        "id": "Ring_Cat_Gadgets",
        "label_ja": "PCガジェット",
        "label_en": "PC & Gadgets",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeCableComb",
        "tools": [
            {"module": "MakeCableComb", "id": "Ring_MakeCableComb"},
            {"module": "MakeMediaCase", "id": "Ring_MakeMediaCase"},
            {"module": "MakeHeadphoneHanger", "id": "Ring_MakeHeadphoneHanger"},
            {"module": "MakeLaptopRiser", "id": "Ring_MakeLaptopRiser"},
            {"module": "MakeVesaPlate", "id": "Ring_MakeVesaPlate"},
            {"module": "MakeControllerStand", "id": "Ring_MakeControllerStand"},
            {"module": "MakeKeycap", "id": "Ring_MakeKeycap"},
            {"module": "MakeWristRest", "id": "Ring_MakeWristRest"},
            {"module": "MakeWebcamCover", "id": "Ring_MakeWebcamCover"},
            {"module": "MakeTabletMount", "id": "Ring_MakeTabletMount"},
            {"module": "MakeCableReel", "id": "Ring_MakeCableReel"},
            {"module": "MakePowerStripMount", "id": "Ring_MakePowerStripMount"},
            {"module": "MakeGpuBracket", "id": "Ring_MakeGpuBracket"},
            {"module": "MakeFanGrill", "id": "Ring_MakeFanGrill"},
            {"module": "MakeUnderDeskDrawer", "id": "Ring_MakeUnderDeskDrawer"},
        ],
    },
    {
        "folder": "Outdoor",
        "id": "Ring_Cat_Outdoor",
        "label_ja": "アウトドア",
        "label_en": "Outdoor",
        "icon_file": "",
        "icon_from_cmd": "Ring_MakeGuylineTensioner",
        "tools": [
            {"module": "MakeGuylineTensioner", "id": "Ring_MakeGuylineTensioner"},
            {"module": "MakeWhistle", "id": "Ring_MakeWhistle"},
            {"module": "MakeCarabiner", "id": "Ring_MakeCarabiner"},
            {"module": "MakeLanternHook", "id": "Ring_MakeLanternHook"},
            {"module": "MakePoleEndCap", "id": "Ring_MakePoleEndCap"},
            {"module": "MakeTentStake", "id": "Ring_MakeTentStake"},
            {"module": "MakeHeadrestHook", "id": "Ring_MakeHeadrestHook"},
            {"module": "MakeCupAdapter", "id": "Ring_MakeCupAdapter"},
            {"module": "MakeBikeMount", "id": "Ring_MakeBikeMount"},
            {"module": "MakeMolleClip", "id": "Ring_MakeMolleClip"},
            {"module": "MakeBottleClip", "id": "Ring_MakeBottleClip"},
            {"module": "MakeSpicePod", "id": "Ring_MakeSpicePod"},
            {"module": "MakeRopeWindBoard", "id": "Ring_MakeRopeWindBoard"},
            {"module": "MakeCordLock", "id": "Ring_MakeCordLock"},
            {"module": "MakeBungeeHook", "id": "Ring_MakeBungeeHook"},
        ],
    },
    {
        "folder": "Music",
        "id": "Ring_Cat_Music",
        "label_ja": "音楽",
        "label_en": "Music",
        "icon_file": "cat_music.png",
        "icon_from_cmd": "Ring_MakePanPipe",
        "tools": [
            {"module": "MakePanPipe", "id": "Ring_MakePanPipe"},
            {"module": "MakeRecorder", "id": "Ring_MakeRecorder"},
            {"module": "MakeKalimba", "id": "Ring_MakeKalimba"},
            {"module": "MakeGuitarPick", "id": "Ring_MakeGuitarPick"},
            {"module": "MakeKeyGuide", "id": "Ring_MakeKeyGuide"},
            {"module": "MakeSoundWave", "id": "Ring_MakeSoundWave"},
            {"module": "MakeKazoo", "id": "Ring_MakeKazoo"},
            {"module": "MakeSlideWhistle", "id": "Ring_MakeSlideWhistle"},
            {"module": "MakeBirdWhistle", "id": "Ring_MakeBirdWhistle"},
            {"module": "MakeRattle", "id": "Ring_MakeRattle"},
            {"module": "MakeRainStick", "id": "Ring_MakeRainStick"},
            {"module": "MakeMusicBox", "id": "Ring_MakeMusicBox"},
        ],
    },
    {
        "folder": "Art",
        "id": "Ring_Cat_Art",
        "label_ja": "美術",
        "label_en": "Art",
        "icon_file": "cat_art.png",
        "icon_from_cmd": "Ring_MakeSpiroRuler",
        "tools": [
            {"module": "MakeSpiroRuler", "id": "Ring_MakeSpiroRuler"},
            {"module": "MakeStencil", "id": "Ring_MakeStencil"},
            {"module": "MakeDrawingSolids", "id": "Ring_MakeDrawingSolids"},
            {"module": "MakeDrawMachine", "id": "Ring_MakeDrawMachine"},
            {"module": "MakeZoetrope", "id": "Ring_MakeZoetrope"},
            {"module": "MakeDualText", "id": "Ring_MakeDualText"},
            {"module": "MakeClayTool", "id": "Ring_MakeClayTool"},
        ],
    },
    {
        "folder": "Sport",
        "id": "Ring_Cat_Sport",
        "label_ja": "スポーツ",
        "label_en": "Sports",
        "icon_file": "lace_lock.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakeLaceLock", "id": "Ring_MakeLaceLock"},
        ],
    },
    {
        "folder": "Cosplay",
        "id": "Ring_Cat_Cosplay",
        "label_ja": "コスプレ",
        "label_en": "Cosplay",
        "icon_file": "cat_ears.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakeCatEars", "id": "Ring_MakeCatEars"},
            {"module": "MakeRabbitEars", "id": "Ring_MakeRabbitEars"},
            {"module": "MakeToyHammer", "id": "Ring_MakeToyHammer"},
        ],
    },
    {
        "folder": "Model",
        "id": "Ring_Cat_Model",
        "label_ja": "模型",
        "label_en": "Models",
        "icon_file": "model_tire.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakeModelTire", "id": "Ring_MakeModelTire"},
            {"module": "MakeWing", "id": "Ring_MakeWing"},
            {"module": "MakePropeller", "id": "Ring_MakePropeller"},
            {"module": "MakeHull", "id": "Ring_MakeHull"},
        ],
    },
    {
        "folder": "Convert",
        "id": "Ring_Cat_Convert",
        "label_ja": "読込・書出",
        "label_en": "Import / Export",
        "icon_file": "cat_convert.png",
        "icon_from_cmd": "Ring_ExportVR",
        "tools": [
            {"module": "ImportDXF", "id": "Ring_ImportDXF"},
            {"module": "ExportSection", "id": "Ring_ExportSection"},
            {"module": "ImportJWW", "id": "Ring_ImportJWW"},
            {"module": "ImportSXF", "id": "Ring_ImportSXF"},
            {"module": "ImportSIMA", "id": "Ring_ImportSIMA"},
            {"module": "ImportLandXML", "id": "Ring_ImportLandXML"},
            {"module": "ImportPointCloud", "id": "Ring_ImportPointCloud"},
            {"module": "ImportPLATEAU", "id": "Ring_ImportPLATEAU"},
            {"module": "ImportVRM", "id": "Ring_ImportVRM"},
            {"module": "ExportVR", "id": "Ring_ExportVR"},
            {"module": "ExportJWW", "id": "Ring_ExportJWW"},
            {"module": "ExportSXF", "id": "Ring_ExportSXF"},
            {"module": "Export3MF", "id": "Ring_Export3MF"},
            {"module": "ExportCAD", "id": "Ring_ExportCAD"},
            {"module": "ExportMinecraft", "id": "Ring_ExportMinecraft"},
            {"module": "ExportTeardown", "id": "Ring_ExportTeardown"},
            {"module": "ExportRoblox", "id": "Ring_ExportRoblox"},
            {"module": "ExportGameEngine", "id": "Ring_ExportGameEngine"},
            {"module": "ExportCities", "id": "Ring_ExportCities"},
            {"module": "ExportFortnite", "id": "Ring_ExportFortnite"},
        ],
    },
]

CONSTRUCTION_CATEGORIES = [
    {
        "folder": "Construction",
        "id": "Const_Cat_Drafting",
        "label_ja": "作図",
        "label_en": "Drafting",
        "icon_file": "",
        "icon_from_cmd": "Construction_DrawLine",
        "tools": [
            {"module": "DrawLine", "id": "Construction_DrawLine"},
            {"module": "DrawEllipse", "id": "Construction_DrawEllipse"},
            {"module": "DrawCircle", "id": "Construction_DrawCircle"},
            {"module": "TrimLine", "id": "Construction_TrimLine"},
            {"module": "ExtendLine", "id": "Construction_ExtendLine"},
            {"module": "JoinLine", "id": "Construction_JoinLine"},
            {"module": "OffsetLine", "id": "Construction_OffsetLine"},
            {"module": "MoveItem", "id": "Construction_MoveItem"},
            {"module": "MirrorItem", "id": "Construction_MirrorItem"},
            {"module": "ArrayCopy", "id": "Construction_ArrayCopy"},
            {"module": "DrawCloud", "id": "Construction_DrawCloud"},
            {"module": "DrawCallout", "id": "Construction_DrawCallout"},
            {"module": "OrthoMode", "id": "Construction_OrthoMode"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Structure",
        "label_ja": "構造物",
        "label_en": "Structures",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeWall",
        "tools": [
            {"module": "MakeWall", "id": "Construction_MakeWall"},
            {"module": "MakeLWall", "id": "Construction_MakeLWall"},
            {"module": "MakeBlockWall", "id": "Construction_MakeBlockWall"},
            {"module": "MakeStoneWall", "id": "Construction_MakeStoneWall"},
            {"module": "MakeBlockFence", "id": "Construction_MakeBlockFence"},
            {"module": "MakeBlockRetaining", "id": "Construction_MakeBlockRetaining"},
            {"module": "MakeBoxCulvert", "id": "Construction_MakeBoxCulvert"},
            {"module": "MakeTunnel", "id": "Construction_MakeTunnel"},
            {"module": "MakeManhole", "id": "Construction_MakeManhole"},
            {"module": "MakeCatchBasin", "id": "Construction_MakeCatchBasin"},
            {"module": "MakeGutter", "id": "Construction_MakeGutter"},
            {"module": "MakeStairs", "id": "Construction_MakeStairs"},
            {"module": "MakeWaveBlock", "id": "Construction_MakeWaveBlock"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Pipe",
        "label_ja": "パイプ",
        "label_en": "Pipes",
        "icon_file": "pipe_tee.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakePipeStraight", "id": "Construction_MakePipeStraight"},
            {"module": "MakePipeDouble", "id": "Construction_MakePipeDouble"},
            {"module": "MakePipeFlange", "id": "Construction_MakePipeFlange"},
            {"module": "MakePipeTee", "id": "Construction_MakePipeTee"},
            {"module": "MakePipeReducer", "id": "Construction_MakePipeReducer"},
            {"module": "MakePipeBend", "id": "Construction_MakePipeBend"},
            {"module": "MakePipeClamp", "id": "Construction_MakePipeClamp"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Material",
        "label_ja": "材料",
        "label_en": "Materials",
        "icon_file": "nail.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakeInsert", "id": "Construction_MakeInsert"},
            {"module": "MakeTactile", "id": "Construction_MakeTactile"},
            {"module": "MakeAnchor", "id": "Construction_MakeAnchor"},
            {"module": "MakeNail", "id": "Construction_MakeNail"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Temporary",
        "label_ja": "仮設工事",
        "label_en": "Temporary Works",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeScaffold",
        "tools": [
            {"module": "MakeScaffold", "id": "Construction_MakeScaffold"},
            {"module": "MakeSandbagWall", "id": "Construction_MakeSandbagWall"},
            {"module": "MakeTrenchShoring", "id": "Construction_MakeTrenchShoring"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Calculation",
        "label_ja": "計算",
        "label_en": "Calculations",
        "icon_file": "",
        "icon_from_cmd": "Construction_CalcWall",
        "tools": [
            {"module": "CalcWall", "id": "Construction_CalcWall"},
            {"module": "CalcRoadProfile", "id": "Construction_CalcRoadProfile"},
            {"module": "CalcThrustBlock", "id": "Construction_CalcThrustBlock"},
            {"module": "CalcThrustVertical", "id": "Construction_CalcThrustVertical"},
            {"module": "SurveySetout", "id": "Construction_SurveySetout"},
            {"module": "MeasureArea", "id": "Construction_MeasureArea"},
            {"module": "CalcBatterBoard", "id": "Construction_CalcBatterBoard"},
            {"module": "CalcPlankWall", "id": "Construction_CalcPlankWall"},
            {"module": "CalcSandCone", "id": "Construction_CalcSandCone"},
            {"module": "CalcAggregateWater", "id": "Construction_CalcAggregateWater"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Road",
        "label_ja": "道路",
        "label_en": "Roads",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeRoad",
        "tools": [
            {"module": "MakeRoad", "id": "Construction_MakeRoad"},
            {"module": "MakePathRoad", "id": "Construction_MakePathRoad"},
            {"module": "MakeJunction", "id": "Construction_MakeJunction"},
            {"module": "MakeSweptPath", "id": "Construction_MakeSweptPath"},
            {"module": "MakeSurveyMarker", "id": "Construction_MakeSurveyMarker"},
            {"module": "MakeBusStop", "id": "Construction_MakeBusStop"},
            {"module": "MakeUtilityPole", "id": "Construction_MakeUtilityPole"},
            {"module": "MakeStreetLight", "id": "Construction_MakeStreetLight"},
            {"module": "MakeWheelStop", "id": "Construction_MakeWheelStop"},
            {"module": "MakeBollard", "id": "Construction_MakeBollard"},
            {"module": "MakeLanePost", "id": "Construction_MakeLanePost"},
            {"module": "MakeApron", "id": "Construction_MakeApron"},
            {"module": "MakeKerb", "id": "Construction_MakeKerb"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Park",
        "label_ja": "公園",
        "label_en": "Parks",
        "icon_file": "swing.png",
        "icon_from_cmd": "",
        "tools": [
            {"module": "MakeSwing", "id": "Construction_MakeSwing"},
            {"module": "MakeSlide", "id": "Construction_MakeSlide"},
            {"module": "MakeSandbox", "id": "Construction_MakeSandbox"},
            {"module": "MakeJungleGym", "id": "Construction_MakeJungleGym"},
            {"module": "MakeIronBar", "id": "Construction_MakeIronBar"},
            {"module": "MakeSeesaw", "id": "Construction_MakeSeesaw"},
            {"module": "MakeMonkeyBar", "id": "Construction_MakeMonkeyBar"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Track",
        "label_ja": "軌道",
        "label_en": "Railway",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeTrackJR",
        "tools": [
            {"module": "MakeTrackJR", "id": "Construction_MakeTrackJR"},
            {"module": "MakeTrackPrivate", "id": "Construction_MakeTrackPrivate"},
            {"module": "MakeTrackBullet", "id": "Construction_MakeTrackBullet"},
            {"module": "MakeTrackTram", "id": "Construction_MakeTrackTram"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Safety",
        "label_ja": "保安",
        "label_en": "Site Safety",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeColorCone",
        "tools": [
            {"module": "MakeColorCone", "id": "Construction_MakeColorCone"},
            {"module": "AlignColorCone", "id": "Construction_AlignColorCone"},
            {"module": "MakeSignBoard", "id": "Construction_MakeSignBoard"},
            {"module": "MakeSiteGear", "id": "Construction_MakeSiteGear"},
            {"module": "MakeSiteOffice", "id": "Construction_MakeSiteOffice"},
            {"module": "MakeSiteToilet", "id": "Construction_MakeSiteToilet"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Barrier",
        "label_ja": "防護柵",
        "label_en": "Barriers",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeGuardrail",
        "tools": [
            {"module": "MakeGuardrail", "id": "Construction_MakeGuardrail"},
            {"module": "MakePipeGuard", "id": "Construction_MakePipeGuard"},
            {"module": "MakeMeshFence", "id": "Construction_MakeMeshFence"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Terrain",
        "label_ja": "地形・土量",
        "label_en": "Terrain",
        "icon_file": "",
        "icon_from_cmd": "Construction_MakeMapTerrain",
        "tools": [
            {"module": "MakeMapTerrain", "id": "Construction_MakeMapTerrain"},
            {"module": "MakeExcelSurface", "id": "Construction_MakeExcelSurface"},
            {"module": "CalcEarthworkSolid", "id": "Construction_CalcEarthworkSolid"},
            {"module": "CalcEarthworkParallelLOD", "id": "Construction_CalcEarthworkParallelLOD"},
        ],
    },
    {
        "folder": "Construction",
        "id": "Const_Cat_Export",
        "label_ja": "BIM/CIM・3D印刷",
        "label_en": "BIM & 3D Print",
        "icon_file": "",
        "icon_from_cmd": "Construction_ExportLandXML",
        "tools": [
            {"module": "ExportLandXML", "id": "Construction_ExportLandXML"},
            {"module": "ExportIFC", "id": "Construction_ExportIFC"},
            {
                "module": "MakeSliceGCode",
                "id": "Construction_MakeSliceGCode",
                "legacy_id": "Ring_MakeSliceGCode",
            },
        ],
    },
]

_REGISTERED_COMMANDS = {}
_ICONS_DIR_CACHE = ""

_CATEGORY_BTN_STYLE = """
QToolButton {
    padding: 4px 20px 4px 8px;
    margin: 1px 2px;
    min-height: 28px;
    font-weight: bold;
}
QToolButton::menu-indicator {
    subcontrol-origin: padding;
    subcontrol-position: right center;
    right: 6px;
}
"""


def _get_text_beside_icon_style():
    if hasattr(QtCore.Qt, "ToolButtonStyle"):
        return QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    return QtCore.Qt.ToolButtonTextBesideIcon


def _get_instant_popup_mode():
    if hasattr(QtWidgets.QToolButton, "ToolButtonPopupMode"):
        return QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup
    return QtWidgets.QToolButton.InstantPopup


def find_workbench_root(caller_file=None):
    """サブフォルダ階層に依存せずワークベンチのルートディレクトリを特定する"""
    seeds = []
    if caller_file:
        seeds.append(os.path.abspath(caller_file))
    seeds.append(os.path.abspath(__file__))

    for seed in seeds:
        cur = os.path.dirname(seed) if os.path.isfile(seed) else seed
        for _ in range(6):
            if os.path.isdir(os.path.join(cur, "Core")) and os.path.isdir(os.path.join(cur, "icons")):
                return cur
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resolve_icon_path(caller_file, *filenames, fallback=None):
    """サブフォルダ移動後も icons/ 配下のアイコンパスを確実に解決する"""
    root = find_workbench_root(caller_file)
    icons_dir = os.path.join(root, "icons")
    for name in filenames:
        if not name:
            continue
        cand = os.path.join(icons_dir, name)
        if os.path.isfile(cand):
            return cand.replace("\\", "/")
    if fallback:
        fb = os.path.join(icons_dir, fallback)
        if os.path.isfile(fb):
            return fb.replace("\\", "/")
    return ""


def _repair_pixmap_path(pix, icons_dir):
    """サブフォルダ移動で古くなったアイコンパスを icons/ 基準へ自動補正する"""
    if pix and os.path.isfile(pix):
        return pix.replace("\\", "/")
    if pix and icons_dir:
        base_name = os.path.basename(pix)
        cand = os.path.join(icons_dir, base_name)
        if os.path.isfile(cand):
            return cand.replace("\\", "/")
    return pix or ""


def translate_text(text, lang):
    """日本語の文を辞書で英語にする。3つ目からの言語のときは、その英語をさらに訳す"""
    out = _from_dictionary(text, lang)
    return out if lang != "English" else localize(out) if out == text else _t(text, out)


def _from_dictionary(text, lang):
    import Core.Dictionary as Dictionary
    if not text:
        return text

    trans_dict = Dictionary.TRANSLATION_DICT
    rev_dict = Dictionary.REVERSE_DICT
    clean_dict = Dictionary.CLEAN_TRANSLATION_DICT

    if lang == "English":
        if text in trans_dict and trans_dict[text] and trans_dict[text] != text:
            return trans_dict[text]

        clean_text = re.sub(
            r'(の作成|の生成|の計算|を作成します|を生成します|を作成|を生成|作成|生成)$', '', text
        ).strip()
        if clean_text in clean_dict and clean_dict[clean_text] != clean_text:
            return clean_dict[clean_text]

        match = re.match(r"^((?:<[^>]+>)*)(.*?)((?:</[^>]+>|[:：\s])*)$", text)
        if match:
            prefix = match.group(1) or ""
            core_text = match.group(2) or ""
            suffix = match.group(3) or ""
            if core_text in trans_dict and trans_dict[core_text] and trans_dict[core_text] != core_text:
                return prefix + trans_dict[core_text] + suffix

        if text in trans_dict and trans_dict[text]:
            return trans_dict[text]

    elif lang == "日本語":
        if text in rev_dict:
            return rev_dict[text]

        match = re.match(r"^((?:<[^>]+>)*)(.*?)((?:</[^>]+>|[:：\s])*)$", text)
        if match:
            prefix = match.group(1) or ""
            core_text = match.group(2) or ""
            suffix = match.group(3) or ""
            if core_text in rev_dict:
                return prefix + rev_dict[core_text] + suffix

    return text


def auto_translate_widget(widget, lang):
    if hasattr(widget, "windowTitle") and widget.windowTitle():
        widget.setWindowTitle(translate_text(widget.windowTitle(), lang))

    label_role = (
        QtWidgets.QFormLayout.ItemRole.LabelRole
        if hasattr(QtWidgets.QFormLayout, "ItemRole")
        else QtWidgets.QFormLayout.LabelRole
    )
    for form in widget.findChildren(QtWidgets.QFormLayout):
        for row in range(form.rowCount()):
            label_item = form.itemAt(row, label_role)
            if label_item and label_item.widget():
                lbl = label_item.widget()
                if hasattr(lbl, "text") and lbl.text():
                    lbl.setText(translate_text(lbl.text(), lang))

    for label in widget.findChildren(QtWidgets.QLabel):
        if label.text():
            label.setText(translate_text(label.text(), lang))

    for btn in widget.findChildren(QtWidgets.QAbstractButton):
        if btn.text():
            btn.setText(translate_text(btn.text(), lang))

    for group in widget.findChildren(QtWidgets.QGroupBox):
        if group.title():
            group.setTitle(translate_text(group.title(), lang))

    for combo in widget.findChildren(QtWidgets.QComboBox):
        for i in range(combo.count()):
            txt = combo.itemText(i)
            if txt:
                combo.setItemText(i, translate_text(txt, lang))

    for spin in widget.findChildren(QtWidgets.QAbstractSpinBox):
        if hasattr(spin, "suffix") and spin.suffix():
            raw_suf = spin.suffix()
            lead_ws = raw_suf[:len(raw_suf) - len(raw_suf.lstrip())]
            core_suf = raw_suf.strip()
            if core_suf:
                trans_suf = translate_text(core_suf, lang)
                if trans_suf != core_suf:
                    spin.setSuffix(lead_ws + trans_suf)


def update_all_open_ui(lang):
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            auto_translate_widget(widget, lang)
        except Exception:
            pass


class TranslatedDialog(QtWidgets.QDialog):
    def showEvent(self, event):
        import Core.Language as Language
        try:
            current_lang = Language.get_language()
            auto_translate_widget(self, current_lang)
        except Exception as e:
            FreeCAD.Console.PrintError(f"Translation Error (Dialog): {e}\n")
        super(TranslatedDialog, self).showEvent(event)

    def event(self, event):
        done = super(TranslatedDialog, self).event(event)
        if event.type() == QtCore.QEvent.LayoutRequest and self.isVisible():
            try:
                self._make_room()
            except Exception as e:
                FreeCAD.Console.PrintLog(f"Dialog size: {e}\n")
        return done

    def _make_room(self):
        """説明の行がふえたとき、文字が図に重ならないように窓の高さを広げる。画面より大きくはしない"""
        layout = self.layout()
        if layout is None or not layout.hasHeightForWidth() or self.isMaximized() or self.isFullScreen():
            return
        room = self.screen().availableGeometry()
        edge = self.frameGeometry().height() - self.height()                 # 窓の題名の帯
        tall = min(layout.minimumHeightForWidth(self.width()), room.height() - edge)
        if tall <= self.height():
            return
        self.resize(self.width(), tall)
        over = self.y() + tall + edge - (room.y() + room.height())
        if over > 0:                                 # 下にはみ出す分だけ、上へずらす
            self.move(self.x(), max(room.y(), self.y() - over))


class TranslatedInputDialog:
    @staticmethod
    def getDouble(parent, title, label, *args, **kwargs):
        import Core.Language as Language
        lang = Language.get_language()
        trans_title = translate_text(title, lang)
        trans_label = translate_text(label, lang)
        return QtWidgets.QInputDialog.getDouble(parent, trans_title, trans_label, *args, **kwargs)

    @staticmethod
    def getText(parent, title, label, *args, **kwargs):
        import Core.Language as Language
        lang = Language.get_language()
        trans_title = translate_text(title, lang)
        trans_label = translate_text(label, lang)
        return QtWidgets.QInputDialog.getText(parent, trans_title, trans_label, *args, **kwargs)

    @staticmethod
    def getInt(parent, title, label, *args, **kwargs):
        import Core.Language as Language
        lang = Language.get_language()
        trans_title = translate_text(title, lang)
        trans_label = translate_text(label, lang)
        return QtWidgets.QInputDialog.getInt(parent, trans_title, trans_label, *args, **kwargs)

    @staticmethod
    def getItem(parent, title, label, items, *args, **kwargs):
        import Core.Language as Language
        lang = Language.get_language()
        trans_title = translate_text(title, lang)
        trans_label = translate_text(label, lang)
        trans_items = [translate_text(str(it), lang) for it in items]
        return QtWidgets.QInputDialog.getItem(parent, trans_title, trans_label, trans_items, *args, **kwargs)


def _get_command_resources_safe(cmd_id):
    cmd_obj = _REGISTERED_COMMANDS.get(cmd_id)
    if cmd_obj is not None and hasattr(cmd_obj, "GetResources"):
        try:
            res = dict(cmd_obj.GetResources() or {})
            if "Pixmap" in res:
                res["Pixmap"] = _repair_pixmap_path(res["Pixmap"], _ICONS_DIR_CACHE)
            return res
        except Exception:
            pass
    return {}


def _resolve_category_icon(cat_def, loaded_cmd_ids, icons_dir, fallback_icon):
    icon_file = cat_def.get("icon_file", "")
    if icon_file:
        cand = os.path.join(icons_dir, icon_file).replace("\\", "/")
        if os.path.isfile(cand):
            return cand

    probe_ids = []
    rep_id = cat_def.get("icon_from_cmd", "")
    if rep_id:
        probe_ids.append(rep_id)
    probe_ids.extend(loaded_cmd_ids)

    for cid in probe_ids:
        res = _get_command_resources_safe(cid)
        pix = _repair_pixmap_path(res.get("Pixmap", ""), icons_dir)
        if pix and os.path.isfile(pix):
            return pix
    return fallback_icon


def _build_category_qmenu(parent_widget, cmd_ids):
    menu = QtWidgets.QMenu(parent_widget)
    for cid in cmd_ids:
        res = _get_command_resources_safe(cid)
        label = res.get("MenuText") or cid
        tip = res.get("ToolTip") or ""
        pix = res.get("Pixmap") or ""

        if pix and os.path.isfile(pix):
            action = _QAction(QtGui.QIcon(pix), label, menu)
        else:
            action = _QAction(label, menu)

        if tip:
            action.setToolTip(tip)
            action.setStatusTip(tip)

        action.triggered.connect(lambda checked=False, c=cid: FreeCADGui.runCommand(c))
        menu.addAction(action)
    return menu


class CategoryDropdownCommand:
    def __init__(self, cat_def, loaded_cmd_ids, icon_path):
        self.cat_def = cat_def
        self.loaded_cmd_ids = list(loaded_cmd_ids)
        self.icon_path = icon_path

    def get_label(self):
        import Core.Language as Language
        lang = Language.get_language()
        if lang == "English":
            return _t(self.cat_def.get("label_ja", "Tools"), self.cat_def.get("label_en") or self.cat_def.get("label_ja", "Tools"))
        return self.cat_def.get("label_ja") or self.cat_def.get("label_en", "Tools")

    def GetResources(self):
        label = self.get_label()
        return {
            "Pixmap": self.icon_path,
            "MenuText": label,
            "ToolTip": label,
        }

    def IsActive(self):
        return True

    def Activated(self):
        main_win = FreeCADGui.getMainWindow()
        menu = _build_category_qmenu(main_win, self.loaded_cmd_ids)
        exec_fn = getattr(menu, "exec", None) or getattr(menu, "exec_", None)
        exec_fn(QtGui.QCursor.pos())
        menu.deleteLater()


def _apply_horizontal_dropdown_toolbar(toolbar_name, category_map, retry_count=0):
    main_win = FreeCADGui.getMainWindow()
    if main_win is None:
        return

    target_tb = None
    for tb in main_win.findChildren(QtWidgets.QToolBar):
        if tb.objectName() == toolbar_name or tb.windowTitle() == toolbar_name:
            target_tb = tb
            break

    if target_tb is None:
        if retry_count < 3:
            QtCore.QTimer.singleShot(
                150,
                lambda: _apply_horizontal_dropdown_toolbar(toolbar_name, category_map, retry_count + 1),
            )
        return

    text_beside_icon = _get_text_beside_icon_style()
    instant_popup = _get_instant_popup_mode()
    icon_sz = QtCore.QSize(24, 24)

    target_tb.setToolButtonStyle(text_beside_icon)

    label_to_info = {}
    for cid, info in category_map.items():
        lbl = info["cmd_obj"].get_label()
        label_to_info[lbl] = (cid, info)

    styled_count = 0
    for btn in target_tb.findChildren(QtWidgets.QToolButton):
        act = btn.defaultAction()
        if act is None:
            continue

        matched_info = None
        act_name = act.objectName() or ""
        act_data = str(act.data() or "")
        act_text = (act.text() or "").replace("&", "")

        if act_name in category_map:
            matched_info = category_map[act_name]
        elif act_data in category_map:
            matched_info = category_map[act_data]
        elif act_text in label_to_info:
            matched_info = label_to_info[act_text][1]

        if matched_info is None:
            continue

        cmd_obj = matched_info["cmd_obj"]
        child_ids = matched_info["child_ids"]
        label = cmd_obj.get_label()

        act.setText(label)
        if cmd_obj.icon_path and os.path.isfile(cmd_obj.icon_path):
            act.setIcon(QtGui.QIcon(cmd_obj.icon_path))

        btn.setToolButtonStyle(text_beside_icon)
        btn.setPopupMode(instant_popup)
        btn.setIconSize(icon_sz)
        btn.setStyleSheet(_CATEGORY_BTN_STYLE)

        old_menu = btn.menu()
        if old_menu is not None:
            btn.setMenu(None)
            try:
                old_menu.deleteLater()
            except Exception:
                pass

        new_menu = _build_category_qmenu(btn, child_ids)
        btn.setMenu(new_menu)
        styled_count += 1

    if styled_count == 0 and retry_count < 3:
        QtCore.QTimer.singleShot(
            150,
            lambda: _apply_horizontal_dropdown_toolbar(toolbar_name, category_map, retry_count + 1),
        )


def _find_toolbar(name):
    main_win = FreeCADGui.getMainWindow()
    if main_win is None:
        return None
    for tb in main_win.findChildren(QtWidgets.QToolBar):
        if tb.objectName() == name or tb.windowTitle() == name:
            return tb
    return None


def _arrange_toolbar_rows(names):
    """分類のツールバーが1段に入りきらないときだけ、次の段へ折り返す

    手で別の場所へ移したり、切り離したりしたツールバーには触らない。
    """
    main_win = FreeCADGui.getMainWindow()
    bars = [_find_toolbar(n) for n in names]
    top = QtCore.Qt.TopToolBarArea
    if main_win is None or any(
        b is None or not b.isVisible() or b.isFloating() or main_win.toolBarArea(b) != top for b in bars
    ):
        return
    first = bars[0]
    room = main_win.width()
    # 同じ段の左側に並んでいる、ほかのツールバーの幅
    used = sum(
        tb.sizeHint().width() for tb in main_win.findChildren(QtWidgets.QToolBar)
        if tb not in bars and tb.isVisible() and not tb.isFloating() and main_win.toolBarArea(tb) == top
        and tb.y() == first.y() and tb.x() < first.x()
    )
    if used and used + first.sizeHint().width() > room:
        if not main_win.toolBarBreak(first):
            main_win.insertToolBarBreak(first)
        used = 0
    used += first.sizeHint().width()
    for bar in bars[1:]:
        width = bar.sizeHint().width()
        broken = main_win.toolBarBreak(bar)
        if used + width > room:
            if not broken:
                main_win.insertToolBarBreak(bar)
            used = width
        else:
            if broken:
                main_win.removeToolBarBreak(bar)
            used += width


class _RowKeeper(QtCore.QObject):
    """ウィンドウの幅が変わったら、段の折り返しを決め直す"""

    def __init__(self, main_win, names):
        super(_RowKeeper, self).__init__(main_win)
        self._names = names
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._arrange)
        main_win.installEventFilter(self)

    def later(self):
        self._timer.start()

    def _arrange(self):
        try:
            _arrange_toolbar_rows(self._names)
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"[ClickFactory] Toolbar layout: {e}\n")

    def eventFilter(self, _watched, event):
        if event.type() == QtCore.QEvent.Resize:
            self.later()
        return False


def register_workbench(base_path):
    global _ICONS_DIR_CACHE
    original_addCommand = FreeCADGui.addCommand

    gui_path = base_path.replace('\\', '/')
    icons_dir = os.path.join(gui_path, "icons").replace('\\', '/')
    _ICONS_DIR_CACHE = icons_dir
    FreeCADGui.addIconPath(icons_dir)

    def custom_addCommand(command_name, command_obj):
        if hasattr(command_obj, 'GetResources'):
            orig_get_resources = command_obj.GetResources

            def wrapped_get_resources(*args, **kwargs):
                import Core.Language as Language
                current_lang = Language.get_language()
                res = dict(orig_get_resources(*args, **kwargs) or {})
                if 'Pixmap' in res and res['Pixmap']:
                    res['Pixmap'] = _repair_pixmap_path(res['Pixmap'], icons_dir)
                if 'MenuText' in res and res['MenuText']:
                    res['MenuText'] = translate_text(res['MenuText'], current_lang)
                if 'ToolTip' in res and res['ToolTip']:
                    res['ToolTip'] = translate_text(res['ToolTip'], current_lang)
                return res

            command_obj.GetResources = wrapped_get_resources

        if hasattr(command_obj, 'Activated'):
            orig_activated = command_obj.Activated

            def wrapped_activated(*args, **kwargs):
                try:
                    orig_activated(*args, **kwargs)
                except Exception as e:
                    import traceback
                    import Core.Language as Language
                    FreeCAD.Console.PrintError(traceback.format_exc())

                    doc = FreeCAD.activeDocument()
                    if doc:
                        try:
                            doc.abortTransaction()
                        except Exception:
                            pass

                    main_win = FreeCADGui.getMainWindow()
                    if main_win:
                        main_win.setUpdatesEnabled(True)

                    for widget in QtWidgets.QApplication.topLevelWidgets():
                        if isinstance(widget, QtWidgets.QProgressDialog):
                            widget.close()

                    lang = Language.get_language()
                    err_title = _t("ツール実行エラー", "Tool Execution Error")
                    err_msg = _t(f"処理中に予期せぬエラーが発生しました。\n\n詳細:\n{str(e)}", f"An unexpected error occurred during processing.\n\nDetails:\n{str(e)}")
                    QtWidgets.QMessageBox.critical(None, err_title, err_msg)

            command_obj.Activated = wrapped_activated

        _REGISTERED_COMMANDS[command_name] = command_obj
        original_addCommand(command_name, command_obj)

    ring_icon_path = os.path.join(icons_dir, "main.png").replace('\\', '/')
    const_icon_path = os.path.join(icons_dir, "main1.png").replace('\\', '/')

    def _import_tool_module(folder, module_name):
        candidates = []
        if folder:
            candidates.append(f"Tool.{folder}.{module_name}")
        candidates.append(f"Tool.{module_name}")

        last_err = None
        for mod_path in candidates:
            try:
                return importlib.import_module(mod_path)
            except (ImportError, ModuleNotFoundError) as e:
                # 道具そのものがない場合より、道具の中での失敗のほうを、本当の理由として残す
                if last_err is None or getattr(e, "name", None) != mod_path:
                    last_err = e
        if last_err is not None:
            raise last_err
        return None

    def _load_categories(categories_spec, fallback_icon):
        FreeCADGui.addCommand = custom_addCommand
        cat_cmd_ids = []
        cat_map = {}
        try:
            for cat in categories_spec:
                cat_folder = cat.get("folder", "")
                loaded_children = []
                for tool in cat["tools"]:
                    folder = tool.get("folder", cat_folder)
                    mod_name = tool["module"]
                    try:
                        _import_tool_module(folder, mod_name)
                        registered = set(FreeCADGui.listCommands())
                        if tool["id"] in registered:
                            loaded_children.append(tool["id"])
                        elif tool.get("legacy_id") and tool["legacy_id"] in registered:
                            loaded_children.append(tool["legacy_id"])
                        else:
                            loaded_children.append(tool["id"])
                    except (ImportError, ModuleNotFoundError) as e:     # 黙って消えると、原因が分からない
                        FreeCAD.Console.PrintWarning(f"[ClickFactory] Tool not loaded [{mod_name}]: {e}\n")
                        continue
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(f"[ClickFactory] Tool skipped [{mod_name}]: {str(e)}\n")

                if not loaded_children:
                    continue

                cat_id = cat["id"]
                cat_icon = _resolve_category_icon(cat, loaded_children, icons_dir, fallback_icon)
                cat_cmd_obj = CategoryDropdownCommand(cat, loaded_children, cat_icon)

                original_addCommand(cat_id, cat_cmd_obj)
                cat_cmd_ids.append(cat_id)
                cat_map[cat_id] = {
                    "cat_def": cat,
                    "cmd_obj": cat_cmd_obj,
                    "child_ids": loaded_children,
                }
        finally:
            FreeCADGui.addCommand = original_addCommand

        return cat_cmd_ids, cat_map

    class RingWorkbench(FreeCADGui.Workbench):
        MenuText = "Click Factory"
        ToolTip = "Click Factory Workbench"
        Icon = ring_icon_path
        _toolbar_names = ("Ring Tools", "Ring Tools 2")
        _row_keeper = None

        def GetIcon(self):
            return ring_icon_path

        def Initialize(self):
            cat_cmd_ids, cat_map = _load_categories(RING_CATEGORIES, ring_icon_path)
            self._category_map = cat_map

            if cat_cmd_ids:
                # 2本に分けておき、幅が足りないときは2段に折り返す
                half = (len(cat_cmd_ids) + 1) // 2
                self.appendToolbar(self._toolbar_names[0], cat_cmd_ids[:half])
                self.appendToolbar(self._toolbar_names[1], cat_cmd_ids[half:])
                for cid in cat_cmd_ids:
                    info = cat_map[cid]
                    sub_label = info["cmd_obj"].get_label()
                    self.appendMenu(["&Click Factory", sub_label], info["child_ids"])

        def Activated(self):
            cat_map = getattr(self, "_category_map", None)
            if cat_map:
                for name in self._toolbar_names:
                    QtCore.QTimer.singleShot(
                        0, lambda n=name: _apply_horizontal_dropdown_toolbar(n, cat_map)
                    )
                main_win = FreeCADGui.getMainWindow()
                if main_win is not None:
                    if self._row_keeper is None:
                        self._row_keeper = _RowKeeper(main_win, self._toolbar_names)
                    self._row_keeper.later()

        def GetClassName(self):
            return "Gui::PythonWorkbench"

    class ConstructionWorkbench(FreeCADGui.Workbench):
        MenuText = "Construction"
        ToolTip = "Construction Workbench"
        Icon = const_icon_path
        _toolbar_name = "Construction Tools"

        def GetIcon(self):
            return const_icon_path

        def Initialize(self):
            cat_cmd_ids, cat_map = _load_categories(CONSTRUCTION_CATEGORIES, const_icon_path)
            self._category_map = cat_map

            if cat_cmd_ids:
                self.appendToolbar(self._toolbar_name, cat_cmd_ids)
                for cid in cat_cmd_ids:
                    info = cat_map[cid]
                    sub_label = info["cmd_obj"].get_label()
                    self.appendMenu(["&Construction", sub_label], info["child_ids"])
            check = os.path.join(base_path, "DoNotUpload", "SelfCheck.py")
            if os.path.isfile(check):                       # 開発者用の点検。配布する物には、このフォルダを入れない
                try:
                    spec = importlib.util.spec_from_file_location("ring_selfcheck", check)
                    module = importlib.util.module_from_spec(spec)
                    sys.modules["ring_selfcheck"] = module
                    spec.loader.exec_module(module)
                    self.appendToolbar("Construction Check", ["Construction_SelfCheck"])
                    self.appendMenu("&Construction", ["Construction_SelfCheck"])
                except Exception as e:
                    FreeCAD.Console.PrintWarning(f"[ClickFactory] SelfCheck: {e}\n")

        def Activated(self):
            cat_map = getattr(self, "_category_map", None)
            if cat_map:
                QtCore.QTimer.singleShot(
                    0, lambda: _apply_horizontal_dropdown_toolbar(self._toolbar_name, cat_map)
                )

        def GetClassName(self):
            return "Gui::PythonWorkbench"

    try:
        FreeCADGui.addWorkbench(RingWorkbench())
    except KeyError:
        pass
    try:
        FreeCADGui.addWorkbench(ConstructionWorkbench())
    except KeyError:
        pass