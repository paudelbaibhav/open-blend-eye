# Outside tools checked for the dragon pipeline (Dec 16, 2026)

Read only. Nothing installed, no weights downloaded, the Acer not touched.

**Verdict:** Poly Haven is the one to use, at the lighting stage. UniRig is worth one try later for
the rig refit, on a borrowed cloud GPU. Hunyuan3D and MapAnything do not fit how we build.

Our gear: office Acer (i5-8250U, 8 GB RAM, MX130 about 2 GB, Linux Mint, Blender 5.3.1) and the
cloud CPU (no GPU). Neither has a CUDA card with 8 GB or more.

| Tool | What it is now | Licence | Runs on our gear? | Where it fits |
|---|---|---|---|---|
| Poly Haven | Free library of HDRIs, textures and models | Assets CC0; add-on code GPL-3.0 | Yes. They are files | Lighting (HDRIs), look dev (ground, rock textures) |
| UniRig | AI that guesses a skeleton and skin weights for a mesh (SIGGRAPH 2025, VAST) | MIT | No. Needs a CUDA GPU with 8 GB+ | Rig refit, first pass only |
| SkinTokens / TokenRig | UniRig's successor from the same team (2026), better skinning | MIT | No. Needs 14 GB+ GPU | Same as UniRig |
| Hunyuan3D | Tencent image-to-3D. Newest is Hy3D 3.6 (Nov 27, 2026), hosted only, no weights. Newest open one is 2.1 (Jun 2025) | Open 2.x: Tencent Hunyuan Community Licence (not EU, UK, South Korea) | No. 2.1 needs about 10 GB (shape) to 29 GB (with texture) | Side use only: a throwaway blockout to look at |
| MapAnything | Meta + CMU (Jan 2026): photos of a real place to a measured 3D scene (depth, camera poses, points; COLMAP and splat export) | Code Apache 2.0; weights CC-BY-NC or an Apache 2.0 copy | No (1B-parameter net, GPU work) | Not the dragon. Maybe later for the village game, from real street photos |

## Notes per tool

**Poly Haven.** Every asset is free to download from the website. The official Blender add-on is
paid for now ($49 one time on Superhive, or Patreon at $5 a month) and goes free at 5,000 patrons.
The public API is free for any use; it asks for a unique User-Agent, and for a "Powered by Poly Haven"
credit when a tool uses the live API. So the free route that fits the add-on rule is our own small
bpy fetch tool in the bundle: search the API, pull a 1K or 2K HDRI, set it as the world. 1K and 2K
files are light enough for the Acer and for EEVEE previews.

**UniRig.** Input .obj, .fbx, .glb or .vrm; output a skeleton FBX, then a skinned FBX, merged back to
.glb. Its own examples include a dragon, but its README warns that missing wing or tail bones hurt the
skinning, and only a checkpoint trained on Articulation-XL2.0 is out (the full paper checkpoints are
still "planned"). Our dragon is built from many pieces by code and we already rig by code, so UniRig
would only be a first guess that we then fix. The only place it can run is a cloud GPU such as a
Colab T4 (16 GB), and its weights come from Hugging Face, where an earlier download was stopped by a
safety check. Try it only if refitting our own coded rig to the rebuilt body turns out slow.

**Hunyuan3D.** 3.6 makes high-poly meshes with PBR textures through Tencent Cloud's API and Tencent
apps (the web engine gives a few free tries a day). Using it means uploading the sheet to Tencent.
It is image-to-3D, which Baibhav ruled out as the path ("great animators do from scratch"). At most a
3.6 result could sit behind our model as one more reference view; it never ships in the film.

**MapAnything.** Not a model maker. It turns many photos of a real place into a measured 3D scene,
for robots, AR and mapping. Nothing in the dragon work needs it.

## Pick

1. Poly Haven, when the lighting stage starts (after his yes on a lighting plan): our own free fetch
   tool on the API, HDRIs first.
2. UniRig (or TokenRig), only at the rig refit and only if our coded rig is slow to refit; needs a
   cloud GPU and his yes for the weight download.

Sources: polyhaven.com/plugins/blender, polyhaven.com/our-api, github.com/Poly-Haven/polyhavenassets,
github.com/VAST-AI-Research/UniRig, github.com/VAST-AI-Research/SkinTokens,
github.com/Tencent-Hunyuan/Hunyuan3D-2.1, pandaily.com (Hy3D 3.6 release), supavoxel.com (version
list), huggingface.co/facebook/map-anything and map-anything-apache, MapAnything repo docs,
ri.cmu.edu (MapAnything article).
