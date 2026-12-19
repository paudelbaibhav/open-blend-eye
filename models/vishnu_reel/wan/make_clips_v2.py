import json, shutil, subprocess, sys
O = sys.argv[1]
STYLE = ("Photorealistic cinematic film shot, epic Indian mythological movie, shot on ARRI Alexa with anamorphic lenses, "
         "realistic skin pores and fabric, wet surfaces, volumetric light, film grain, rich contrast, well exposed with the characters clearly lit, sharp focus, smooth natural motion.")
WORLD = ("Setting: the endless cosmic ocean before creation, dark heaving water to every horizon, no land, no sun, no moon, "
         "low black storm clouds, slanting rain, thin sea mist, cold blue-black colour palette, flashes of lightning and a cold silver rim light on every figure.")
VISHNU = ("Lord Vishnu: a divine young man with smooth blue skin, a serene face, long almond-shaped eyes, a faint gentle smile, "
          "a tall ornate golden crown, exactly four arms (upper right hand balances the spinning golden Sudarshan Chakra disc on one finger, "
          "upper left holds a white conch shell, lower right a golden mace, lower left a pink lotus), gold necklaces and armlets, "
          "a long flower garland, a yellow silk dhoti, warm golden light glowing from his skin.")
SHESHA = "He stands on the raised hoods of the giant coiled cobra serpent Shesha that rises from the water."
MADHU = ("Madhu, always on the left: a mountain-sized demon, broad and heavy, bare muscular chest, dark grey-blue skin, "
         "two curved white tusks, black hair in a topknot with long wild curls, a black beard, an arrogant grin, "
         "spiked dark bronze shoulder armour, gold armlets, a wide gold belt, a ragged dark loincloth, a huge spiked iron mace in his right hand.")
KAITABHA = ("Kaitabha, always on the right: a mountain-sized demon, taller and leaner than Madhu, bare chest with crossed leather straps, "
            "dark green-black skin, a black topknot, sharp cheekbones, a cunning grin, bronze gauntlets and bronze shin guards, "
            "no weapon, a ragged dark purple loincloth.")
NEG_ZH = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，"
          "多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")
NEG_EN = ("grey clay, untextured 3D render, grey boxes, grey slabs, blocky shapes, low poly, mannequin, cartoon, anime, CGI game look, "
          "text, subtitles, watermark, logo, split screen, picture in picture, inset frame, scene cut, transition, morphing, "
          "extra people, duplicate characters, third demon, crowd, extra arms, merged arms, extra limbs, deformed hands, deformed face, "
          "motion smear, blurry, ghosting, blood, gore, wound, land, island, moon, sun")
NEG = NEG_EN + ", " + NEG_ZH
def P(shot, chars, world=True):
    return " ".join([STYLE, shot] + chars + ([WORLD] if world else []))
