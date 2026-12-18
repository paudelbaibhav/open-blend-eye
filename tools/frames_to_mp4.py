"""Encode a folder of numbered PNG frames (f0001.png ...) into one H.264 mp4 with Blender's own FFmpeg.
For machines with no ffmpeg (the Legion). Runs headless:

    blender -b --python tools/frames_to_mp4.py -- <frames_dir> <out.mp4> <first> <last> [crf]

crf: 'LOSSLESS', 'PERC_LOSSLESS', 'HIGH', 'MEDIUM' (Blender's names), default PERC_LOSSLESS.
Missing frames stop the script with a list, so a gap is never hidden.
"""
import bpy, os, sys

a = sys.argv[sys.argv.index("--") + 1:]
src, out, first, last = a[0], a[1], int(a[2]), int(a[3])
crf = a[4] if len(a) > 4 else "PERC_LOSSLESS"
names = [f"f{i:04d}.png" for i in range(first, last + 1)]
missing = [n for n in names if not os.path.exists(os.path.join(src, n))]
if missing:
    print("MISSING", len(missing), missing[:20]); sys.exit(2)

sc = bpy.context.scene
sc.render.fps = 24
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
sc.frame_start, sc.frame_end = 1, len(names)
ed = sc.sequence_editor_create()
coll = ed.strips if hasattr(ed, "strips") else ed.sequences
st = coll.new_image(name="frames", filepath=os.path.join(src, names[0]), channel=1, frame_start=1)
for n in names[1:]:
    st.elements.append(n)
# frames are already graded AgX PNGs: pass them through untouched
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.sequencer_colorspace_settings.name = "sRGB"
ims = sc.render.image_settings
if hasattr(ims, "media_type"):
    ims.media_type = "VIDEO"
ims.file_format = "FFMPEG"
ff = sc.render.ffmpeg
ff.format, ff.codec = "MPEG4", "H264"
ff.constant_rate_factor = crf
ff.ffmpeg_preset = "GOOD"
ff.audio_codec = "NONE"
sc.render.use_sequencer = True
sc.render.filepath = out
bpy.ops.render.render(animation=True)
print("WROTE", out, os.path.getsize(out) if os.path.exists(out) else "?")
