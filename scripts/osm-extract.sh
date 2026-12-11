#!/usr/bin/env bash
# Downloads a pinned Geofabrik extract of the US and keeps only what the geolocation of stations
# reads (ADR 0004, ADR 0023). Runs inside the osmium tool image: use "make osm-extract".
#
# Usage: scripts/osm-extract.sh <snapshot> <md5>    (for example: us-260101 2bfeed96...)
# Output, in data/raw/osm/ (ignored by git): one GeoJSON text sequence per layer,
# <snapshot>.<layer>.geojsonseq, with one feature per line.
set -euo pipefail

snapshot="$1"
expected_md5="$2"
dir=data/raw/osm
pbf="$dir/$snapshot.osm.pbf"
filtered="$dir/$snapshot.filtered.osm.pbf"
url="https://download.geofabrik.de/north-america/us/$snapshot.osm.pbf"

mkdir -p "$dir"

md5_matches() { [[ "$(md5sum "$1" | cut -d ' ' -f 1)" == "$expected_md5" ]]; }

if [[ -f "$pbf" ]] && md5_matches "$pbf"; then
  echo "$pbf is already downloaded and its MD5 matches."
else
  echo "Downloading $url (about 12 GB)."
  # A stalled transfer (under 10 kB/s for a minute) is aborted and resumed where it stopped:
  # --continue-at - continues the .part file.
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    if curl --fail --location --continue-at - --speed-limit 10000 --speed-time 60 \
      --output "$pbf.part" "$url"; then
      break
    fi
    if (( attempt == 10 )); then
      echo "The download failed 10 times. Run make osm-extract again to resume it." >&2
      exit 1
    fi
    echo "Download interrupted (attempt $attempt). Resuming in 10 s." >&2
    sleep 10
  done
  if ! md5_matches "$pbf.part"; then
    echo "MD5 mismatch for $pbf.part: expected $expected_md5. Delete it and try again." >&2
    exit 1
  fi
  mv "$pbf.part" "$pbf"
fi

# tags-filter keeps the objects matching any expression plus the nodes and ways they reference.
# It cannot require two tags on one object, so ways need two passes: first every highway, then
# those of them with a ref. The other expressions are repeated so that the second pass keeps them.
others=(n/highway=motorway_junction r/admin_level=4 n/place nwr/amenity=fuel)
stamp="$filtered.expressions"
expressions="$snapshot w/highway w/ref ${others[*]}"
if [[ -f "$filtered" && -f "$stamp" && "$(cat "$stamp")" == "$expressions" ]]; then
  echo "$filtered was already made with the same expressions."
else
  echo "Filtering (two passes over the extract)."
  osmium tags-filter "$pbf" w/highway "${others[@]}" --overwrite -o "$dir/$snapshot.highways.osm.pbf"
  osmium tags-filter "$dir/$snapshot.highways.osm.pbf" w/ref "${others[@]}" --overwrite -o "$filtered"
  rm "$dir/$snapshot.highways.osm.pbf"
  echo "$expressions" > "$stamp"
fi

# One file per layer, so the geolocation command reads each one in the order it needs.
# Usage: export_layer <layer> <geometry types> <tags-filter expressions...>
export_layer() {
  local layer="$1" geometry_types="$2"
  shift 2
  echo "Exporting the $layer layer."
  osmium tags-filter "$filtered" "$@" --overwrite -o "$dir/$snapshot.$layer.osm.pbf"
  osmium export "$dir/$snapshot.$layer.osm.pbf" --geometry-types="$geometry_types" \
    --attributes=type,id --format-option=print_record_separator=false \
    --overwrite -o "$dir/$snapshot.$layer.geojsonseq"
  rm "$dir/$snapshot.$layer.osm.pbf"
}
export_layer states polygon r/admin_level=4
export_layer places point n/place
export_layer junctions point n/highway=motorway_junction
export_layer motorways linestring w/highway=motorway,trunk
export_layer roads linestring w/highway
export_layer fuel point,polygon nwr/amenity=fuel
ls -l "$dir"
