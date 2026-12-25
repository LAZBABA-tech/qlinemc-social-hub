package net.qlinemc.cam;

import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.World;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;
import org.bukkit.scheduler.BukkitTask;
import org.bukkit.util.Vector;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * QLineCam — 20 TPS (her 50ms) SIFIR TAKILMA sinematik kamera ve TrapPvP sahne kontrol eklentisi.
 * RCON'dan sadece 1 komut atilir, sunucu icinde Catmull-Rom / Smooth-Ease egrisiyle
 * kamera yag gibi akar ve istege bagli canli oyuncuyu (Look-At Tracking) takip eder.
 */
public class QLineCamPlugin extends JavaPlugin {

    private final Map<UUID, BukkitTask> activeTasks = new HashMap<>();

    @Override
    public void onEnable() {
        getLogger().info("QLineCam 20-TPS Sinematik Kamera Eklentisi aktif!");
    }

    @Override
    public void onDisable() {
        activeTasks.values().forEach(BukkitTask::cancel);
        activeTasks.clear();
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (args.length == 0) {
            sender.sendMessage("Kullanim: /qcam <path|stop|trap>");
            return true;
        }
        String sub = args[0].toLowerCase();

        if (sub.equals("trap")) {
            String mode = args.length > 1 ? args[1].toLowerCase() : "open";
            World w = Bukkit.getWorlds().get(0);
            Material fillMat = mode.equals("close") ? Material.MOSSY_STONE_BRICKS : Material.AIR;
            for (int x = -1; x <= 1; x++) {
                for (int z = -1; z <= 1; z++) {
                    w.getBlockAt(x, -30, z).setType(fillMat);
                }
            }
            Location center = new Location(w, 0.5, -29.0, 0.5);
            if (!mode.equals("close")) {
                w.playSound(center, Sound.BLOCK_PISTON_CONTRACT, 2.0f, 0.8f);
                w.spawnParticle(Particle.EXPLOSION, center, 4, 0.8, 0.4, 0.8, 0.05);
                w.spawnParticle(Particle.FLAME, center, 45, 1.2, 0.5, 1.2, 0.08);
            } else {
                w.getBlockAt(0, -29, -2).setType(Material.STONE_PRESSURE_PLATE);
            }
            sender.sendMessage("TrapPvP tuzak durumu: " + mode);
            return true;
        }

        if (sub.equals("stop") && args.length >= 2) {
            Player cam = Bukkit.getPlayerExact(args[1]);
            if (cam != null) {
                stopCamera(cam.getUniqueId());
                sender.sendMessage("Kamera durduruldu: " + cam.getName());
            }
            return true;
        }

        if (sub.equals("path") && args.length >= 4) {
            Player cam = Bukkit.getPlayerExact(args[1]);
            if (cam == null) {
                sender.sendMessage("Kamera oyuncusu online degil: " + args[1]);
                return true;
            }
            String pathType = args[2].toLowerCase();
            double seconds = 16.0;
            try {
                seconds = Math.max(3.0, Math.min(90.0, Double.parseDouble(args[3])));
            } catch (NumberFormatException ignored) {}
            String targetName = args.length >= 5 ? args[4] : "";

            startPath(cam, pathType, seconds, targetName);
            sender.sendMessage("QLineCam basladi: " + cam.getName() + " -> " + pathType + " (" + seconds + "s)");
            return true;
        }

        sender.sendMessage("Kullanim: /qcam path <kamera> <trappvp|orbit|dive> <saniye> [hedefOyuncu]");
        return true;
    }

    private void stopCamera(UUID id) {
        BukkitTask prev = activeTasks.remove(id);
        if (prev != null) prev.cancel();
    }

