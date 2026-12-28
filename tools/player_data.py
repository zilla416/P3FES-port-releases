#!/usr/bin/env python3
"""The movies for the Vita port of Persona 3 FES, made from your own disc image.

  python player_data.py "your Persona 3 FES (USA) disc image.iso"

It writes a folder p3fes_vita_data/movies next to the image. Copy the folder "movies" into ux0:data/p3fes on the Vita, next to disc.iso. Without it the game runs too; it leaves the movies out.
Needs Python 3.8 or newer and ffmpeg (a full build, with libx264 and aac). On Windows: winget install Gyan.FFmpeg
Stopped halfway, or updated? Run it again: what is made already stays.

  --out FOLDER        somewhere else
  --ffmpeg FILE       the ffmpeg program, when it is not found
  --only NAME,NAME    these movies only
  --jobs 2            how many at the same time
"""
# How it works (kb/game/movies.md in the port's repository). The image is an ISO 9660 disc. The game's data lies in one big file on it, DATA.CVM: 0x1800 bytes of its own and then a second ISO 9660 disc, whose
# folder SFD holds the movies: MPEG video and ADX sound in one stream, which ffmpeg reads as it is. The Vita's own player takes H.264 (baseline) and AAC. NEW: ours, in one file, for players; the same steps
# as the DDS port's tools/player_data.py and movie_convert.py.
import argparse
import concurrent.futures
import glob
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import namedtuple
from pathlib import Path

SECTOR = 2048
CVM_HEAD = 0x1800
GAME = "SLUS_216.21"
Movie = namedtuple("Movie", "name offset size")


class DataError(Exception):
	pass