VS = VISHNU + " " + SHESHA
clips = {
 "01": dict(ref="ref_all.png", strength=0.8, prompt=P(
   "Extreme wide shot from just above the waves, slow dolly push in. Exactly three figures: on the left the giant demon Madhu and on the right the giant demon Kaitabha, "
   "both waist deep in the ocean, chests heaving, steam rising off their shoulders, facing the centre; between them, small and perfectly still, "
   "Lord Vishnu glows gold on the serpent's hoods with his upper right arm raised; the golden Sudarshan Chakra arcs down out of the storm and lands spinning on his raised finger, "
   "its light reflecting on the wet water. Big wave crest in the foreground. Huge sense of scale: the demons tower like mountains over him.", [VS, MADHU, KAITABHA])),
 "02": dict(ref="ref_all.png", strength=0.8, prompt=P(
   "Brutal fast-paced mythological fight, low tracking camera with crisp sharp motion. The giant demon Madhu charges from the left through the ocean, "
   "spiked iron mace raised over his shoulder, a wall of white water exploding off his chest. Lord Vishnu, calm and unmoving on the serpent's hoods, "
   "swings his golden mace upward in one clean arc and cracks Madhu across the jaw, throwing his head back. Then Vishnu raises his white conch to his lips "
   "and blows: a glowing golden ring shockwave flattens the sea outward and hurls the demon Kaitabha back into the water on the right.", [VS, MADHU, KAITABHA])),
 "03": dict(ref="ref_demons.png", strength=0.8, prompt=P(
   "Only the two demons are in this shot. Extreme close-up first: the blazing golden Sudarshan Chakra, a spinning disc of fire, strikes the head of Madhu's spiked iron mace and showers sparks. "
   "Then a low wide angle: the chakra rips across the ocean from the right, cutting a deep glowing trench in the water; the two giant demons step together, "
   "Madhu on the left blocks with his spiked iron mace and Kaitabha on the right catches the disc between his crossed bronze gauntlets; the chakra grinds between them in a storm of sparks "
   "and spray, a ring of sea blasts outward around them, then the chakra flies back out of frame to the right.", [MADHU, KAITABHA])),
 "04": dict(ref="ref_vishnu_face.png", strength=0.75, blur=3, prompt=P(
   "Tight cinematic close-up portrait, Lord Vishnu's face fills the frame from crown to chin, 85mm lens, shallow depth of field, focus on his eyes, warm golden key light on blue skin, "
   "rain softly blurred behind him. He listens, his eyes slowly half close; then a soft smile of pity spreads, as if looking at children; his lips move gently as he says a few quiet words; "
   "finally a slight calm nod. Very subtle, slow, realistic facial acting.", [VISHNU], world=False) + " Background: soft out-of-focus storm and golden haze."),
 "05": dict(ref="ref_vishnu.png", strength=0.75, prompt=P(
   "Medium shot from slightly below, slow push in. Lord Vishnu stands calm and divine on the serpent's hoods in the falling rain; the raindrops around him stop in mid air "
   "inside a widening ring of golden light; he slowly raises his lower left hand to chest height, palm up, offering the pink lotus toward the unseen demons. "
   "Warm gold light against the cold blue storm, gentle and majestic.", [VS])),
 "06": dict(ref="ref_demons.png", strength=0.65, blur=2, prompt=P(
   "Over-the-shoulder shot: in the near foreground, soft and out of focus, the golden crown and blue shoulder of Lord Vishnu seen from behind; the camera cranes down to a low angle looking up. Beyond him exactly two giant demons laugh arrogantly, bare muscular chests shaking: Madhu throws his head back roaring with laughter, "
   "Kaitabha leans down toward the camera with a mocking grin and jabs his finger straight at the lens; rings of ripples spread across the sea from their bodies; "
   "then both straighten up tall, chins raised in pride, and slam their fists onto their bare chests on the same beat. Thunder lights the clouds.", [MADHU, KAITABHA])),
 "07": dict(ref="ref_vishnu_face.png", strength=0.8, blur=3, prompt=P(
   "One continuous unbroken shot, no cuts: a very slow steady dolly push in on Lord Vishnu's face, starting as a close-up of his whole face and ending as an extreme close-up of only his two eyes filling the frame. "
   "Golden haze, warm light on blue skin, a tiny calm smile; he speaks quietly and coldly without anger, then one slow blink; his head stays perfectly still. "
   "The framing gets tighter and tighter all the way to the end.", [VISHNU], world=False) + " Background: soft out-of-focus golden haze."),
 "08": dict(ref="ref_demons.png", strength=0.65, blur=2, prompt=P(
   "Low two-shot, slow push in, exactly two demons and nobody else, the edge of the dark water surface in the foreground. Madhu on the left, face twisted with rage, leans toward the camera pointing furiously; Kaitabha on the right holds a hand on Madhu's shoulder; "
   "a beat, then both straighten, their pride returns, smug cunning grins spread, and Madhu swings his arm down to point at the water below. The storm clouds behind them begin to lighten.", [MADHU, KAITABHA])),
 "09": dict(ref="ref_all.png", strength=0.9, prompt=P(
   "Epic crane shot rising up and pulling back. It starts low behind the two demons' backs, Lord Vishnu human-sized beyond them; Vishnu grows vast, rising out of the ocean with "
   "waterfalls pouring off his body, until he sits cross-legged, enormous, above the waterline, the only dry place in the world; with his lower hands he lifts the two now-small demons "
   "and lays them across his thighs, their heads resting on his thighs, faces turned up, grins gone; above them the golden Sudarshan Chakra rises off his finger and spins faster, glowing white-gold. "
   "The clouds part to golden light. Awe, divine scale.", [VISHNU, MADHU, KAITABHA])),
 "10": dict(ref="ref_heads.png", strength=0.85, prompt=" ".join([STYLE,
   "Medium wide shot, slightly low, slow tilt down. Two giant severed demon heads made of dark carved stone, eyes closed, Madhu's tusked bearded head on the left and Kaitabha's head with a topknot on the right, "
   "fall slowly, turning gently as if through thick air, against a bright gold sky after a white flash, and plunge into the dark sea, raising two splashes and two rings of ripples. "
   "They look like ancient stone statues: no blood, no wound, no neck visible. Gold dawn light over the endless dark ocean."])),
 "11": dict(ref=None, strength=0.8, prompt=" ".join([STYLE,
   "Top-down aerial drone shot, slowly orbiting and rising. Two rings of ripples on a dark ocean; at the centre a tiny glowing golden figure seated cross-legged. "
   "White frost spreads outward across the water from the rings and from the golden figure, hardening into brown earth and green plains; two great rocky mountain peaks push up "
   "where the rings were, mountain ranges rise around them, scattered boulders cover the plains; soft golden dawn light from the top of the frame. "
   "The birth of the first land on earth, epic, serene, majestic."])),
}
for k, c in list(clips.items()):
    c["negative"] = NEG
    c["control"] = f"clip{k}_depth.mp4"
    c["frames"] = 49 if k == "10" else 81
    src = f"/mnt/project-files/series/animatic/control/clip{k}_depth_16fps_{c['frames']}f.mp4"
    dst = f"{O}/control/clip{k}_depth.mp4"
    if c.get("blur"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf", f"gblur=sigma={c['blur']}", "-c:v", "libx264",
                        "-crf", "12", "-pix_fmt", "yuv420p", dst], check=True)
    else:
        shutil.copy(src, dst)
    if c["ref"]:
        shutil.copy(f"/home/claude/work/refs/{c['ref']}", f"{O}/{c['ref']}")
