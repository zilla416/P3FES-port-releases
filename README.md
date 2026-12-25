# Persona 3 FES Vita port: public builds

Test builds of the PS Vita port of Shin Megami Tensei: Persona 3 FES (USA). The latest build is on the [Releases](../../releases) page.

**This is an early test build, not a finished port.** Read "Known in this build" in the release notes before you install it.

This repo holds only the app (the VPK). There is no disc image, no saves, no music and no movies here. The game reads those from your own disc image, which stays on your Vita in `ux0:data/p3fes`.

Megaten Vita Ports Discord server: https://discord.gg/TGetAmNaHE

## Setting up

You need:
- a PS Vita with custom firmware and VitaShell;
- your own disc image of **Persona 3 FES (USA)**, a plain `.iso` (about 4.3 GB);
- about 5 GB free on `ux0:`.

1. Extract the shader compiler, `libshacccg.suprx`, once on your Vita, if you have not done it for another port. It must be in `ur0:data/` (or `ur0:data/external/`). Guide: https://samilops2.gitbook.io/vita-troubleshooting-guide/shader-compiler/extract-libshacccg.suprx
2. Turn on Settings > HENkaku Settings > Enable Unsafe Homebrew.
3. Download the newest `p3fes_*.vpk` from Releases and install it with VitaShell.
4. Copy your disc image to `ux0:data/p3fes` and name it `disc.iso`. Over USB is the quickest way.

`ux0:data/p3fes` should then hold:

```
ux0:data/p3fes/disc.iso      your disc image, renamed to disc.iso
```

The game makes everything else by itself the first time it runs. Your saves are in `ux0:data/p3fes/cards`. Keep a copy of that folder: this is a test build.

## Updating to a new build

1. Download the newest `p3fes_*.vpk` from Releases.
2. Install it with VitaShell over the build you have. Your `ux0:data/p3fes` folder (your disc image and your saves) is not touched.

## Support development for the SMT Vita ports: https://ko-fi.com/zilla416  ❤️

## Reporting a problem

- In https://discord.gg/TGetAmNaHE #feedback say what happened and where in the game, and which build (the release name, for example `n41`).
- Right after it happens, copy `ux0:data/p3fes/log.txt` and `ux0:data/p3fes/render.stats` from the Vita and send both. They are replaced at the next start.
- If the game crashed, send the newest `psp2core-....psp2dmp` file from `ux0:data` too.
- A screenshot (PS button and START) helps with anything that looks wrong.
- Please mark story spoilers.
