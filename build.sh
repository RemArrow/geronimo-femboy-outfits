#!/bin/bash
# Builds dist_outfits/GML/plugins/Outfits (gym shorts, pleated skirt, thigh-highs) from the installed game.
# Linux, no UE editor. See README.md for what it needs.
set -eu
cd "$(dirname "$0")"
T=$HOME/geronimo-tools; export DOTNET_ROOT=$T/dotnet
PARSER="$DOTNET_ROOT/dotnet $T/UAssetParser/bin/Debug/net10.0/UAssetParser.dll"
RETOC=$T/retocbin; REPAK=$T/repak_cli-x86_64-unknown-linux-gnu/repak
L=$T/legacy/Geronimo/Content
GAME=${GAME:-$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/GERONIMO/Geronimo}
# AssetRegistry.bin is made by renaming the G4 Hoodie mod's (install that mod first, or point HOODIE at its pak)
HOODIE=${HOODIE:-$GAME/Mods/G4Hoodie/Content/Paks/Windows/G4HoodieGeronimo-Windows.pak}
mkdir -p build
[ -f build/registry_src.bin ] || { rm -rf build/regsrc; $REPAK unpack -o build/regsrc "$HOODIE" >/dev/null; cp build/regsrc/Geronimo/Mods/G4Hoodie/AssetRegistry.bin build/registry_src.bin; }
rm -rf build/legacy dist_outfits
ITEMS="GymShorts GymShortsSocks GymShortsFishnets PleatedSkirt PleatedSkirtSocks PleatedSkirtFishnets GothChoker CropTop"
$T/venv/bin/python tools/neck.py >/dev/null
# where each item comes from: mesh container, its material, and the stock item it is copied from
source_of() {
  case $1 in
    CropTop) MESH=Characters/Shirts/TShirt/SK_TShirt_In; MI=/Game/Characters/Shirts/TShirt/MI_TShirt
      DONOR=DA_Shirt_TShirt_In; DONORMESH=/Game/Characters/Shirts/TShirt/SK_TShirt_In
      TRIM=1;;
    GothChoker) MESH=Characters/Helmets/Accessories/SK_Balaclava; MI=/Game/Characters/Helmets/Accessories/MI_Balaclava
      DONOR=DA_Pants_CryeG3_NoKneepads; DONORMESH=/Game/Characters/Pants/CryeG3/SK_CryeG3Pants_NoKnees
      TRIM="0.45 NewEnumerator7";;   # Glasses slot
    *) MESH=Characters/Pants/Jeans/SK_Jeans; MI=/Game/Characters/Pants/Jeans/MI_Jeans
      DONOR=DA_Pants_CryeG3_NoKneepads; DONORMESH=/Game/Characters/Pants/CryeG3/SK_CryeG3Pants_NoKnees; TRIM=1;;
  esac
}
for N in $ITEMS; do
  M=build/legacy/$N/Geronimo/Mods/$N/Content; mkdir -p "$M"
  source_of $N
  $PARSER shorts mesh $L/$MESH.uasset $M/SK_$N.uasset /$N/SK_$N $MI /Game/Characters/Shirts/CryeG3/MI_CryeG3Shirt >/dev/null
  cp $L/$MESH.uexp $M/SK_$N.uexp
  $PARSER shorts names $M/SK_$N.uasset build/$N.names.json
done
$T/venv/bin/python tools/outfits.py
for N in $ITEMS; do
  M=build/legacy/$N/Geronimo/Mods/$N/Content
  rm -f "${M:?}"/*.json
  case $N in
    GymShorts) TITLE="Gym Shorts"; SUB="White trim";;
    GymShortsSocks) TITLE="Gym Shorts"; SUB="+ Thigh Highs";;
    PleatedSkirt) TITLE="Pleated Skirt"; SUB="Striped";;
    PleatedSkirtSocks) TITLE="Pleated Skirt"; SUB="+ Thigh Highs";;
    GymShortsFishnets) TITLE="Gym Shorts"; SUB="+ Fishnets";;
    PleatedSkirtFishnets) TITLE="Pleated Skirt"; SUB="+ Fishnets";;
    GothChoker) TITLE="Gothic Choker"; SUB="Spikes and ring";;
    CropTop) TITLE="Crop Top"; SUB="White trim";;
  esac
  source_of $N
  $PARSER dapatch $L/Characters/Data/$DONOR.uasset $M/DA_Pants_$N.uasset /$N/DA_Pants_$N \
    $DONORMESH /$N/SK_$N "$TITLE" "$SUB" | tail -1
  $PARSER shorts trim $M/DA_Pants_$N.uasset $TRIM
  OUT=dist_outfits/GML/plugins/Outfits/Mods/$N; mkdir -p $OUT/Content/Paks/Windows
  $RETOC to-zen --version UE5_7 build/legacy/$N $OUT/Content/Paks/Windows/${N}Geronimo-Windows.utoc >/dev/null
  rm -f "${OUT:?}"/Content/Paks/Windows/*.pak
  mkdir -p build/pak/$N/Geronimo/Mods/$N
  python3 tools/registry.py build/registry_src.bin build/pak/$N/Geronimo/Mods/$N/AssetRegistry.bin $N DA_Pants_$N SK_$N
  $REPAK pack --version V11 --mount-point "../../../Geronimo/Mods/$N/" build/pak/$N/Geronimo/Mods/$N $OUT/Content/Paks/Windows/${N}Geronimo-Windows.pak >/dev/null
  cat > $OUT/$N.uplugin <<EOF
{
	"FileVersion": 3,
	"Version": 1,
	"VersionName": "0.1.0",
	"FriendlyName": "$N",
	"Description": "$TITLE $SUB (kit station item)",
	"Category": "Modding",
	"CreatedBy": "RemArrow",
	"CanContainContent": true,
	"IsBetaVersion": false,
	"Installed": false,
	"EnabledByDefault": true
}
EOF
done
