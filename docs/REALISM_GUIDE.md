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
- Use depth of field lightly. Blur that is strong for the scene’s size turns it into a miniature ([Held et al. 2010](https://pmc.ncbi.nlm.nih.gov/articles/PMC3088122)).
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
