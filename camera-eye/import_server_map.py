#!/usr/bin/env python3
"""
QLineMC Gerçek Sunucu Haritası İçe Aktarıcı (camera-eye/import_server_map.py)
-----------------------------------------------------------------------------
Gerçek QLineMC sunucunuzdaki harita klasörünü veya .zip arşivini doğrudan yerel
stüdyo sunucusuna (`test-server/world`) güvenli biçimde aktarır:
  1. Mevcut `test-server/world` klasörünü yedekler (`test-server/world_backup_<ts>`).
  2. Verilen .zip veya klasör içinden `level.dat` bulunan gerçek harita kökünü otomatik bulur.
  3. `test-server/world` içine kopyalar, `session.lock` dosyasını temizler.
  4. `server.properties` içinde `enforce-secure-profile=false` ve `online-mode=false`
     ayarlarını doğrular (böylece kayıtlarda Minecraft sohbet doğrulama bildirimi çıkmaz!).
  5. İsteğe bağlı (`--scan`) olarak sunucu açıksa `MapAdapter v2.0` ile yeni haritayı
     3D tarayıp tuzakları, köprüleri, lavları ve açık kamera açılarını otomatik tanımlar.

Kullanım:
  python camera-eye/import_server_map.py --source "C:\\yol\\trappvp_map.zip"
  python camera-eye/import_server_map.py --source "C:\\yol\\world_klasoru" --zone trappvp_real --scan
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
TEST_SERVER_DIR = ROOT_DIR / "test-server"
WORLD_DIR = TEST_SERVER_DIR / "world"
SERVER_PROPS = TEST_SERVER_DIR / "server.properties"


def find_world_root(base: Path) -> Path:
    """Verilen klasörde `level.dat` barındıran gerçek Minecraft dünya kökünü bulur."""
    if (base / "level.dat").exists():
        return base
    for cand in base.rglob("level.dat"):
        return cand.parent
    raise FileNotFoundError(
        f"'{base}' içinde 'level.dat' bulunamadı. Geçerli bir Minecraft dünya klasörü veya .zip verin."
    )


def clean_server_properties() -> None:
    """Kaydedilen videolarda sağ üstte çıkan Minecraft sohbet uyarısını ve BOM hatasını temizler."""
    if not SERVER_PROPS.exists():
        return
    raw = SERVER_PROPS.read_text(encoding="utf-8-sig", errors="ignore")
    lines = []
    seen = set()
    overrides = {
        "enforce-secure-profile": "false",
        "online-mode": "false",
        "enable-rcon": "true",
        "level-name": "world",
        "spawn-protection": "0",
    }
    for ln in raw.splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or "=" not in s:
            lines.append(ln)
            continue
        k = s.split("=", 1)[0].strip()
        if k in seen:
            continue
        seen.add(k)
        if k in overrides:
            lines.append(f"{k}={overrides[k]}")
        else:
            lines.append(ln)
    for k, v in overrides.items():
        if k not in seen:
            lines.append(f"{k}={v}")
    SERVER_PROPS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def import_map(source_path: Path, zone_name: str = "qlinemc_real_map", scan_after: bool = False) -> dict:
    source_path = source_path.expanduser().resolve()
    if not source_path.exists():
        raise FileNotFoundError(f"Harita kaynağı bulunamadı: {source_path}")

    TEST_SERVER_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = None
    if WORLD_DIR.exists():
        backup_path = TEST_SERVER_DIR / f"world_backup_{int(time.time())}"
        shutil.move(str(WORLD_DIR), str(backup_path))

    ignore_live = shutil.ignore_patterns("session.lock", "*.tmp", "uid.dat")
    try:
        if source_path.is_file() and source_path.suffix.lower() == ".zip":
            with tempfile.TemporaryDirectory(prefix="qlinemc_map_import_") as tmp:
                tmp_dir = Path(tmp)
                with zipfile.ZipFile(source_path, "r") as zf:
                    # Zip-slip güvenliği
                    for member in zf.infolist():
                        target = (tmp_dir / member.filename).resolve()
                        if not str(target).startswith(str(tmp_dir.resolve())):
                            raise ValueError(f"Güvensiz zip yolu engellendi: {member.filename}")
                    zf.extractall(tmp_dir)
                world_src = find_world_root(tmp_dir)
                shutil.copytree(world_src, WORLD_DIR, ignore=ignore_live)
        elif source_path.is_dir():
            world_src = find_world_root(source_path)
            shutil.copytree(world_src, WORLD_DIR, ignore=ignore_live)
        else:
            raise ValueError("Kaynak bir .zip arşivi veya Minecraft dünya klasörü olmalıdır.")

        # Eski sunucu kilidini temizle
        lock_file = WORLD_DIR / "session.lock"
        if lock_file.exists():
            lock_file.unlink()

        clean_server_properties()
    except Exception:
        # Hata olursa eski dünyayı geri yükle
        if WORLD_DIR.exists():
            shutil.rmtree(WORLD_DIR, ignore_errors=True)
        if backup_path and backup_path.exists():
            shutil.move(str(backup_path), str(WORLD_DIR))
        raise

    scan_res = None
    if scan_after:
        adapter = ROOT_DIR / "camera-eye" / "map_adapter.py"
        proc = subprocess.run(
            [sys.executable, str(adapter), "--action", "scan", "--zone", zone_name],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if proc.returncode == 0:
            try:
                scan_res = json.loads(proc.stdout.strip())
            except Exception:
                scan_res = {"raw": proc.stdout[-400:]}
        else:
            scan_res = {"ok": False, "note": "Sunucu şu an kapalı olabilir; sunucuyu açıp panelden 'Bu Haritaya Adapte Ol' tuşuna basın."}

    region_count = len(list((WORLD_DIR / "region").glob("*.mca"))) if (WORLD_DIR / "region").exists() else 0
    return {
        "ok": True,
        "imported_from": str(source_path),
        "world_dir": str(WORLD_DIR),
        "backup_dir": str(backup_path) if backup_path else None,
        "region_files": region_count,
        "zone_name": zone_name,
        "server_properties_cleaned": True,
        "scan": scan_res,
    }


def main():
    parser = argparse.ArgumentParser(description="QLineMC Gerçek Sunucu Haritası İçe Aktarıcı")
    parser.add_argument("--source", help="Harita .zip dosyası veya dünya klasörü yolu")
    parser.add_argument("--zone", default="qlinemc_real_map", help="MapAdapter profil adı")
    parser.add_argument("--scan", action="store_true", help="İçe aktarma sonrası 3D harita taraması yap")
    parser.add_argument("--clean-props-only", action="store_true", help="Sadece server.properties ayarlarını temizle")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    if args.clean_props_only:
        clean_server_properties()
        print(json.dumps({"ok": True, "server_properties_cleaned": True}, ensure_ascii=False, indent=2))
        return

    if not args.source:
        parser.error("--source gereklidir (veya --clean-props-only kullanın)")
    res = import_map(Path(args.source), zone_name=args.zone, scan_after=args.scan)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
