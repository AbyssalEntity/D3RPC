#!/usr/bin/env bash
# Rebuild the 20 Discord small-picture icons from a recording of the game's
# difficulty pane. Each icon is the round medallion of the lit panel: the red
# glass, the gold skull and the game's own numeral, cut inside the dark rim so
# no outer ring shows.
#
# Usage: ./make-diff-icons.sh "/path/to/recording.mp4"
#
# The video must be 1920x1080 and must select every difficulty in turn.
# Each entry below is "<key>:<seconds>", the time where that difficulty is
# selected and the panel has finished lighting up.
set -euo pipefail

VID=${1:?usage: make-diff-icons.sh <video>}
OUT="$(cd "$(dirname "$0")" && pwd)/../assets"
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# key:seconds
TIMES="
diff_normal:28.75
diff_hard:23.75
diff_expert:22.25
diff_master:21.25
diff_torment1:20.00
diff_torment2:19.00
diff_torment3:17.75
diff_torment4:16.75
diff_torment5:15.75
diff_torment6:14.75
diff_torment7:13.25
diff_torment8:11.75
diff_torment9:10.75
diff_torment10:9.75
diff_torment11:8.75
diff_torment12:7.75
diff_torment13:6.25
diff_torment14:5.25
diff_torment15:3.75
diff_torment16:2.25
"

# Geometry in the 1920x1080 frame. The medallion of every panel sits on the same
# row; only its column changes. RING is the dark rim, CUT is where the picture
# stops, one pixel inside the rim, so no ring is seen in the icon.
CY=338
RING=51
CUT=50
BOX=$(( CUT * 2 ))

for entry in $TIMES; do
  key=${entry%%:*}
  secs=${entry##*:}
  frame="$TMP/$key.png"
  ffmpeg -v error -ss "$secs" -i "$VID" -frames:v 1 "$frame"

  # Rough column: the lit panel is the brightest part of the row of panels.
  rough=$(magick "$frame" -crop 1000x190+700+250 +repage \
            -filter box -resize 50x1! -depth 8 txt:- \
          | tail -n +2 \
          | awk -F'[,:() ]+' '{print 700+$1*20+10, $4}' \
          | sort -k2 -nr | head -1 | cut -d' ' -f1)

  # Exact column: the dark rim of the medallion is darkest on that circle, and
  # the glass inside it is brighter.
  cx=$(magick "$frame" -crop 120x120+$(( rough - 60 ))+$(( CY - 60 )) +repage \
         -depth 8 txt:- \
       | tail -n +2 \
       | awk -F'[,:() ]+' -v left=$(( rough - 60 )) -v cy=60 -v ring=$RING '
         { L[$1,$2] = 0.299*$4 + 0.587*$5 }
         END {
           pi = 3.14159265; best = 1e9; bx = 60
           for (c = 46; c <= 74; c++) {
             a = 0; b = 0
             for (k = 0; k < 72; k++) {
               t = 2*pi*k/72
               px = int(c + ring*cos(t) + 0.5); py = int(cy + ring*sin(t) + 0.5)
               qx = int(c + 38*cos(t) + 0.5);     qy = int(cy + 38*sin(t) + 0.5)
               if ((px SUBSEP py) in L) a += L[px,py]
               if ((qx SUBSEP qy) in L) b += L[qx,qy]
             }
             score = a - b
             if (score < best) { best = score; bx = c }
           }
           print left + bx
         }')

  # Snap to the five column slots, so every icon sits on the same pixel grid.
  cx=$(( 776 + 177 * ( (cx - 688) / 177 ) ))

  magick "$frame" -crop ${BOX}x${BOX}+$(( cx - CUT ))+$(( CY - CUT )) +repage \
    \( +clone -alpha extract \
       -draw "fill black rectangle 0,0 ${BOX},${BOX}" \
       -fill white -draw "circle ${CUT},${CUT} ${CUT},0" \
       -blur 0x1.5 \) \
    -alpha off -compose CopyOpacity -composite \
    -resize 512x512 -quality 90 \
    "$OUT/$key.webp"

  printf '%-18s %5ss  medallion x=%s\n' "$key" "$secs" "$cx"
done

# Contact sheet with the key under each icon, so the names can be checked.
rm -rf "$TMP/tiles" && mkdir -p "$TMP/tiles"
for f in "$OUT"/diff_*.webp; do
  name=$(basename "$f" .webp); name=${name#diff_}
  magick "$f" -resize 190x190 -background '#141210' -gravity south \
    -splice 0x20 -fill '#dddddd' -pointsize 15 -annotate +0+3 "$name" \
    "$TMP/tiles/$name.png"
done
magick montage $(ls "$TMP/tiles"/*.png | sort) -tile 5x4 -geometry +6+6 \
  -background '#141210' -quality 90 "$OUT/difficulty-sheet.webp"
echo "wrote 20 icons and $OUT/difficulty-sheet.webp"