# close-ups: the Blender egg head became a mask on a pedestal, so they get a soft synthetic bust instead,
# and a second take with no control video at all (reference picture and prompt only)
clips["04"].update(strength=0.45, blur=None, synth="hold")
clips["07"].update(strength=0.45, blur=None, synth="push")
clips["04n"] = dict(clips["04"], control=None, synth=None)
clips["07n"] = dict(clips["07"], control=None, synth=None)
for k in ("04", "07"):
    subprocess.run(["python3", "/home/claude/work2/closeup_depth.py", f"{O}/control/clip{k}_depth.mp4", clips[k]["synth"]], check=True)
order = ["04", "07", "04n", "07n", "09", "01", "02", "06", "05", "08", "10", "11"]
# clip 1 second try: at strength 0.8 the blocky left proxy (body + arm) split into two demons; looser control, softer edges
clips["01a"] = dict(clips["01"], strength=0.55, control="clip01s_depth.mp4")
clips["01b"] = dict(clips["01"], strength=0.68, control="clip01s_depth.mp4", seed=7771)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{O}/control/clip01_depth.mp4", "-vf", "gblur=sigma=2.5", "-c:v", "libx264",
                "-crf", "12", "-pix_fmt", "yuv420p", f"{O}/control/clip01s_depth.mp4"], check=True)
order = ["01a", "01b"]
json.dump({"order": order, "clips": clips, "seed": 20261219, "fps": 16}, open(f"{O}/clips.json", "w"), indent=1, ensure_ascii=False)
print("ok")
