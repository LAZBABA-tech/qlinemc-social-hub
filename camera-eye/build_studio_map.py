#!/usr/bin/env python3
"""
QLineMC Sıfırdan 3 Bölgeli Stüdyo Haritası İnşaatçısı (0, y, 0 merkezli!)
Tek çalıştırmada 3 ayrı sinematik çekim seti kurar:
  - BÖLGE 1 (0, -29, 0)    : Kış Kalesi & Kemerli Piston Köprü Tuzağı + 30 Blok Ganimet Tapınağı
  - BÖLGE 2 (60, -45, 0)   : Gladyatör PvP Düello Kolizyumu (Altın-Kuvars Arena, Tribünler, Alev Sütunları)
  - BÖLGE 3 (-60, -45, 0)  : Zengin vs Fakir Pusu Vadisi (Dev Zümrüt-Elmas Malikane vs Tahta Kulübe & Orman Köprüsü)
"""

import json
import sys
from build_trappvp_arena import build_winter_citadel_arena
from rcon_director import MinecraftRCON, load_config


def build_duel_colosseum(rcon: MinecraftRCON) -> int:
    # Merkez: X=60, Y=-45 (taban), Z=0
    cx, cy, cz = 60, -45, 0
    cmds = [
        f"fill {cx-18} -60 {cz-18} {cx+18} -20 {cz+18} minecraft:air",
        # Dış temel & arena zemini
        f"fill {cx-16} {cy-1} {cz-16} {cx+16} {cy-1} {cz+16} minecraft:smooth_quartz",
        f"fill {cx-12} {cy-1} {cz-12} {cx+12} {cy-1} {cz+12} minecraft:red_sandstone",
        f"fill {cx-6} {cy-1} {cz-6} {cx+6} {cy-1} {cz+6} minecraft:gold_block",
        f"fill {cx-5} {cy-1} {cz-5} {cx+5} {cy-1} {cz+5} minecraft:polished_blackstone",
        f"fill {cx-1} {cy-1} {cz-1} {cx+1} {cy-1} {cz+1} minecraft:emerald_block",
        # 3 kademeli Gladyatör Kolizyum tribün duvarları
        f"fill {cx-16} {cy} {cz-16} {cx+16} {cy+2} {cz+16} minecraft:quartz_bricks hollow",
        f"fill {cx-15} {cy} {cz-15} {cx+15} {cy+6} {cz+15} minecraft:air",
        f"fill {cx-15} {cy} {cz-15} {cx+15} {cy+1} {cz+15} minecraft:red_nether_bricks hollow",
        f"fill {cx-14} {cy} {cz-14} {cx+14} {cy+4} {cz+14} minecraft:air",
        # 4 Dev Altın-Alev Sütunu (sinematik ışık)
        *[
            cmd
            for (ox, oz) in [(-11, -11), (11, -11), (-11, 11), (11, 11)]
            for cmd in [
                f"fill {cx+ox-1} {cy} {cz+oz-1} {cx+ox+1} {cy+7} {cz+oz+1} minecraft:polished_blackstone_bricks",
                f"setblock {cx+ox} {cy+8} {cz+oz} minecraft:netherrack",
                f"setblock {cx+ox} {cy+9} {cz+oz} minecraft:fire",
                f"setblock {cx+ox} {cy+5} {cz+oz} minecraft:glowstone",
            ]
        ],
        # Arenada PvP siper sütunları
        f"fill {cx-4} {cy} {cz-4} {cx-4} {cy+2} {cz-4} minecraft:quartz_pillar",
        f"fill {cx+4} {cy} {cz+4} {cx+4} {cy+2} {cz+4} minecraft:quartz_pillar",
        f"setblock {cx-4} {cy+3} {cz-4} minecraft:lantern",
        f"setblock {cx+4} {cy+3} {cz+4} minecraft:lantern",
    ]
    for c in cmds:
        rcon.command(c)
    return len(cmds)


