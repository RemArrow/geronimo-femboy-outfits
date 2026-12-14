# Femboy Outfits for Geronimo VR

Eight new kit station items. Nothing in the game is replaced.

| Item | Where to find it |
| --- | --- |
| Gym Shorts (white trim), plain, with thigh highs, or with fishnets | Pants |
| Pleated Skirt (striped), plain, with thigh highs, or with fishnets | Pants |
| Crop Top (white trim) | Shirts |
| Gothic Choker (spikes and ring) | Glasses |

## Install

Needs GML 2.4 or newer.

1. Close the game.
2. In GML Manager, install **Femboy Outfits** (or use **Install from file...** with the release zip). By hand: drag the
   zip's `GML` folder into `...\GERONIMO\Geronimo\Binaries\Win64`.

## Status

Early release. Not yet confirmed: the final fit of every item in a VR session, skin tone, crouching, multiplayer,
and a real Windows PC.

## How it is made

The game's own cooked clothing meshes are edited directly (no Unreal editor) and packed as eight content-only mods,
using Geronimo's own textures.

`build.sh` runs on Linux and needs the installed game, retoc, repak, Python with numpy, the G4 Hoodie mod (its
AssetRegistry.bin is the template), the game's clothing packages extracted with `retoc to-legacy` into
`~/geronimo-tools/legacy`, the head models exported as glb into `game/`, and a UAssetParser build that includes
`tools/Shorts.cs` (the parser itself is not part of this repository).
