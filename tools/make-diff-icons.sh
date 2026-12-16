#!/usr/bin/env bash
set -euo pipefail

VID=${1:?usage: make-diff-icons.sh <video>}
OUT="$(cd "$(dirname "$0")" && pwd)/../assets"
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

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

CY=338
RING=51
CUT=50
BOX=$(( CUT * 2 ))

for entry in $TIMES; do
  key=${entry%%:*}
  secs=${entry##*:}
  frame="$TMP/$key.png"
  ffmpeg -v error -ss "$secs" -i "$VID" -frames:v 1 "$frame"

  rough=$(magick "$frame" -crop 1000x190+700+250 +repage \
            -filter box -resize 50x1! -depth 8 txt:- \
          | tail -n +2 \
          | awk -F'[,:() ]+' '{print 700+$1*20+10, $4}' \
          | sort -k2 -nr | head -1 | cut -d' ' -f1)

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
