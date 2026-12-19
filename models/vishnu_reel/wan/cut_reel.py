"""Cut the generated clips into the reel per edit_list.csv. Usage: cut_reel.py CLIPS_DIR OUT_DIR"""
import csv, os, subprocess, sys
CL, OUT = sys.argv[1], sys.argv[2]
A = "/mnt/project-files/series/animatic/"
TMP = os.path.join(OUT, "_shots"); os.makedirs(TMP, exist_ok=True)
W, H = 1080, 1920
def sh(*a): subprocess.run(a, check=True)
# 16 fps clips -> 24 fps with motion interpolation, scaled to 1080x1920
retimed = {}
def retime(k):
    if k in retimed: return retimed[k]
    src = os.path.join(CL, f"clip{k}.mp4")
    if not os.path.exists(src):
        retimed[k] = None; return None
    dst = os.path.join(TMP, f"clip{k}_24.mp4")
    sh("ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf",
       f"minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:vsbmc=1,scale={W}:{H}:flags=lanczos,setsar=1",
       "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", dst)
    retimed[k] = dst; return dst
rows = list(csv.DictReader(open(A + "edit_list.csv")))
parts, notes = [], []
for r in rows:
    k, a, b = r["clip"], float(r["clip_in_s"]), float(r["clip_out_s"])
    n = int(r["frames"])
    out = os.path.join(TMP, f"shot{int(r['shot']):02d}.mp4")
    if k == "s06":
        src = retime("01")
        if src:  # 5000 years: clip 1's wide, light cycling night/day three times (compositing, as in the animatic)
            vf = f"trim=start=3.3:duration={n/24:.4f},setpts=PTS-STARTPTS,eq=brightness='0.18*sin(2*PI*3*t/{n/24:.4f})':eval=frame"
        else:
            src, vf = A + "control/shot06_plain_wide_grey_24fps.mp4", f"scale={W}:{H},setsar=1"
            notes.append("shot 6 grey")
    else:
        src = retime(k)
        vf = f"trim=start={a:.4f}:duration={n/24:.4f},setpts=PTS-STARTPTS"
        if not src:
            src = A + f"control/clip{k}_grey_24fps.mp4"; vf += f",scale={W}:{H},setsar=1"
            notes.append(f"shot {r['shot']} grey (clip {k} missing)")
    sh("ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf", vf + f",fps=24,tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={n}",
       "-an", "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", out)
    parts.append(out)
lst = os.path.join(TMP, "list.txt")
open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
final = os.path.join(OUT, "vishnu_reel_wan_v1.mp4")
sh("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c:v", "libx264", "-crf", "18",
   "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", final)
print(final, notes)
