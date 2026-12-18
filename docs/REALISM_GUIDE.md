# Realism and Blender pro study guide

Written Dec 18, 2026 (BUILD_LOG step 54). Same text as the Claude Doc "Realism and Blender pro study guide". Reusable skills built from it live in `skills/`.

## What realism is

A picture reads as real when its light and colour look natural, its content looks ordinary, and nothing in it is strange. Fine texture detail and sharpness matter far less than most beginners think.

The largest study on this (1,292 people rating photos and CG) found natural lighting (0.47) and natural colour (0.45) tied most strongly to “this is real”, then natural perspective (0.36) and natural object appearance (0.34). Texture and fine detail scored about zero (-0.02) and sharpness only 0.13 ([Fan et al., TPAMI 2017](https://www-users.cse.umn.edu/~qzhao/publications/pdf/realism_tpami17.pdf)). Unusual or mysterious content lowered the score, and the very most realistic images did not look like expert photography.

What this means for us, in one line each:

- **Light first:** real-world light (an HDRI or sun plus sky) with one dominant direction and a few very bright sources. Even, flat or noisy light makes materials unreadable ([Fleming, Dror and Adelson 2003](https://persci.mit.edu/pub_pdfs/Fleming_JOV_2003.pdf)).
- **Soft shadows:** a hard 1-degree shadow edge was the single thing that made rendered objects look fake in a 2024 Cycles study ([arXiv 2407.01767](https://arxiv.org/html/2407.01767v1)).
- **Ordinary content:** a believable scene beats a spectacular one. Strangeness costs realism.
- **Correct scale and lens:** wrong scale or a wide lens up close breaks realism at once ([Blender Guru](https://www.blenderguru.com/posts/achieving-photorealism-in-blender)); strong depth-of-field blur makes a big scene look like a toy ([Held et al. 2010](https://pmc.ncbi.nlm.nih.gov/articles/PMC3088122)).
- **Imperfection:** no perfectly sharp edge, perfectly clean surface or perfectly even colour exists in a photo ([Will Gibbons](https://www.willgibbons.com/realistic-rendering/), [CAD Crowd](https://www.cadcrowd.com/blog/what-makes-a-3d-render-look-photorealistic-lighting-materials-and-composition-rules/)).
- **Motion that obeys physics:** people notice wrong motion after a collision, slow-downs more than speed-ups, and a delay longer than about 60 ms ([O’Sullivan and Dingliana 2003](https://gv2.scss.tcd.ie/cosulliv/Pubs/fidelity.pdf)).

People are not easy to fool, but they can be: untrained viewers judging faces lean towards calling CG “photo”, and with training they reach 85 to 90% accuracy, mostly by looking at the eyes ([Holmes, Banks and Farid 2016](https://hfarid.org/downloads/publications/perception17.pdf)).

## Beginner to pro learning path

A new animator can go from zero to pro on free material in nine stages, each building one skill on the last. Each stage names the best free source I could open and the lesson to take from it.

1. **Find your way around (week 1).** [CG Cookie Blender Basics](https://cgcookie.com/courses/blender-basics-an-introduction-to-blender-3d-4-5-lts?page=3) is free with an account: 30 lessons on navigation, transforms, modifiers, materials, lights, keyframes, sculpt and Grease Pencil, updated for Blender 5.2. Lesson: learn the editors and hotkeys before any art.
2. **Make one whole picture (weeks 1 to 2).** The [Blender Guru donut series](https://www.blenderguru.com/tutorials/blender-4-beginner-donut-tutorial), 14 free parts: modelling, sculpt, PBR shading, geometry nodes scatter, Cycles, layout, sky lighting, compositing with AgX, keyframes, render and edit. Lesson: one small scene taken all the way to a finished video teaches the whole pipeline.
3. **Modelling (weeks 3 to 6).** The [Blender Studio Fundamentals](https://studio.blender.org/training/blender-2-8-fundamentals) course covers extrude, loop cut, bevel, knife, UVs, three-point light, rigging and the graph editor. Lesson: model at real size, bevel every edge, keep clean edge flow ([Blender Guru](https://www.blenderguru.com/posts/achieving-photorealism-in-blender)).
4. **Materials (weeks 6 to 8).** Disney’s [principled shading notes](https://blog.selfshadow.com/publications/s2012-shading-course/burley/s2012_pbs_disney_brdf_slides_v2.pdf), the idea behind Blender’s Principled BSDF. Lesson: few parameters, all 0 to 1, every combination plausible; one roughness drives the whole surface; real albedo sits well below 1.0.
5. **Lighting (weeks 8 to 10).** [Fleming 2003](https://persci.mit.edu/pub_pdfs/Fleming_JOV_2003.pdf) and the donut lighting part. Lesson: real-world light with one dominant direction and a few very bright sources; match sun colour and shadow softness to the time of day.
6. **Camera and composition (weeks 10 to 11).** [RED on shutter angle](https://www.reddigitalcinema.com/red-101/shutter-angle-tutorial) and [Held et al. on blur and size](https://pmc.ncbi.nlm.nih.gov/articles/PMC3088122). Lesson: 24 fps at 180 degrees (1/48 s) is the film look; strong blur shrinks a scene into a miniature.
7. **Animation (weeks 11 to 16).** [Lasseter 1987](https://www.ics.uci.edu/~fowlkes/class/ics162/exercises/lasseter.pdf), Pixar’s paper on the 12 principles in 3D, then the anime [framerate modulation](https://wavemotioncannon.com/2016/12/31/an-introduction-to-framerate-modulation/) guide. Lesson: timing and spacing carry weight and mood; animate root outward, one channel at a time.
8. **Compositing, grade and edit (weeks 16 to 18).** [Will Gibbons’ realism list](https://www.willgibbons.com/realistic-rendering/) and [Murch’s rule of six](https://www.studiobinder.com/blog/walter-murch-rule-of-six/). Lesson: grade in a film view transform, add grain and lens effects lightly; cut for emotion first, story second, rhythm third.
9. **Pro: style and taste (ongoing).** Studio breakdowns such as [Guilty Gear Xrd](https://www.ggxrd.com/Motomura_Junya_GuiltyGearXrd.pdf) and [Spider-Verse](https://www.cartoonbrew.com/feature-film/if-its-not-broke-break-it-sony-imageworks-renegade-approach-to-spider-man-into-the-spider-verse-167321.html), [Blender Conference talks](https://conference.blender.org/2019/presentations/590/), and the research below. Lesson: a pro chooses each rule on purpose and breaks it on purpose.

For the deep theory under it all, [Physically Based Rendering, 4th edition](https://pbr-book.org/4ed/contents) is free to read online (16 chapters: cameras, colour, materials, lights, volumes).

## Rules by skill

Every rule below comes from a source I opened; the source is linked once per skill.

### Modelling

- Build at real-world size in metres and check sizes with the N panel. Wrong scale reads fake at once ([Blender Guru](https://www.blenderguru.com/posts/achieving-photorealism-in-blender)).
- Bevel or round every edge; perfect edges do not exist and a small bevel catches light ([Will Gibbons](https://www.willgibbons.com/realistic-rendering/)).
- Add small inconsistencies in angles and thickness, seams and part lines; avoid blocky base forms ([Archvis Insider](https://archvisinsider.substack.com/p/avoid-these-5-cgi-mistakes-and-improve)).
- Decide early what to model and what to fake with textures; keep edge flow along the shape’s ridges.

### Materials

- Use one physically based shader (Principled BSDF): few parameters, 0 to 1, every mix plausible ([Disney, Burley 2012](https://blog.selfshadow.com/publications/s2012-shading-course/burley/s2012_pbs_disney_brdf_slides_v2.pdf)).
- Keep base colour well below pure white; real albedo is mostly flat and under 1.0.
- Vary roughness across every surface; no surface is evenly smooth. Avoid oversaturated, perfectly even colour.
- Add restrained dust, smudges, scuffs and wear; make printed labels slightly soft. Use normal maps for fine detail and displacement for silhouettes and close-ups.
- Check texture scale against a real reference.

### Lighting

- Use real-world light: an HDRI or sun plus sky. One dominant direction and a few very bright sources make gloss readable; even or noisy light makes materials look flat ([Fleming 2003](https://persci.mit.edu/pub_pdfs/Fleming_JOV_2003.pdf)).
- Keep shadows soft enough for the source; a hard 1-degree penumbra was rated least real ([arXiv 2407.01767](https://arxiv.org/html/2407.01767v1)).
- Match sun colour temperature and shadow sharpness to the time of day: “sharp shadows + white light = noon”. Let Cycles do the bounce light; skip fake fill lights for exteriors.
- Light on purpose (key, fill, rim) for subjects; underlight some areas so the frame has contrast ([CAD Crowd](https://www.cadcrowd.com/blog/what-makes-a-3d-render-look-photorealistic-lighting-materials-and-composition-rules/)).

### Camera and composition

- Use real focal lengths, apertures and sensor sizes; avoid extreme wide lenses up close. Products look right at about 80 to 120 mm.
- Frame like a photographer: natural horizon, one focal point, rule of thirds, subject slightly off centre, foreground and background planned.
- Add slight pitch, tilt and yaw; a perfectly level, perfectly still camera reads as CG.
- Match depth-of-field blur to the shot’s real distance. Blur that is strong for the scene’s size turns it into a miniature ([Held et al. 2010](https://pmc.ncbi.nlm.nih.gov/articles/PMC3088122)), but shallow focus on a close subject is real and is the cinematic look (see the cinematic study below).
- Shoot 24 fps at a 180-degree shutter (1/48 s) for film motion blur. Smaller angles look stuttery, larger ones smeared ([RED](https://www.reddigitalcinema.com/red-101/shutter-angle-tutorial)).

### Animation

- Spacing, not the poses, carries weight and mood: one head turn with 0 in-betweens reads as a hit, with 10 as a stretch ([Lasseter 1987](https://www.ics.uci.edu/~fowlkes/class/ics162/exercises/lasseter.pdf)).
- Keep volume in squash and stretch: scale up in one axis, down in the other two.
- The faster the action, the bigger the anticipation. Heavy things take longer to start, stop and turn.
- Overlap: motion travels down the chain (hips, torso, shoulder, arm, wrist, fingers); start each action before the last ends.
- In 3D, animate one channel at a time from the root outward, and keep a separate path curve and timing curve so fast arcs do not go straight.
- No twins: left and right never match exactly. Secondary action stays smaller than the main action.
- For physics, keep momentum and angles plausible after a collision; people forgive a small speed-up more than a slow-down ([O’Sullivan 2003](https://gv2.scss.tcd.ie/cosulliv/Pubs/fidelity.pdf)).

### Effects

- Effects follow the film’s style: photoreal films simulate; Spider-Verse and Guilty Gear avoided simulation because it did not read as drawn ([Cartoon Brew](https://www.cartoonbrew.com/feature-film/if-its-not-broke-break-it-sony-imageworks-renegade-approach-to-spider-man-into-the-spider-verse-167321.html), [Motomura](https://www.ggxrd.com/Motomura_Junya_GuiltyGearXrd.pdf)).
- Give each effect its own timing; anime puts effects on a different rate from characters to pull the eye ([Wave Motion Cannon](https://wavemotioncannon.com/2016/12/31/an-introduction-to-framerate-modulation/)).

### Compositing and grade

- Grade in a film-style view transform (AgX in current Blender) and adjust exposure in post ([donut part 11](https://www.blenderguru.com/tutorials/blender-4-beginner-donut-tutorial)).
- Render to 32-bit EXR with passes to avoid banding and to fix things later ([Will Gibbons](https://www.willgibbons.com/realistic-rendering/)).
- Add glare on bright areas, light grain in dark areas, and lens distortion, chromatic aberration and vignetting only lightly. Sun flare sparingly.
- Remove fireflies; never ship the raw render.

### Editing

- Judge each cut by emotion first (over half its worth), then story, rhythm, eye trace, screen direction (the 180-degree line), then space ([Murch via StudioBinder](https://www.studiobinder.com/blog/walter-murch-rule-of-six/)).
- Put the important thing where the viewer’s eye already is when you cut.

## Animation styles

A style is a set of choices about timing, shading and effects that the whole film keeps. Mixing choices from two styles is what makes a shot look wrong.

| Style | Timing | Look | Effects | Source |
| --- | --- | --- | --- | --- |
| Photoreal | Smooth, every frame, 180-degree motion blur | Physically based light and materials, film grade, grain | Simulated smoke, fluids, debris | [Fan 2017](https://www-users.cse.umn.edu/~qzhao/publications/pdf/realism_tpami17.pdf), [RED](https://www.reddigitalcinema.com/red-101/shutter-angle-tutorial) |
| Stylised 3D feature | Smooth splines, strong anticipation, squash and stretch, exaggeration | Appealing shapes, no twins, one realistic element to anchor the rest | Plausible but simplified | [Lasseter 1987](https://www.ics.uci.edu/~fowlkes/class/ics162/exercises/lasseter.pdf) |
| Anime (2D) | Twos by default, ones for fast action and pans, threes or fours for heavy things; hold the key pose on impact | Flat colour, cel shadows, line art | Effects on their own frame rate to pull the eye | [Wave Motion Cannon](https://wavemotioncannon.com/2016/12/31/an-introduction-to-framerate-modulation/) |
| 2D anime look in 3D | No interpolation: every frame posed by hand; scale used for squash and stretch | Step-function cel shading at a per-character light, hand-edited normals, inverted-hull outlines | No physics simulation | [Guilty Gear Xrd, GDC 2015](https://www.ggxrd.com/Motomura_Junya_GuiltyGearXrd.pdf) |
| Comic-book 3D | Mostly twos, some ones and threes, no smooth splines | 3D ink lines, hatched shadows, halftone dots instead of gradients, colour offset instead of depth blur | Hand-drawn 2D explosions and sparks, motion lines instead of motion blur | [Spider-Verse, Cartoon Brew](https://www.cartoonbrew.com/feature-film/if-its-not-broke-break-it-sony-imageworks-renegade-approach-to-spider-man-into-the-spider-verse-167321.html) |

The main lesson from the stylised studios is “expressiveness over accuracy”: Guilty Gear breaks perfect 3D perspective on every pose because perfect perspective reads as rigid 3D. A photoreal film does the opposite: it keeps every physical rule and adds only camera imperfections.

## Research findings in plain words

Eight papers I read, newest first, each with the one finding that changes how we work.

| Year | Paper | Finding | What we do with it |
| --- | --- | --- | --- |
| 2024 | [Virtual objects in real photos, Cycles](https://arxiv.org/html/2407.01767v1) | HDRI-lit Cycles renders were not rated differently from real photos; hard 1-degree shadows were rated least real | Light from an HDRI; never leave a hard-edged sun shadow |
| 2017 | [Fan et al., perception of visual realism](https://www-users.cse.umn.edu/~qzhao/publications/pdf/realism_tpami17.pdf) | Natural light (0.47) and colour (0.45) matter most; texture detail (-0.02) almost not at all; strange content lowers realism | Spend effort on light and colour before texture detail |
| 2017 | [Holmes, Banks and Farid](https://hfarid.org/downloads/publications/perception17.pdf) | Trained viewers spot CG faces 85 to 90% of the time; hiding the eyes drops their skill sharply | Eyes on any character need the most care |
| 2017 | [Žibrek thesis, Trinity College Dublin](https://www.tara.tcd.ie/bitstreams/e7ce1d73-55a2-46aa-98e6-736fec77d575/download) | A mismatch between shape realism and material realism looks worse than either; realistic motion raised liking, with no uncanny dip | Keep shape, material and motion at the same level of realism |
| 2012 | [Disney principled shading](https://blog.selfshadow.com/publications/s2012-shading-course/burley/s2012_pbs_disney_brdf_slides_v2.pdf) | Real surfaces have long specular tails, grazing highlights and albedo under 1.0 | Use Principled BSDF as designed; never pure white base colour |
| 2010 | [Held et al., blur and size](https://pmc.ncbi.nlm.nih.gov/articles/PMC3088122) | Strong depth-of-field blur makes a scene look like a miniature | Keep blur matched to the real size of the scene |
| 2003 | [Fleming, Dror and Adelson](https://persci.mit.edu/pub_pdfs/Fleming_JOV_2003.pdf) | Gloss reads only under real-world-like light: a dominant direction and a few very bright sources | Use HDRI or sun plus sky, not even studio fill |
| 2003 | [O’Sullivan and Dingliana](https://gv2.scss.tcd.ie/cosulliv/Pubs/fidelity.pdf) | Viewers accept about a 60 ms collision delay and speed-ups more than slow-downs; gaps are forgiven when hidden | Hide contact cheats from camera; never lose momentum after a hit |

One classic I could open only as an abstract: [Rademacher et al. 2001](https://www.microsoft.com/en-us/research/?p=154198) tested shadow softness, surface smoothness and light count, but the page does not give the results.

## Free books, repos and add-on lists

The best free “textbooks” are a mix of one open book, studio papers and a curated GitHub list. The full count of free add-ons we could have used on the car film is in the separate car-film comparison task, so this list stays to learning material.

| Source | Kind | Why it matters |
| --- | --- | --- |
| [Physically Based Rendering, 4th ed.](https://pbr-book.org/4ed/contents) | Free online book (CC BY-NC-ND) | The physics of cameras, colour, materials, lights and volumes behind Cycles |
| [Lasseter 1987](https://www.ics.uci.edu/~fowlkes/class/ics162/exercises/lasseter.pdf) | Pixar paper | The 12 animation principles with 3D keyframe advice |
| [Disney principled shading](https://blog.selfshadow.com/publications/s2012-shading-course/burley/s2012_pbs_disney_brdf_slides_v2.pdf) and the [2012 shading course](https://blog.selfshadow.com/publications/s2012-shading-course/) | Studio course notes | Where Blender’s Principled BSDF comes from |
| [Guilty Gear Xrd talk slides](https://www.ggxrd.com/Motomura_Junya_GuiltyGearXrd.pdf) | GDC 2015 slides | How to make 3D read as hand-drawn anime |
| [awesome-blender](https://github.com/agmmnn/awesome-blender) | GitHub list | Free add-ons by topic (lighting, materials, animation, generators), free textures, HDRIs, mocap databases, tutorials |
| [Blender Guru donut](https://www.blenderguru.com/tutorials/blender-4-beginner-donut-tutorial) and [CG Cookie Basics](https://cgcookie.com/courses/blender-basics-an-introduction-to-blender-3d-4-5-lts?page=3) | Free courses | The beginner pipeline end to end |

Free add-ons named on awesome-blender that fit realism work: Gaffer (lighting control), HDRI Sun Aligner (puts the sun where the HDRI’s brightest point is), Extra Lights, UcuPaint and Layer Painter (layered materials), Principled-Baker, AnimAide (animation helpers) and Animation Nodes. These are tools that make things, which fits the rule of using free generator add-ons and no asset packs. I have not installed any of them.

## Checks OpenBlendEye’s eyes could learn

Thirteen lessons above can become automatic checks, so the eyes catch them before anyone looks. These are suggestions only; none is built.

| Check | What it would measure | Lesson it comes from |
| --- | --- | --- |
| Scene setup | View transform is AgX or Filmic, not Standard; motion blur on; shutter 0.5 at 24 fps | Grade and 180-degree shutter |
| Real scale | Each object’s size against a real-world range for its kind | Wrong scale reads fake |
| Bevel | Meshes with perfectly sharp edges and no bevel modifier or bevelled geometry | Perfect edges do not exist |
| Albedo | Base colours above about 0.8 brightness or fully saturated | Real albedo sits well under 1.0 |
| Roughness variation | Materials whose roughness is one flat number with no texture | No surface is evenly smooth |
| Shadow softness | Width of the shadow edge in the frame; flag hard 1-degree-like edges | Hard shadows rated least real |
| Light skew | Brightness histogram: one dominant source and a bright tail, not flat even light | Gloss reads only under skewed real light |
| Miniature risk | Depth-of-field blur against the scene’s real size and the lens used | Strong blur makes a toy |
| Lens sanity | Focal length against subject distance; flag wide lenses up close | Real lenses, no extreme wide angles |
| Twins | Left and right limbs with matching keys or poses | No twins |
| Anticipation | A wind-up before each fast move, bigger for faster moves | Faster action needs bigger anticipation |
| Momentum | Speed and direction before and after each contact; flag slow-downs | People notice lost momentum |
| Realism level match | Shape, material and motion scored on the same scale; flag one far ahead of the others | Mismatch looks worse than either |

The setup, scale, bevel, albedo, roughness and twins checks read the Blender file directly, so they cost no render. The others need a quick low-resolution snapshot.

## Proved on the car film (Dec 18)

The same car drift film was rebuilt with these rules and free add-ons (build log step 56). On the same six frames the photo eye went from 56.9 (last film) to 72.2.
- What made the biggest difference: real trees from Sapling instead of cone silhouettes, a low side-back sun from Sun Position, sunlit grass, and backlit tyre smoke.
- What the rules did not fix: bare cut slopes on the hillsides, a pale sky, and a faint smoke trail in the high wide shot. These need a terrain material pass, a sky with real cloud detail, and denser smoke in the wide.
- Grade: one split tone over the whole joined film (warm highlights, slightly cool shadows), no added contrast.

## Cinematic realism study (Dec 18): focus, weather, wet light and car detail

Written Dec 18, 2026 (BUILD_LOG step 57), research and writing only: nothing was rendered, installed or changed in any film. It answers Baibhav's feedback on the car drift remake, in his words: cinematic means "blurred out background and full focus on the main object. Like iPhone does"; "if it's about car, it should be more about car, and if it's about speed, then it should be more about speed"; "actual physics should be used"; and "cleanness is always not the key. Sometimes it's blurry, and sometimes fog, or sometimes smoke... raining... glossy looking reflections on waters and refraction with the sun." The skills built from it are `camera-and-lens` (extended), `weather-and-atmosphere`, `water-and-wet-light` and `car-realism`.

### Where I disagree or see a limit (partner notes)

- **Shallow focus and the miniature rule both hold.** Our rule 14 says strong blur turns a scene into a toy. Held et al. found that happens when the blur fits a much closer camera than the scene's real distance, so a big landscape with tilt-shift blur reads as a model ([Held et al. 2010](https://pmc.ncbi.nlm.nih.gov/articles/PMC3088122)). Blur on a close subject is real. So: shallow focus on the subject in close and medium shots, deep focus in wide establishing shots, and get background blur from a long lens and real distance, not from faking a tiny f-stop on a wide shot.
- **The iPhone look is a copy of cinema, not the other way round.** Apple's team built Cinematic mode by studying cinematographers and focus pullers; the phone fakes the blur in software because its small sensor can't make much ([TechCrunch](https://techcrunch.com/2021/09/23/how-apple-built-the-iphone-13-pros-cinematic-mode/)). Blender's camera is a real lens model, so we get the real thing; what we should copy from the phone is the focus behaviour (below).
- **No good free rain or caustics add-on exists.** Every rain generator I found is paid (Heavy Rain, Baga Rain Generator, RainFlow, Rain Generator, all on Superhive), and so are the good caustics tools (Caustica, Real Caustics). Under the add-on-first rule, we build rain ourselves from Blender's own geometry nodes, particles and Dynamic Paint, and use Blender's built-in shadow caustics. This is slower than a ready generator.
- **"Real physics" for a car is best as a rig, not a full simulation.** Rigid-body car sims are fiddly and drift between runs; film car rigs instead work out wheel spin, suspension and body tilt from the car's path. Use rigid bodies only for bumps and crashes. Rigacar, the free rig named in our chat, was last updated for Blender 3.1, so it has to be tested on our Blender 5.3.1 before we count on it.
- **Clean isn't real, but strange isn't either.** Fog, rain and smoke add realism only when they are ordinary for the place and time (Fan et al. found strangeness costs realism, see "What realism is"). Pick weather that fits the story, then commit to it in every layer: sky, light, ground, car, lens.

### Focus like a film camera (the "iPhone" look)

From [Apple's own account of Cinematic mode](https://techcrunch.com/2021/09/23/how-apple-built-the-iphone-13-pros-cinematic-mode/):
- Shallow depth of field exists to direct the viewer: "You need to guide the viewer's attention." Focus and focus changes are storytelling tools.
- Missing focus by a few centimetres ruins a shot: focus on the eyes, not the ear; on a car, on the badge, headlight or the near front wheel, never the empty paint between.
- A focus pull should feel invisible: long pulls ramp differently from short ones, like a hand on a focus wheel. A pull that looks deliberate breaks the story.
- Gaze leads focus: when a character looks at something, rack focus to it.
- Anticipate: start the pull before the subject arrives, so something entering frame is already sharp.

Blender settings ([iRendering on Cycles DoF](https://irendering.net/blender-depth-of-field-cycles/)):
- Tick Depth of Field on the camera that renders, focus on an Empty parented to the subject (a fixed distance drifts out of focus when anything moves), turn on Limits in the camera's viewport display to see the focus plane.
- F-stop works like a real lens only if the scene is at real size. Blades 6 to 8 give polygon bokeh; Ratio below 1 stretches bokeh sideways for an anamorphic look.
- Blurred areas are noisy: lower the noise threshold and denoise with albedo and normal passes. Test the f-stop on one still at final resolution.

What real lenses give, worked out with the thin-lens formula on a full-frame sensor (my numbers):

| Shot | Lens | Focus | Depth in focus | Far background blur |
| --- | --- | --- | --- | --- |
| Wide establishing | 35 mm f/2 | 5 m | 2.6 m | 0.3% of frame width (barely soft) |
| Car three-quarter, iPhone-like | 85 mm f/2 | 5 m | 0.4 m (only part of the car) | 2% |
| Whole car sharp, soft background | 135 mm f/2.8 | 15 m | 2.1 m | 1.2% |
| Long-lens car pass | 200 mm f/2.8 | 25 m | 2.6 m | 1.6% |
| Badge or wheel detail | 100 mm f/2 | 1.5 m | 3 cm | 10% (creamy) |

So the full-car "subject sharp, world melted" look comes from stepping back with a long lens, and the strongest blur belongs to detail shots.

### Subject or speed: pick one per shot

His rule: "if it's about car, it should be more about car, and if it's about speed, then it should be more about speed."
- **About the car (design):** slow or still, long lens, shallow focus, light that traces the body's curves (car-ad crews run long light tubes along the body and use bounce cards to soften them), headlights on, reflections checked before anything else ([Soundstripe](https://www.soundstripe.com/blogs/how-to-shoot-a-car-commercial)). Detail shots: badge, headlight, wheel and brake, mirror, door handle, exhaust.
- **About speed:** the camera travels with the car so the car stays sharp and the world smears. Motorsport photographers find 1/125 s the slowest that shows speed and 1/60 s strong, with 1/500 s freezing everything so nothing feels fast ([Canon](https://snapshot.asia.canon/en/article/motorsports-photography-techniques-1-panning-techniques)). Our film shutter (1/48 s at 24 fps) is already in the strong range, so a tracking camera plus motion blur shows speed by itself. Low camera near the road, the road surface rushing past, wheels blurred, a little shake (Camera Shakify).
- Rolling shots don't need real high speeds: about 20 mph already reads as fast on camera ([PetaPixel](https://petapixel.com/how-to-shoot-automotive-car-rolling-shot/)). Speed comes from framing and blur, not from the number.

### Fog, haze, god rays and smoke

From the [Blender manual on volumes](https://www.blender.org/manual/en/render/materials/components/volume.html):
- For fog, use a closed box object with a volume shader around the scene. A world volume ignores the sun and the world's surface light, so it suits only dark or night scenes.
- Scatter makes white smoke and fog; absorption makes black smoke or tinted glass; mix them. Anisotropy above 0 sends light forward, which is what makes fog glow when you look towards the sun.
- Cycles defaults to single scattering (volume bounces 0); more bounces cost noise and time. EEVEE has no multiple scattering.

God rays ([J.S. Abbott](https://jsabbott.artstation.com/blog/Z4Y77/tutorial-creating-god-rays-in-blender-3d-cycles)): a volume box with density starting near 0.1, a strong light behind a blocker (window, trees), camera facing towards the light, raised only until rays show, not until the scene looks foggy; volumes need many samples.

Distance haze is the everyday version of fog and the cheapest realism we skip: with distance, contrast drops, colours lose saturation and shift towards the sky colour (blue by day, warmer at sunrise and sunset), and fine detail fades ([aerial perspective](https://en.wikipedia.org/wiki/Aerial_perspective)). Every outdoor wide shot needs it, even on a clear day.

Smoke stays in `effects` (Mantaflow tyre smoke, dissolve and density lessons from the car remake).

### Rain and wet surfaces

How film crews make rain read ([StudioBinder, Bruce Logan](https://www.studiobinder.com/blog/filmmakers-guide-shooting-in-the-rain/)):
- "You have to backlight the rain, or you won't see it." Keep the backlight just out of frame and off the actors. Long or wide lenses with flat contrast make rain vanish.
- One rain source looks real; several sources crossing from different directions look fake. Cover foreground and background.
- Hard direct sun and rain don't belong together; overcast, dusk or night.
- Wet-downs: the street is watered just before the take so it looks like rain just stopped; trees are watered so they drip.

Why crews wet the ground even without rain ([No Film School](https://nofilmschool.com/dp-secret-weapon-water)): wet ground adds contrast and texture, catches every light at night, and darkens pale concrete that would otherwise blow out in daylight.

Physics to copy: the largest raindrops fall at about 10 m/s, smaller ones slower ([NASA GPM](https://gpm.nasa.gov/resources/faq/how-fast-do-raindrops-fall)). At our 1/48 s shutter a fast drop smears into a streak about 0.2 m long; a round dot hanging in the air means the shutter or speed is wrong.

How we build it (no free generator, so our own): rain as geometry-nodes or particle streaks inside one box over the camera's view only, one wind direction; splashes and ripples where drops hit; wetness on surfaces from a Dynamic Paint wetmap ([BlenderNation](https://www.blendernation.com/2022/10/03/dynamic-rain-wetmaps-in-blender-full-tutorial/)) or a procedural mask; puddles the procedural way, with no painting or UVs ([Blender Guru](https://www.blenderguru.com/posts/how-to-create-realistic-puddles)). A wet surface is darker and much smoother than dry: base colour down, roughness down, puddles near mirror-smooth and flat (their normal map flattened), edges of puddles damp rather than sharp.

### Reflections, refraction and the sun

- **Fresnel:** water reflects only about 2% of light looking straight down (worked out from its refractive index 1.33) and glass about 4%, rising towards 100% at grazing angles ([Cornell](https://www.graphics.cornell.edu/~westin/misc/fresnel.html)). That's why a wet road or lake becomes a mirror near the horizon and you see into a puddle at your feet. Principled BSDF does this by itself; never fake reflections with a flat metallic value.
- **Caustics:** Cycles' built-in shadow caustics (Blender 3.2 on) give light patterns in the shadows of refractive objects such as water and glass, up to 4 refractive bounces; casters need smooth normals; no reflection caustics; no Metal GPU ([80.lv](https://80.lv/articles/mnee-fast-shadow-caustics-are-coming-to-blender-3-2)). Use them on the one or two objects where they matter (a pool floor, a glass of water), not the whole scene.
- **Sun glare and lens effects:** the compositor Glare node has Bloom, Fog Glow (softer, more physical), Streaks and Simple Star (flare rays), Ghosts (lens reflections) and Sun Beams (rays through haze); Threshold sets how bright a pixel must be to glow ([Blender manual](https://docs.blender.org/manual/en/latest/compositing/types/filter/glare.html)). Keep the threshold high so only the sun and real highlights glow. Flares only when the sun or a lamp is in or near the frame, and only on some shots.

### Car realism

Modelling ([Pluralsight, 10 tips for automotive modelling](https://www.pluralsight.com/resources/blog/software-development/0-stunning-10-tips-automotive-modeling)):
- Block out from simple shapes (wheel wells first), then detail. Model from real blueprints at real size.
- Plan moving parts as separate objects from the start: doors, bonnet, boot, wheels, steering wheel, wipers. His note was that our car had no doors; doors also give the panel lines that sell a real car.
- Creases with a pair of supporting edge loops, not extra resolution; cut holes (lights, vents) cleanly; check with smooth preview.
- Panel gaps: thin dark gaps between body panels with rounded edges, glass with real thickness and a black ceramic border, a visible interior (seats, wheel, dashboard) through the windows, tyres with sidewall bulge and tread, brake discs and callipers behind the spokes.
- Check the body with reflections before any colour: a striped environment or long light tubes show dents and bad curves at once (car-ad crews light the curves the same way, see Soundstripe above).

Paint: real car paint is a coloured base under a clear lacquer coat. Blender 4.0's Principled BSDF has a Coat layer with its own tint and IOR so it can model more than a plain white clearcoat ([Blender 4.0 notes](https://wiki.blender.org/release_notes/4.0/shading/)). Starting values I'd use (to tune with the eye, not from a source): coat weight 1, coat roughness about 0.03, coat IOR 1.5, base roughness 0.3 to 0.5, metallic flakes as a fine noise in the base normal only.

Physics ([The Autopian on weight transfer](https://www.theautopian.com/why-your-cars-nose-drops-when-you-brake-and-lifts-when-you-accelerate-and-why-it-matters/)):
- Braking moves load to the front: the nose dips and the rear lifts. Accelerating does the reverse: the rear squats. Load moved = mass × deceleration × centre-of-gravity height ÷ wheelbase; a 1,500 kg car braking at 0.5 g with a 0.55 m centre of gravity and 2.8 m wheelbase moves about 1.4 kN to the front.
- Corners roll the body to the outside. A car with no dive, squat or roll looks like a toy on a string.
- Wheel spin must match ground speed: revolutions per second = speed ÷ (π × tyre diameter). A 0.65 m tyre at 100 km/h spins 13.6 times a second, 204 degrees per frame at 24 fps, so spokes strobe or smear; never let a wheel skate.
- Tools: Rigacar ([GPL-3.0](https://awesome.ecosyste.ms/projects/github.com%2Fdigicreatures%2Frigacar), github.com/digicreatures/rigacar) builds a car rig with automatic wheel spin and baking; its last update was for Blender 3.1, one user loaded it in 4.1, and a fork for 4.0 is mentioned but not linked ([Blender Artists](https://blenderartists.org/t/rigacar-addon-not-working-for-blender-4-0/1512827)). RBC's free tier is a physics-based car rig for Blender 4.0 to 5.2, GPL, one rig, car type only ([Superhive](https://superhivemarket.com/products/rbc-addon)). Blender's own rigid body constraints (hinge, motor, generic spring) can build our own suspension for bumps and crashes.

### Free tools for this work

Checked Dec 18 from each tool's own page. Nothing installed. Under the add-on-first rule, built-in tools come first, then free generators, and paid tools are ruled out.

| Need | Tool | Free? | Blender | Notes |
| --- | --- | --- | --- | --- |
| Focus and focus pulls | Built-in camera Focus Object, plus our own focus-pull script | Built in | All | An Empty on the subject; keys on the Empty for pulls |
| Focus helper | [Cam Tools](https://extensions.blender.org/add-ons/cam-tools/versions/) 1.1.0 | GPL-3.0 | 4.2+ | Live distance-to-focus readout, camera groups, level verticals |
| Autofocus | [Lens Cap](https://www.cgchannel.com/2025/05/free-tool-lens-cap-for-blender/) | $0 or donation, licence not stated | 4.3+ | Autofocus with focus speed and baked keys; learn from it, rebuild ours |
| Camera shake | Camera Shakify | Free | Used on 5.3.1 | Already proved on the car remake |
| Fog, haze, god rays | Principled Volume | Built in | All | Box volume, not world volume, for daylight fog |
| Smoke | Mantaflow | Built in | All | See `effects` |
| Rain | Our own geometry nodes or particles | Built in | All | All rain generators found are paid |
| Wet surfaces | Dynamic Paint wetmap, procedural puddle shader | Built in | All | Paid puddle add-ons ruled out |
| Water | Ocean modifier | Built in | All | Open water and waves |
| Caustics | Cycles shadow caustics | Built in | 3.2+ | Refractive shadows only |
| Caustics, baked | [Caustics Baking Addon](https://extensions.blender.org/add-ons/caustics-baking-addon) | On Blender's free extensions site | Not shown | Bakes sun or point caustics into a texture, reflective and refractive |
| Glare and bloom | Compositor Glare node; [Glare Node Controller](https://extensions.blender.org/add-ons/glare-node-controller/) 2.3.3 | Built in; GPL-3.0 | 4.2+ | Controller puts glare in the Render panel |
| Car rig | [Rigacar](https://awesome.ecosyste.ms/projects/github.com%2Fdigicreatures%2Frigacar) | GPL-3.0 | Built for 3.1 | Must test on 5.3.1 first |
| Car physics rig | [RBC free tier](https://superhivemarket.com/products/rbc-addon) | $0, GPL | 4.0 to 5.2 | One rig, car type only; 5.3 not listed |
| Car body | Built-in modelling plus Bool Tool, LoopTools | Built in | All | No free generator makes a detailed car |
| Car paint | Our own node group (Principled Coat plus flake normal) | Built in | 4.0+ | Paid car-paint shaders ruled out |

Ruled out as paid: Photographer 5, Autofocus for Blender, Heavy Rain, Baga Rain Generator, RainFlow, Rain Generator, Procedural Wet Puddles Master, Realpuddle Pro, Caustica, Real Caustics, Glared and Flared, Drive It, Rigidcar, Vehicle Physics Pro, MechRigger and the Superhive car-paint shaders.

### Checks the eyes could learn from this study

Suggestions only; none is built.

| Check | What it would measure | Lesson |
| --- | --- | --- |
| Focus on subject | Sharpness on the subject's mask against the background in the snapshot | Full focus on the main object |
| Focus target | The focus Empty sits on the subject's key point (badge, eye), not empty paint | A few centimetres off ruins the shot |
| Miniature risk (updated) | Blur strength against the shot's real distance: strong blur allowed close, flagged on wide shots | Held et al. |
| Pull smoothness | Focus distance keys eased, not linear jumps; pull starts before the subject arrives | Invisible, anticipated pulls |
| Haze with depth | Contrast and saturation fall with depth in a wide shot | Aerial perspective |
| Rain visibility | Rain streaks brighter than what's behind them (backlit); one wind direction | Backlight the rain |
| Rain streak length | Streak length against fall speed × shutter time | About 0.2 m at 1/48 s |
| Wet ground | Roughness and base colour lower where wet; puddle roughness near 0 | Wet is dark and glossy |
| Wheel slip | Wheel spin against ground speed each frame | No skating wheels |
| Body motion | Pitch on braking and accelerating, roll in corners | Weight transfer |
| Car paint | Car body material has a coat layer and varied roughness | Base plus clear coat |
| Glare restraint | Share of the frame above the glare threshold | Only real highlights glow |

### Couldn't reach or confirm

- The Rigacar GitHub page itself and the 4.0 fork by JeanYan3D (only mentioned on a forum, with its link on YouTube, which is blocked here).
- Blender Guru's puddle and rain steps and the BlenderNation wetmap steps are in videos on YouTube, blocked here; I took only what the written pages say.
- Raindrop speeds by size beyond NASA's top figure, the Principled Coat manual page and RBC's exact features (its page lists tiers, not suspension or steering details).
- Licence and Blender version of the Caustics Baking Addon (not on the page I read).

## Sites I could not reach

These stopped me; I did not go around any of them. Granting access to the first two would add the most.

| Site | What stopped it | What it would add |
| --- | --- | --- |
| YouTube (www.youtube.com) | Blocked by this workspace’s network settings | Course and talk transcripts: the donut videos, Blender Conference talks, Ian Hubert’s world-building talk, Andrew Price’s “Photorealism Explained” |
| Blender Manual (docs.blender.org) | The site asks bots not to read it | Official rules for colour management, Cycles light paths, motion blur, Mantaflow effects |
| Wikibooks, Blender 3D: Noob to Pro | Page not found from my reader | A free open textbook (written for older Blender versions) |
| Holmes, Banks and Farid 2016 (hfarid.org) | Site error | Their first CG-portrait study; I used their 2017 follow-up instead |
| McDonnell et al. 2012, Render me Real | Only the abstract is free | Full results on render style and virtual humans |
| Rademacher et al. 2001 | Only the abstract on the page | Results on shadow softness, smoothness and number of lights |
| Blender Studio training pages | Pages do not say what is free | Which Blender Studio courses can be watched without paying |

## Where this learning is kept

- This guide, as a file: docs/REALISM\_GUIDE.md in open-blend-eye, on the side branch claude/project-thread-0zrop5, not merged.
- Reusable skills drafted from it: open-blend-eye/skills/ in the project folder, one folder per skill with a SKILL.md, plus realism-core-rules for the must-do rules.
- The cinematic study (focus, weather, wet light, car detail) added the skills `weather-and-atmosphere`, `water-and-wet-light` and `car-realism`, and extended `camera-and-lens` and `realism-core-rules`, on the side branch claude/project-thread-c3yqaw, not merged.