def folder(f, base, extent, size):
	"""the (name, extent, size, is a folder) of a folder of the ISO 9660 volume that begins at base (ECMA-119, 9.1); a record never crosses a sector"""
	f.seek(base + extent * SECTOR)
	data = f.read((size + SECTOR - 1) // SECTOR * SECTOR)
	at = 0
	while at < min(size, len(data)):
		n = data[at]
		if n == 0:   # nothing more in this sector
			at = (at // SECTOR + 1) * SECTOR
			continue
		r = data[at:at + n]
		at += n
		if len(r) < 34 or r[33:33 + r[32]] in (b"\0", b"\1"):   # the folder itself, the one above
			continue
		name = r[33:33 + r[32]].decode("latin-1").split(";")[0].upper()
		yield name, struct.unpack_from("<I", r, 2)[0], struct.unpack_from("<I", r, 10)[0], bool(r[25] & 2)


def root(f, base, what):
	f.seek(base + 16 * SECTOR)
	v = f.read(SECTOR)
	if len(v) < 190 or v[:6] != b"\x01CD001":
		raise DataError(f"{what} is not a disc image as this script knows it (a plain .iso with 2048 bytes a sector)")
	return {n: (e, s, d) for n, e, s, d in folder(f, base, *struct.unpack_from("<I4xI", v, 158))}


def find_movies(f):
	"""every movie of the game in the open image, as Movie(name, offset in the image, size)"""
	top = root(f, 0, "the file")
	if GAME not in top or "DATA.CVM" not in top:
		raise DataError(f"not a Persona 3 FES (USA) disc image: {GAME} and DATA.CVM are not both on it")
	base = top["DATA.CVM"][0] * SECTOR + CVM_HEAD
	inner = root(f, base, "DATA.CVM")
	if "SFD" not in inner:
		raise DataError("DATA.CVM has no folder SFD")
	return sorted(Movie(n[:-4], base + e * SECTOR, s) for n, e, s, d in folder(f, base, *inner["SFD"][:2]) if not d and n.endswith(".SFD"))


def mp4_ms(path):
	"""the length of an .mp4 in milliseconds by its movie header (ISO 14496-12, 8.2.2); -1: none"""
	try:
		with open(path, "rb") as f:
			def boxes(at, end):
				while at + 8 <= end:
					f.seek(at)
					h = f.read(16)
					n, head = struct.unpack_from(">I", h)[0], 8
					if n == 1 and len(h) == 16:
						n, head = struct.unpack_from(">Q", h, 8)[0], 16
					elif n == 0:
						n = end - at
					if n < head or at + n > end:
						return
					yield h[4:8], at + head, at + n
					at += n
			for kind, a, b in boxes(0, os.fstat(f.fileno()).st_size):
				for kind2, a2, _ in boxes(a, b) if kind == b"moov" else ():
					if kind2 == b"mvhd":
						f.seek(a2)
						d = f.read(32)
						scale, n = struct.unpack_from(">IQ", d, 20) if d[0] == 1 else struct.unpack_from(">II", d, 12)
						return n * 1000 // scale if scale and n else -1
	except (OSError, struct.error, IndexError):
		pass
	return -1


def find_ffmpeg(named):
	for p in (named, os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
		if p:
			return p if Path(p).is_file() else shutil.which(p)
	here = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", "?"), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "ffmpeg-*", "bin", "ffmpeg.exe"))
	return sorted(here)[-1] if here else None


def run(ffmpeg, *args):
	return subprocess.run([str(ffmpeg), "-hide_banner", "-nostdin", *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")


def source_ms(ffmpeg, src):
	"""how long the movie is on the disc: its stream passed through, not decoded"""
	t = re.findall(r"time=(?:(\d+):(\d+):)?(\d+)\.(\d+)", run(ffmpeg, "-i", src, "-map", "0:v:0", "-c", "copy", "-f", "null", "-").stderr)
	if not t:
		return -1
	h, m, s, part = t[-1]
	return ((int(h or 0) * 60 + int(m or 0)) * 60 + int(s)) * 1000 + int((part + "000")[:3])


def one(image, movie, out, ffmpeg, work):
	"""makes out/NAME.mp4; returns None, or what went wrong. The file gets its name only when it is whole"""
	src, part, end = work / (movie.name + ".sfd"), out / (movie.name + ".part.mp4"), out / (movie.name + ".mp4")
	try:
		with open(image, "rb") as f, open(src, "wb") as g:
			f.seek(movie.offset)
			left = movie.size
			while left:
				b = f.read(min(left, 1 << 20))
				if not b:
					return "the image ends inside it"
				g.write(b)
				left -= len(b)
		r = run(ffmpeg, "-y", "-v", "error", "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-r", "30000/1001", "-c:v", "libx264", "-profile:v", "baseline", "-level", "3.0", "-pix_fmt", "yuv420p",
			"-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", part)
		if r.returncode:
			return "ffmpeg: " + (r.stderr.strip().splitlines() or ["stopped"])[-1][-200:]
		want, got = source_ms(ffmpeg, src), mp4_ms(part)
		if got <= 0 or (want > 0 and abs(got - want) > 1000):
			return f"it came out {got / 1000:.1f} seconds long, not {want / 1000:.1f}"
		os.replace(part, end)
		return None
	except OSError as ex:
		return str(ex)
	finally:
		for p in (src, part):
			if p.exists():
				p.unlink()


def convert(image, out, ffmpeg, jobs=2, only=None, say=print):
	"""(how many made, how many there already, [names that failed]); the files go into out/movies"""
	image, out = Path(image), Path(out) / "movies"
	with open(image, "rb") as f:
		movies = find_movies(f)
	for m in movies:
		if m.offset + m.size > image.stat().st_size:
			raise DataError(f"the image is cut off: it ends before the end of the movie {m.name}")
	if only:
		want = {n.strip().upper() for n in only}
		if want - {m.name for m in movies}:
			raise DataError("no such movie: " + ", ".join(sorted(want - {m.name for m in movies})))
		movies = [m for m in movies if m.name in want]
	out.mkdir(parents=True, exist_ok=True)
	todo = [m for m in movies if mp4_ms(out / (m.name + ".mp4")) <= 0]
	say(f"{len(movies)} movies, {len(movies) - len(todo)} of them there already")
	failed, made = [], 0
	with tempfile.TemporaryDirectory(prefix=".work_", dir=out) as t, concurrent.futures.ThreadPoolExecutor(max(1, jobs)) as pool:
		runs = {pool.submit(one, image, m, out, ffmpeg, Path(t)): m for m in todo}
		for k, r in enumerate(concurrent.futures.as_completed(runs), 1):
			name, wrong = runs[r].name, r.result()
			if wrong:
				failed.append(name)
			else:
				made += 1
			say(f"  {k} of {len(todo)}: {name}" + (f"  FAILED: {wrong}" if wrong else ""))
	return made, len(movies) - len(todo), failed


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("image", type=Path, help="your disc image, a plain .iso")
	ap.add_argument("--out", type=Path)
	ap.add_argument("--ffmpeg")
	ap.add_argument("--only")
	ap.add_argument("--jobs", type=int, default=2)
	a = ap.parse_args(argv)
	try:
		if not a.image.is_file():
			raise DataError(f"no such file: {a.image}")
		out = (a.out or a.image.resolve().parent / "p3fes_vita_data").resolve()
		if any((p / ".git").exists() for p in (out, *out.parents)):
			raise DataError(f"{out} is inside a git repository; movies of the game do not belong there. Choose another folder with --out")
		ffmpeg = find_ffmpeg(a.ffmpeg)
		if not ffmpeg:
			raise DataError("ffmpeg was not found. On Windows: winget install Gyan.FFmpeg, then open a new window. Or name it with --ffmpeg")
		coders = run(ffmpeg, "-encoders").stdout
		if "libx264" not in coders or " aac" not in coders:
			raise DataError(f"{ffmpeg} cannot write H.264 (libx264) and AAC; a full build of ffmpeg can")
		made, there, failed = convert(a.image, out, ffmpeg, a.jobs, a.only.split(",") if a.only else None)
	except (DataError, OSError) as ex:
		print(f"player_data: {ex}", file=sys.stderr)
		return 2
	if failed:
		print(f"player_data: {len(failed)} failed: {', '.join(sorted(failed))}. The others are in {out / 'movies'}; run it again to try these once more", file=sys.stderr)
		return 1
	print(f"Done: {made + there} movies in {out / 'movies'}\nCopy that folder to ux0:data/p3fes on the Vita, so that there is ux0:data/p3fes/movies.")
	return 0


if __name__ == "__main__":
	sys.exit(main())
