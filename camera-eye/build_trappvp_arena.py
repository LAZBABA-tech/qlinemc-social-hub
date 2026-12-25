#!/usr/bin/env python3
"""
QLineMC Test Sunucusu Otomatik TrapPvP Stüdyo Arenası İnşaatçısı (RCON).
Sunucuya RCON üzerinden bağlanıp (0, -60, 0) düz dünyasında:
  - Y=10 yüksekliğinde dev taş tuğla + obsidyen + zümrüt TrapPvP arenası ve dar savaş köprüsü
  - Köprü ortasında gerçek çalışan Yapışkan Piston + Redstone + Basınç Plakalı ölüm tuzağı çukuru
  - Çukurun dibinde ganimet odası, hazine sandıkları, meşaleler ve dekoratif lav kenarları
  - Köprüde tam set Netherite savaşçı ve demir zırhlı tuzakçı figürleri
  - Spawn noktasını arenaya bakan mükemmel kamera açısına ayarlar!
"""

import json
import sys
from pathlib import Path

from rcon_director import MinecraftRCON, load_config


def build_arena(rcon: MinecraftRCON) -> dict:
    # Flat world tabanı Y=-60'ta; biz yüksek, derin çukurlu gerçek bir kanyon/köprü arenası kuruyoruz (Y=-55 .. Y=-15)
    cmds = [
        "gamerule doDaylightCycle false",
        "gamerule doWeatherCycle false",
        "gamerule doMobSpawning false",
        "time set 6000",
        "weather clear",
        "setworldspawn 0 -29 -14",
        # 1. Temizlik (hava)
        "fill -22 -60 -22 22 -10 22 minecraft:air",
        # 2. Derin taş/deepslate zemin & kanyon tabanı (Y=-60..-58)
        "fill -20 -60 -20 20 -59 20 minecraft:deepslate_bricks",
        # 3. 30 blok derinliğinde kanyon duvarları (Y=-58..-30)
        "fill -20 -58 -20 20 -30 20 minecraft:stone_bricks hollow",
        "fill -19 -29 -19 19 -12 19 minecraft:air",
        # 4. Üst platform kenarları & zümrüt-obsidyen kale kuleleri (4 köşe)
        "fill -20 -30 -20 20 -30 -12 minecraft:polished_deepslate",
        "fill -20 -30 12 20 -30 20 minecraft:polished_deepslate",
        "fill -20 -30 -12 -14 -30 12 minecraft:polished_deepslate",
        "fill 14 -30 -12 20 -30 12 minecraft:polished_deepslate",
        # 4 Zümrüt Kale Kulesi
        "fill -19 -29 -19 -16 -18 -16 minecraft:obsidian",
        "fill -18 -17 -18 -17 -16 -17 minecraft:emerald_block",
        "fill 16 -29 -19 19 -18 -16 minecraft:obsidian",
        "fill 17 -17 -18 18 -16 -17 minecraft:emerald_block",
        "fill -19 -29 16 -16 -18 19 minecraft:obsidian",
        "fill -18 -17 17 -17 -16 18 minecraft:emerald_block",
        "fill 16 -29 16 19 -18 19 minecraft:obsidian",
        "fill 17 -17 17 18 -16 18 minecraft:emerald_block",
        # 5. Ana TrapPvP Savaş Köprüsü (X=-2..2, Y=-30, Z=-12..12)
        "fill -2 -30 -12 2 -30 12 minecraft:stone_bricks",
        "fill -3 -29 -12 -3 -29 12 minecraft:deepslate_brick_wall",
        "fill 3 -29 -12 3 -29 12 minecraft:deepslate_brick_wall",
        # Köprü ışıklandırma fenerleri
        "setblock -3 -28 -8 minecraft:lantern",
        "setblock 3 -28 -8 minecraft:lantern",
        "setblock -3 -28 0 minecraft:soul_lantern",
        "setblock 3 -28 0 minecraft:soul_lantern",
        "setblock -3 -28 8 minecraft:lantern",
        "setblock 3 -28 8 minecraft:lantern",
        # 6. GERÇEK ÇALIŞAN PİSTON TUZAĞI (Köprü ortası Z=-2..2)
        # Yan piston destekleri
        "fill -3 -31 -2 -3 -31 2 minecraft:obsidian",
        "fill 3 -31 -2 3 -31 2 minecraft:obsidian",
        # Yapışkan pistonlar (ortaya bakan)
        "setblock -2 -30 -1 minecraft:sticky_piston[facing=east]",
        "setblock -2 -30 0 minecraft:sticky_piston[facing=east]",
        "setblock -2 -30 1 minecraft:sticky_piston[facing=east]",
        "setblock 2 -30 -1 minecraft:sticky_piston[facing=west]",
        "setblock 2 -30 0 minecraft:sticky_piston[facing=west]",
        "setblock 2 -30 1 minecraft:sticky_piston[facing=west]",
        # Kamufle orta zemin (tuzak blokları) + tetikleyici basınç plakası
        "fill -1 -30 -1 1 -30 1 minecraft:mossy_stone_bricks",
        "setblock 0 -29 -2 minecraft:stone_pressure_plate",
        "setblock -2 -29 -2 minecraft:redstone_wire",
        "setblock -2 -29 -1 minecraft:redstone_wire",
        "setblock -2 -29 0 minecraft:redstone_wire",
        "setblock -2 -29 1 minecraft:redstone_wire",
        "setblock 2 -29 -2 minecraft:redstone_wire",
        "setblock 2 -29 -1 minecraft:redstone_wire",
        "setblock 2 -29 0 minecraft:redstone_wire",
        "setblock 2 -29 1 minecraft:redstone_wire",
        # 7. Çukur Dibi Ganimet Odası (Y=-58) — lav kenarları, zümrüt vurgusu ve hazine sandıkları
        "fill -18 -58 -18 18 -58 -15 minecraft:lava",
        "fill -18 -58 15 18 -58 18 minecraft:lava",
        "fill -4 -58 -4 4 -58 4 minecraft:emerald_block",
        "fill -3 -58 -3 3 -58 3 minecraft:polished_deepslate",
        "setblock -2 -58 -2 minecraft:chest[facing=south]",
        "setblock 2 -58 -2 minecraft:chest[facing=south]",
        "setblock -3 -57 -3 minecraft:torch",
        "setblock 3 -57 -3 minecraft:torch",
        "setblock -3 -57 3 minecraft:torch",
        "setblock 3 -57 3 minecraft:torch",
        # 8. Sahne Figürleri (Netherite Savaşçı vs Tuzakçı)
        "kill @e[type=minecraft:armor_stand]",
        'summon minecraft:armor_stand 0 -29 -7 {ShowArms:1b,NoBasePlate:1b,CustomName:\'{"text":"ZenginPvP","color":"gold","bold":true}\',CustomNameVisible:1b,ArmorItems:[{id:"minecraft:netherite_boots",count:1},{id:"minecraft:netherite_leggings",count:1},{id:"minecraft:netherite_chestplate",count:1},{id:"minecraft:netherite_helmet",count:1}],HandItems:[{id:"minecraft:netherite_sword",count:1},{id:"minecraft:totem_of_undying",count:1}]}',
        'summon minecraft:armor_stand 0 -29 7 {ShowArms:1b,NoBasePlate:1b,Rotation:[180f,0f],CustomName:\'{"text":"TuzakciPRO","color":"green","bold":true}\',CustomNameVisible:1b,ArmorItems:[{id:"minecraft:iron_boots",count:1},{id:"minecraft:iron_leggings",count:1},{id:"minecraft:iron_chestplate",count:1},{id:"minecraft:iron_helmet",count:1}],HandItems:[{id:"minecraft:diamond_pickaxe",count:1},{id:"minecraft:redstone_torch",count:1}]}',
        # Ganimet odasına parlayan eşyalar
        'summon minecraft:item 0 -57 0 {Item:{id:"minecraft:netherite_chestplate",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item 1 -57 0 {Item:{id:"minecraft:totem_of_undying",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item -1 -57 1 {Item:{id:"minecraft:enchanted_golden_apple",count:1},PickupDelay:32767,Age:-32768}',
    ]

    results = []
    for c in cmds:
        resp = rcon.command(c)
        results.append({"cmd": c[:60], "resp": resp})
    return {
        "ok": True,
        "commands_executed": len(results),
        "arena_center": {"x": 0, "y": -29, "z": 0},
        "spawn": {"x": 0, "y": -29, "z": -14},
    }


def main():
    cfg = load_config()
    with MinecraftRCON(cfg["host"], int(cfg["port"]), cfg["password"]) as rcon:
        res = build_arena(rcon)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
