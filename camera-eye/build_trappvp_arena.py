#!/usr/bin/env python3
"""
QLineMC Yeni Arazî v2 — "Kış Kalesi & TrapPvP Kanyon Arenası" (RCON İnşaatçısı)
Resmi yılbaşı/zümrüt QLINE logosuyla uyumlu, çok katmanlı sinematik TrapPvP arazisi:
  - Doğal kademeli karlı uçurum kanyonu + donmuş buz şelaleleri
  - 4 köşede siperlikli Gotik Obsidyen-Zümrüt Kale Kuleleri (deniz fenerleri, yeşil camlar, karlı çatılar)
  - Köprü altında kemer destekli Ortaçağ Savaş Köprüsü + zincirden sarkan ruh fenerleri
  - Köprü ortasında kamufle Yapışkan Piston + Redstone + Basınç Plakalı ölüm tuzağı + sahte yem sandığı
  - 30 blok aşağıda zümrüt çerçeveli Ganimet Tapınağı + akıcı lav hendekleri + sütunlar
  - Gökyüzünde süzülen dev QLineMC Zümrüt Kristali (sinematik arka plan)
"""

import json
import sys
from rcon_director import MinecraftRCON, load_config


def build_winter_citadel_arena(rcon: MinecraftRCON) -> dict:
    cmds = [
        "gamerule doDaylightCycle false",
        "gamerule doWeatherCycle false",
        "gamerule doMobSpawning false",
        "time set 4500",  # Altın-sabah açılı güneş (QLineSoft shader ile en epik açı!)
        "weather clear",
        "setworldspawn 0 -29 -14",
        # 1. Geniş alan temizliği
        "fill -26 -60 -26 26 -4 26 minecraft:air",
        # 2. Kanyon tabanı (Y=-60..-59)
        "fill -24 -60 -24 24 -59 24 minecraft:deepslate_tiles",
        # 3. Dış kanyon kayalık kabuğu (kademeli teraslı görünüm)
        "fill -24 -58 -24 24 -30 24 minecraft:deepslate_bricks hollow",
        "fill -23 -29 -23 23 -6 23 minecraft:air",
        # İç kanyon kademeli kaya çıkıntıları (doğal uçurum derinliği)
        "fill -23 -58 -23 -20 -38 23 minecraft:cobbled_deepslate",
        "fill 20 -58 -23 23 -38 23 minecraft:cobbled_deepslate",
        "fill -20 -58 -23 20 -38 -20 minecraft:cobbled_deepslate",
        "fill -20 -58 20 20 -38 23 minecraft:cobbled_deepslate",
        # Kanyon duvarlarından akan donmuş buz şelaleleri (QLine kış teması!)
        "fill -20 -57 -5 -20 -31 -3 minecraft:blue_ice",
        "fill 20 -57 3 20 -31 5 minecraft:blue_ice",
        "fill -20 -57 4 -20 -31 5 minecraft:packed_ice",
        "fill 20 -57 -5 20 -31 -4 minecraft:packed_ice",
        # 4. Üst Kale Terasları & Kar Örtüsü (Y=-30)
        "fill -24 -30 -24 24 -30 -12 minecraft:polished_deepslate",
        "fill -24 -30 12 24 -30 24 minecraft:polished_deepslate",
        "fill -24 -30 -12 -15 -30 12 minecraft:polished_deepslate",
        "fill 15 -30 -12 24 -30 12 minecraft:polished_deepslate",
        # Kar kaplı dış yürüyüş yolları & yeşil zümrüt şeritler
        "fill -22 -29 -22 22 -29 -14 minecraft:snow",
        "fill -22 -29 14 22 -29 22 minecraft:snow",
        "fill -14 -30 -13 14 -30 -13 minecraft:emerald_block",
        "fill -14 -30 13 14 -30 13 minecraft:emerald_block",
        # 5. 4 Görkemli Gotik Obsidyen-Zümrüt Kale Kulesi (burçlu + karlı + parlayan pencereli)
        *[
            cmd
            for (sx, sz) in [(-22, -22), (17, -22), (-22, 17), (17, 17)]
            for cmd in [
                f"fill {sx} -29 {sz} {sx+5} -13 {sz+5} minecraft:crying_obsidian hollow",
                f"fill {sx+1} -28 {sz+1} {sx+4} -14 {sz+4} minecraft:air",
                f"fill {sx-1} -13 {sz-1} {sx+6} -13 {sz+6} minecraft:polished_deepslate_slab",
                f"fill {sx+1} -12 {sz+1} {sx+4} -11 {sz+4} minecraft:emerald_block",
                f"fill {sx+2} -10 {sz+2} {sx+3} -9 {sz+3} minecraft:sea_lantern",
                f"fill {sx+2} -8 {sz+2} {sx+3} -8 {sz+3} minecraft:snow_block",
                f"fill {sx+2} -24 {sz} {sx+3} -19 {sz} minecraft:lime_stained_glass",
                f"fill {sx+2} -24 {sz+5} {sx+3} -19 {sz+5} minecraft:lime_stained_glass",
            ]
        ],
        # Çam ağaçları (kış atmosferi — kale köşeleri)
        "fill -12 -29 -19 -12 -24 -19 minecraft:spruce_log",
        "fill -14 -25 -21 -10 -23 -17 minecraft:spruce_leaves",
        "fill -13 -22 -20 -11 -21 -18 minecraft:spruce_leaves",
        "setblock -12 -20 -19 minecraft:snow",
        "fill 12 -29 -19 12 -24 -19 minecraft:spruce_log",
        "fill 10 -25 -21 14 -23 -17 minecraft:spruce_leaves",
        "fill 11 -22 -20 13 -21 -18 minecraft:spruce_leaves",
        "setblock 12 -20 -19 minecraft:snow",
        "fill -12 -29 19 -12 -24 19 minecraft:spruce_log",
        "fill -14 -25 17 -10 -23 21 minecraft:spruce_leaves",
        "fill 12 -29 19 12 -24 19 minecraft:spruce_log",
        "fill 10 -25 17 14 -23 21 minecraft:spruce_leaves",
        # 6. Gökyüzünde Süzülen Dev QLineMC Zümrüt Kristali (Y=-12..-5)
        "setblock 0 -13 0 minecraft:sea_lantern",
        "fill -1 -12 -1 1 -10 1 minecraft:emerald_block",
        "setblock 0 -9 0 minecraft:sea_lantern",
        "setblock 0 -8 0 minecraft:emerald_block",
        "setblock 0 -14 0 minecraft:emerald_block",
        # 7. Kemerli Ortaçağ TrapPvP Savaş Köprüsü (X=-2..2, Y=-30, Z=-13..13)
        "fill -2 -30 -13 2 -30 13 minecraft:stone_bricks",
        "fill -2 -31 -13 2 -31 -8 minecraft:deepslate_brick_slab[type=top]",
        "fill -2 -31 8 2 -31 13 minecraft:deepslate_brick_slab[type=top]",
        # Köprü yan korkulukları + fener direkleri
        "fill -3 -29 -12 -3 -29 12 minecraft:deepslate_brick_wall",
        "fill 3 -29 -12 3 -29 12 minecraft:deepslate_brick_wall",
        "fill -3 -28 -9 -3 -26 -9 minecraft:spruce_fence",
        "fill 3 -28 -9 3 -26 -9 minecraft:spruce_fence",
        "fill -3 -28 9 -3 -26 9 minecraft:spruce_fence",
        "fill 3 -28 9 3 -26 9 minecraft:spruce_fence",
        "setblock -3 -25 -9 minecraft:soul_lantern",
        "setblock 3 -25 -9 minecraft:soul_lantern",
        "setblock -3 -25 9 minecraft:soul_lantern",
        "setblock 3 -25 9 minecraft:soul_lantern",
        "setblock -3 -28 0 minecraft:lantern",
        "setblock 3 -28 0 minecraft:lantern",
        # 8. GERÇEK ÇALIŞAN PİSTON TUZAĞI (Köprü Ortası Z=-1..1) + Yem Sandığı!
        "fill -3 -31 -2 -3 -31 2 minecraft:obsidian",
        "fill 3 -31 -2 3 -31 2 minecraft:obsidian",
        "setblock -2 -30 -1 minecraft:sticky_piston[facing=east]",
        "setblock -2 -30 0 minecraft:sticky_piston[facing=east]",
        "setblock -2 -30 1 minecraft:sticky_piston[facing=east]",
        "setblock 2 -30 -1 minecraft:sticky_piston[facing=west]",
        "setblock 2 -30 0 minecraft:sticky_piston[facing=west]",
        "setblock 2 -30 1 minecraft:sticky_piston[facing=west]",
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
        # 9. Çukur Dibi Ganimet Tapınağı (Y=-58) — lav hendekleri + zümrüt podyum + sütunlar
        "fill -19 -58 -19 19 -58 19 minecraft:lava",
        "fill -8 -58 -8 8 -58 8 minecraft:obsidian",
        "fill -6 -58 -6 6 -58 6 minecraft:emerald_block",
        "fill -5 -58 -5 5 -58 5 minecraft:polished_deepslate",
        # Ganimet tapınağı 4 köşe sütunu + fener
        "fill -6 -57 -6 -6 -51 -6 minecraft:deepslate_bricks",
        "setblock -6 -50 -6 minecraft:soul_lantern",
        "fill 6 -57 -6 6 -51 -6 minecraft:deepslate_bricks",
        "setblock 6 -50 -6 minecraft:soul_lantern",
        "fill -6 -57 6 -6 -51 6 minecraft:deepslate_bricks",
        "setblock -6 -50 6 minecraft:soul_lantern",
        "fill 6 -57 6 6 -51 6 minecraft:deepslate_bricks",
        "setblock 6 -50 6 minecraft:soul_lantern",
        # Hazine sandıkları ve parlayan ganimetler
        "setblock -3 -57 -3 minecraft:chest[facing=south]",
        "setblock 3 -57 -3 minecraft:chest[facing=south]",
        "setblock -3 -57 3 minecraft:chest[facing=north]",
        "setblock 3 -57 3 minecraft:chest[facing=north]",
        "kill @e[type=minecraft:item]",
        'summon minecraft:item 0 -57 0 {Item:{id:"minecraft:netherite_chestplate",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item 1.5 -57 0 {Item:{id:"minecraft:totem_of_undying",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item -1.5 -57 0.5 {Item:{id:"minecraft:enchanted_golden_apple",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item 0 -57 1.5 {Item:{id:"minecraft:netherite_sword",count:1},PickupDelay:32767,Age:-32768}',
    ]

    for c in cmds:
        rcon.command(c)
    return {
        "ok": True,
        "arena": "QLineMC Kış Kalesi & TrapPvP Kanyon Arenası v2",
        "commands_executed": len(cmds),
        "center": {"x": 0, "y": -29, "z": 0},
    }


def main():
    cfg = load_config()
    with MinecraftRCON(cfg["host"], int(cfg["port"]), cfg["password"]) as rcon:
        res = build_winter_citadel_arena(rcon)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