def build_rich_vs_poor_valley(rcon: MinecraftRCON) -> int:
    # Merkez: X=-60, Y=-45, Z=0
    cx, cy, cz = -60, -45, 0
    cmds = [
        f"fill {cx-18} -60 {cz-20} {cx+18} -20 {cz+20} minecraft:air",
        # Vadi tabanı (lav/su kanalı ile bölünmüş 2 taraf)
        f"fill {cx-16} {cy-4} {cz-18} {cx+16} {cy-1} {cz+18} minecraft:grass_block",
        # Ortadaki derin ayırıcı dere/kanyon (Z=-3..3)
        f"fill {cx-16} {cy-4} {cz-3} {cx+16} {cy-1} {cz+3} minecraft:air",
        f"fill {cx-16} {cy-5} {cz-3} {cx+16} {cy-5} {cz+3} minecraft:deepslate_bricks",
        f"fill {cx-16} {cy-4} {cz-3} {cx+16} {cy-4} {cz+3} minecraft:water",
        # KUZEY TARAF (Z=-16..-5): ZENGİN OYUNCUNUN DEV ZÜMRÜT & ELMAS MALİKANESİ!
        f"fill {cx-7} {cy} {cz-16} {cx+7} {cy+7} {cz-7} minecraft:quartz_block hollow",
        f"fill {cx-6} {cy+1} {cz-15} {cx+6} {cy+6} {cz-8} minecraft:air",
        f"fill {cx-7} {cy} {cz-16} {cx-7} {cy+8} {cz-16} minecraft:emerald_block",
        f"fill {cx+7} {cy} {cz-16} {cx+7} {cy+8} {cz-16} minecraft:emerald_block",
        f"fill {cx-7} {cy} {cz-7} {cx-7} {cy+8} {cz-7} minecraft:diamond_block",
        f"fill {cx+7} {cy} {cz-7} {cx+7} {cy+8} {cz-7} minecraft:diamond_block",
        f"fill {cx-8} {cy+8} {cz-17} {cx+8} {cy+8} {cz-6} minecraft:gold_block",
        f"fill {cx-2} {cy} {cz-7} {cx+2} {cy+3} {cz-7} minecraft:air",  # Malikane girişi
        f"fill {cx-5} {cy+2} {cz-7} {cx-4} {cy+4} {cz-7} minecraft:cyan_stained_glass",
        f"fill {cx+4} {cy+2} {cz-7} {cx+5} {cy+4} {cz-7} minecraft:cyan_stained_glass",
        f"fill {cx-2} {cy-1} {cz-6} {cx+2} {cy-1} {cz-4} minecraft:gold_block",
        f"setblock {cx-3} {cy+1} {cz-6} minecraft:sea_lantern",
        f"setblock {cx+3} {cy+1} {cz-6} minecraft:sea_lantern",
        # GÜNEY TARAF (Z=6..15): FAKİR TUZAKÇININ TOPRAK & MEŞE KULÜBESİ!
        f"fill {cx-4} {cy} {cz+8} {cx+4} {cy+3} {cz+14} minecraft:dirt hollow",
        f"fill {cx-3} {cy} {cz+9} {cx+3} {cy+2} {cz+13} minecraft:air",
        f"fill {cx-4} {cy+4} {cz+8} {cx+4} {cy+4} {cz+14} minecraft:oak_planks",
        f"fill {cx-1} {cy} {cz+8} {cx+1} {cy+2} {cz+8} minecraft:air",
        f"setblock {cx-2} {cy+1} {cz+7} minecraft:torch",
        f"setblock {cx+2} {cy+1} {cz+7} minecraft:torch",
        f"setblock {cx+2} {cy} {cz+6} minecraft:chest[facing=north]",
        # İki dünyayı bağlayan dar tuzaklı meşe köprü (Z=-3..3)
        f"fill {cx-2} {cy-1} {cz-3} {cx+2} {cy-1} {cz+3} minecraft:oak_planks",
        f"fill {cx-3} {cy} {cz-3} {cx-3} {cy} {cz+3} minecraft:oak_fence",
        f"fill {cx+3} {cy} {cz-3} {cx+3} {cy} {cz+3} minecraft:oak_fence",
        f"setblock {cx} {cy} {cz} minecraft:stone_pressure_plate",
        f"setblock {cx-1} {cy} {cz} minecraft:redstone_wire",
        f"setblock {cx+1} {cy} {cz} minecraft:redstone_wire",
        # Dekor ağaçlar
        f"fill {cx-12} {cy} {cz+8} {cx-12} {cy+4} {cz+8} minecraft:oak_log",
        f"fill {cx-14} {cy+3} {cz+6} {cx-10} {cy+5} {cz+10} minecraft:oak_leaves",
        f"fill {cx+12} {cy} {cz-10} {cx+12} {cy+4} {cz-10} minecraft:spruce_log",
        f"fill {cx+10} {cy+3} {cz-12} {cx+14} {cy+5} {cz-8} minecraft:spruce_leaves",
    ]
    for c in cmds:
        rcon.command(c)
    return len(cmds)


def main():
    cfg = load_config()
    with MinecraftRCON(cfg["host"], int(cfg["port"]), cfg["password"]) as rcon:
        # 3 bölgenin tamamını (-96..+96) zorla yükle ki unloaded chunk yüzünden hiçbir /fill boşa gitmesin!
        rcon.command("forceload add -96 -48 96 48")
        r1 = build_winter_citadel_arena(rcon)
        c2 = build_duel_colosseum(rcon)
        c3 = build_rich_vs_poor_valley(rcon)
    out = {
        "ok": True,
        "map_name": "QLineMC 3-Bölgeli Stüdyo Haritası (Merkez 0,0)",
        "zones": {
            "1_winter_citadel_trappvp": {"center": [0, -29, 0], "cmds": r1["commands_executed"]},
            "2_gladiator_pvp_colosseum": {"center": [60, -45, 0], "cmds": c2},
            "3_rich_vs_poor_valley": {"center": [-60, -45, 0], "cmds": c3},
        },
        "total_commands": r1["commands_executed"] + c2 + c3,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
