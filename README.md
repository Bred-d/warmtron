# WARMTRON

A microwave for your files. It really corrupts them. There is no good reason to use it.

![A photo of fruit goes into a microwave, spins, and comes out destroyed while a receipt prints](docs/demo.gif)

Other corruptors are for ROM hackers and glitch artists. This one is for shenanigans.

- **Drag something in,** pick one of 10 kinds of corruption, press START.
- **You can see it or hear it.** Pictures tear, videos smear, songs break.
- **You choose how much.** The longer it cooks, the worse it gets.
- **You get a receipt.** It shows how much was wrecked and whether the file still opens.
- **It's free,** and kinda loud.

It only ever works on a copy, so your original stays as it was. Some faults break the file's own bytes. Others break the raw pixels or sound inside it and save the wreckage.

## The ten faults

| | |
|---|---|
| <img src="docs/img/corrupt.jpg" width="300"><br>**Bit Rot**<br>Flips random bits in the file. | <img src="docs/img/mosh.jpg" width="300"><br>**Datamosh**<br>Deletes a video's keyframes, so movement drags the old picture around. |
| <img src="docs/img/bend.jpg" width="300"><br>**Sound Engineer**<br>Runs audio effects on a photo, and photo edits on a song. | <img src="docs/img/swap.jpg" width="300"><br>**Identity Crisis**<br>Opens it as the wrong type. A photo becomes a sound, anything else becomes a picture. (This is what that fruit sounds like.) |
| <img src="docs/img/cutoff.jpg" width="300"><br>**Bad Download**<br>The rest never arrived. | <img src="docs/img/sectors.jpg" width="300"><br>**Bad Sectors**<br>Blocks get swapped, repeated and blanked, like a dying hard drive. |
| <img src="docs/img/copy.jpg" width="300"><br>**1000th Copy**<br>Saved and reopened until it falls apart. | <img src="docs/img/leak.jpg" width="300"><br>**Cross-Contamination**<br>Another file's data leaks into it. |
| <img src="docs/img/stride.jpg" width="300"><br>**Off By One**<br>Every row is read slightly too long. | <img src="docs/img/halflife.jpg" width="300"><br>**Half-Life**<br>The copy keeps rotting, a little every 20 seconds, for as long as the microwave is on. |

It takes pictures, GIFs, video, songs, text, web pages, PDFs, Word, Excel and PowerPoint files, folders, links, selected text, and pictures dragged out of a browser.

## Run it

Windows 10 or 11, Python 3.12 or newer. Developed on Python 3.14.

```powershell
pip install -r requirements.txt
```

```powershell
pythonw microwave.pyw
```

Songs and videos also need [ffmpeg](https://ffmpeg.org/download.html) on your PATH:

```powershell
winget install Gyan.FFmpeg
```

## Use it

- **RECIPE** opens the card of faults. **SURPRISE** picks one and doesn't tell you.
- Type a time before START. The longer it cooks, the worse it gets. **MAX** cooks three times as fast.
- Past about 1:45 most files lose their header to Bit Rot and won't open at all.
- **The oven mitt** grabs windows. Drag it onto any window and a picture of that window goes in the microwave. Hold Shift to grab only a chunk.
- Drop in two things. They leak into each other with Cross-Contamination, and move each other with Datamosh.
- A receipt prints after each one, with how much was wrecked and whether it still opens.
- Right-click for size, mute, the leftovers folder, and "Unplug it".

## Is it safe?

- Originals are opened for reading only. `tests/check.py` ruins 13 kinds of file in all ten ways and checks that the originals still match.
- Everything it makes goes in the `leftovers` folder. That includes the mitt's window pictures, so clear it out now and then.
- Broken programs and scripts lose their extension (`game.exe.corrupted`), so you can't run one by accident.
- Nothing is uploaded. It only goes online to fetch a link or web picture that you drop in.
- Off By One and Identity Crisis can make harsh noise. They are turned down, but check your volume.

## Add a fault

Most faults are a few lines in [`damage.py`](damage.py). To add one:

1. Add a name to `MODES` and `SUFFIX`.
2. Give it a branch in `pixels()`, `words()` and `wave()`. Each gets raw data and how cooked it is.
3. If it needs the whole file, handle it in `cook()` instead.
4. Add a line to `FAULTS` in [`microwave.pyw`](microwave.pyw).
5. Run `python tests/check.py`.

| File | What's in it |
|---|---|
| `microwave.pyw` | the window, door, buttons, mitt and receipt |
| `cook.py` | works out what a file is and sends it to the right damage |
| `corrupt.py` | Bit Rot: flips bytes without breaking the format |
| `damage.py` | the other nine faults |
| `art/` | Blender scenes and scripts that make every picture and sound |
| `docs/` | the web page, with a small version that runs in the browser |

## Thanks

To the glitch art community, who were breaking files on purpose long before this microwave. If you do have a good reason, use one of these instead:

- [Datamosher Pro](https://github.com/Akascape/Datamosher-Pro), [datamosh-gui](https://willbearfruits.github.io/datamosh-gui) and [moshy](https://github.com/GlitchTools/moshy) for datamoshing video
- [LunarROMCorruptor](https://github.com/DimonByte/LunarROMCorruptor) for corrupting ROMs and any other file
- [MediaMelter](https://github.com/Sah-Lilith/mediamelter) for pictures, video and sound
- [rot](https://github.com/closestfriend/rot) for saving a JPEG until it falls apart, in the browser
- [byebyte](https://www.npmjs.com/package/byebyte) and [bndr](https://github.com/Xpktro/bndr) for breaking and bending files

Built with [Claude](https://claude.com/claude-code).

## Licence

[MIT](LICENSE). All the pictures and sounds are made by the scripts in `art/`, so they're covered too.