    private void startPath(Player cam, String pathType, double seconds, String targetName) {
        stopCamera(cam.getUniqueId());
        cam.setGameMode(GameMode.SPECTATOR);
        cam.setFlySpeed(0.05f);
        cam.addPotionEffect(new PotionEffect(PotionEffectType.NIGHT_VISION, 20 * 600, 0, false, false));

        World w = cam.getWorld();
        int totalTicks = (int) Math.round(seconds * 20.0);

        // Keyframe dizileri: {x, y, z, lookX, lookY, lookZ}
        double[][] keyframes;
        if (pathType.equals("dive")) {
            keyframes = new double[][]{
                {16.0, -14.0, -16.0, 0.5, -29.0, 0.5},
                {8.0, -21.0, -7.0, 0.5, -29.5, 0.5},
                {2.5, -27.5, -2.5, 0.5, -45.0, 0.5},
                {2.0, -48.0, -3.5, 0.5, -57.0, 0.5},
                {-4.0, -54.0, 4.0, 0.5, -57.0, 0.5}
            };
        } else if (pathType.equals("duel")) {
            // Bolge 2 (X=60, Y=-45, Z=0): Gladyator PvP Duello Kolizyumu 360 yakin aksiyon takibi
            keyframes = new double[][]{
                {70.0, -39.5, -10.0, 60.0, -43.5, 0.0},
                {71.5, -41.0, 4.0, 60.0, -43.5, 0.0},
                {61.0, -40.5, 11.5, 60.0, -43.5, 0.0},
                {49.5, -41.0, 4.0, 60.0, -43.5, 0.0},
                {51.0, -37.0, -10.0, 60.0, -43.0, 0.0},
                {66.0, -33.0, -13.0, 60.0, -43.0, 0.0}
            };
        } else if (pathType.equals("richpoor")) {
            // Bolge 3 (X=-60, Y=-45, Z=0): Zengin Malikane vs Fakir Kulube & Pusu Koprusu
            keyframes = new double[][]{
                {-50.0, -38.0, -13.0, -60.0, -42.0, -8.0},
                {-52.0, -40.5, -2.0, -60.0, -43.0, 0.0},
                {-53.0, -41.5, 6.0, -60.0, -43.5, 7.0},
                {-67.0, -40.0, 9.0, -60.0, -43.0, 0.0},
                {-68.0, -36.5, -9.0, -60.0, -42.0, -4.0},
                {-50.0, -32.0, -14.0, -60.0, -42.0, 0.0}
            };
        } else if (pathType.equals("trappvp")) {
            // 1. Kopru yan yakin takip -> 2. Tuzak ustu gerilim -> 3. Cukura hizli dalis -> 4. Ganimet odasi pan -> 5. Epik kanyon yukselisi
            keyframes = new double[][]{
                {6.2, -25.0, -10.0, 0.5, -28.0, -4.0},
                {5.5, -25.8, -3.0, 0.5, -29.0, 0.5},
                {3.8, -26.5, 2.5, 0.5, -38.0, 0.5},
                {2.8, -45.0, 3.2, 0.5, -56.5, 0.5},
                {-3.8, -54.2, -3.8, 0.5, -57.0, 0.5},
                {5.5, -51.0, -5.0, 0.5, -56.0, 0.5},
                {13.0, -21.0, -12.0, 0.5, -30.0, 0.5}
            };
        } else {
            keyframes = null; // orbit
        }

        final int[] tick = {0};
        final float[] smoothYaw = {cam.getLocation().getYaw()};
        final float[] smoothPitch = {cam.getLocation().getPitch()};

        BukkitTask task = Bukkit.getScheduler().runTaskTimer(this, () -> {
            if (!cam.isOnline() || tick[0] > totalTicks) {
                stopCamera(cam.getUniqueId());
                return;
            }
            double t = (double) tick[0] / Math.max(1, totalTicks);
            double x, y, z, lx, ly, lz;

            if (keyframes == null) {
                // 360 derece orbit
                double angle = t * Math.PI * 2.0;
                double radius = 14.5;
                x = 0.5 + radius * Math.cos(angle);
                z = 0.5 + radius * Math.sin(angle);
                y = -21.0 + Math.sin(angle * 2.0) * 3.0;
                lx = 0.5;
                ly = -30.0;
                lz = 0.5;
            } else {
                // Smooth Catmull-Rom / Cubic spline segment interpolasyonu
                int segs = keyframes.length - 1;
                double scaled = t * segs;
                int idx = Math.min(segs - 1, (int) Math.floor(scaled));
                double localT = scaled - idx;
                // Smoothstep ease
                double e = localT * localT * (3.0 - 2.0 * localT);

                double[] p0 = keyframes[Math.max(0, idx - 1)];
                double[] p1 = keyframes[idx];
                double[] p2 = keyframes[idx + 1];
                double[] p3 = keyframes[Math.min(segs, idx + 2)];

                x = catmull(p0[0], p1[0], p2[0], p3[0], localT);
                y = catmull(p0[1], p1[1], p2[1], p3[1], localT);
                z = catmull(p0[2], p1[2], p2[2], p3[2], localT);
                lx = lerp(p1[3], p2[3], e);
                ly = lerp(p1[4], p2[4], e);
                lz = lerp(p1[5], p2[5], e);
            }

            // Canli hedef oyuncu varsa (ornegin ZenginPvP) ilk yari boyunca kamerayi ona kilitle!
            if (!targetName.isEmpty() && t < 0.62) {
                Player target = Bukkit.getPlayerExact(targetName);
                if (target != null && target.isOnline()) {
                    Location tl = target.getLocation();
                    lx = tl.getX();
                    ly = tl.getY() + 1.2;
                    lz = tl.getZ();
                }
            }

            Vector dir = new Vector(lx - x, ly - y, lz - z);
            Location next = new Location(w, x, y, z);
            next.setDirection(dir);

            // Yumusak aci gecisi (angle lerp)
            if (tick[0] == 0) {
                smoothYaw[0] = next.getYaw();
                smoothPitch[0] = next.getPitch();
            } else {
                smoothYaw[0] = lerpAngle(smoothYaw[0], next.getYaw(), 0.22f);
                smoothPitch[0] = smoothPitch[0] + (next.getPitch() - smoothPitch[0]) * 0.22f;
            }
            next.setYaw(smoothYaw[0]);
            next.setPitch(smoothPitch[0]);

            cam.teleport(next);
            tick[0]++;
        }, 0L, 1L);

        activeTasks.put(cam.getUniqueId(), task);
    }

    private static double lerp(double a, double b, double t) {
        return a + (b - a) * t;
    }

    private static double catmull(double p0, double p1, double p2, double p3, double t) {
        double t2 = t * t;
        double t3 = t2 * t;
        return 0.5 * (
            (2.0 * p1) +
            (-p0 + p2) * t +
            (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 +
            (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        );
    }

    private static float lerpAngle(float from, float to, float alpha) {
        float diff = ((to - from + 540f) % 360f) - 180f;
        return from + diff * alpha;
    }
}
