As an 🍎 Music user I was like, why is there not a playlist that updates every week like the Billboard Chart, and ranks the songs in **my own** library by how many times I have listened to them **in the week**?

So, this project was born :)

## Play a library track multiple times

On macOS, run `PlayTrackNTimes.py` with an exact track title and the number of plays to add:

```sh
python3 PlayTrackNTimes.py "Track title" 3 --artist "Artist name"
```

Use `--album "Album name"` as an additional filter if needed. If the title matches multiple library tracks, the script stops and lists the matches rather than choosing one arbitrarily. Tracks longer than 31 seconds play for just over 30 seconds before the script seeks to the final half-second; shorter tracks play through to the end. Music may ask for permission to control playback. The script reports the local play count after playback, but Music or library sync may update that count later.
