// shorts names <in.uasset> <out.json> : name map + imports of a legacy package
// shorts mesh <in.uasset> <out.uasset> <newPackage> : copy to a new package path and add the body-skin import
//   (MI_BodySynthesized) plus the "MI_Body" slot name; prints the new import index and name index.
using UAssetAPI;
using UAssetAPI.UnrealTypes;
using UAssetAPI.ExportTypes;
using UAssetAPI.PropertyTypes.Objects;
using UAssetAPI.PropertyTypes.Structs;

static class Shorts {
    static UAsset Load(string p) => new UAsset(p, EngineVersion.VER_UE5_6, new UAssetAPI.Unversioned.Usmap(Environment.GetEnvironmentVariable("GERONIMO_USMAP") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "geronimo-tools", "game.usmap")));
    static string Json(UAsset a) => System.Text.Json.JsonSerializer.Serialize(new {
        names = a.GetNameMapIndexList().Select(n => n.Value).ToArray(),
        imports = a.Imports.Select(i => i.ObjectName.ToString()).ToArray() });

    public static void Run(string[] args) {
        var a = Load(args[1]);
        if (args[0] == "names") { File.WriteAllText(args[2], Json(a)); return; }
        if (args[0] == "trim") {   // trim <item.uasset>: every colour option gets white trim (TileC, blue ID) 
            int n = 0;
            float v = args.Length > 2 ? float.Parse(args[2], System.Globalization.CultureInfo.InvariantCulture) : 1f;
            foreach (var e in a.Exports.OfType<NormalExport>())
                foreach (var map in e.Data.OfType<MapPropertyData>().Where(p => p.Name.ToString() == "Colors"))
                    foreach (var entry in map.Value.Values.Cast<StructPropertyData>())
                        foreach (var sp in entry.Value.OfType<StructPropertyData>().Where(p => p.Name.ToString().StartsWith("TileC")))
                            foreach (var c in sp.Value.OfType<LinearColorPropertyData>()) {
                                c.Value = new UAssetAPI.UnrealTypes.FLinearColor(v, v, v, 1f); c.IsZero = false; sp.IsZero = false; n++;
                            }
            if (n == 0) throw new Exception("no TileC tints found");
            if (args.Length > 3) {   // move the item to another kit slot (Category enum entry)
                int moved = 0;
                foreach (var e in a.Exports.OfType<NormalExport>())
                    foreach (var p in e.Data.Where(p => p.Name.ToString() == "Category")) {
                        if (p is BytePropertyData bp) { bp.ByteType = BytePropertyType.FName; bp.EnumValue = FName.FromString(a, args[3]); moved++; }
                        else if (p is EnumPropertyData ep) { ep.Value = FName.FromString(a, args[3]); moved++; }
                        else throw new Exception("Category is a " + p.GetType().Name);
                    }
                if (moved != 1) throw new Exception($"changed {moved} Category properties");
            }
            a.Write(args[1]);
            Console.WriteLine($"  white trim on {n} colour options");
            return;
        }
        const string mi = "/Game/Characters/Faces/Omar/MI_BodySynthesized";
        string newPackage = args[3], newName = newPackage[(newPackage.LastIndexOf('/') + 1)..];
        string oldName = a.FolderName.Value[(a.FolderName.Value.LastIndexOf('/') + 1)..];
        a.FolderName = new FString(newPackage);
        int renamed = 0;
        foreach (var e in a.Exports)
            if (e.ObjectName.ToString() == oldName) { e.ObjectName = FName.FromString(a, newName); renamed++; }
        if (renamed != 1) throw new Exception($"renamed {renamed} exports");
        if (args.Length > 5) {     // repoint the cloth material import
            string from = args[4], to = args[5];
            int hits = 0;
            foreach (var imp in a.Imports) {
                if (imp.ObjectName.ToString() == from) { imp.ObjectName = FName.FromString(a, to); hits++; }
                else if (imp.ObjectName.ToString() == from[(from.LastIndexOf('/') + 1)..]) { imp.ObjectName = FName.FromString(a, to[(to.LastIndexOf('/') + 1)..]); hits++; }
            }
            if (hits != 2) throw new Exception($"material repoint changed {hits} imports");
        }
        var pkg = a.AddImport(new Import("/Script/CoreUObject", "Package", FPackageIndex.FromRawIndex(0), mi, false, a));
        var obj = a.AddImport(new Import("/Script/Engine", "MaterialInstanceConstant", pkg, "MI_BodySynthesized", false, a));
        var mesh = a.Exports.Single(e => e.ObjectName.ToString() == newName);
        mesh.SerializationBeforeSerializationDependencies.Add(obj);
        var slot = FName.FromString(a, "MI_Body");
        a.AddNameReference(new FString("MI_Body"));
        a.Write(args[2]);
        var b = Load(args[2]);
        File.WriteAllText(Path.ChangeExtension(args[2], ".json"), System.Text.Json.JsonSerializer.Serialize(new {
            import = obj.Index, slot = b.GetNameMapIndexList().Select(n => n.Value).ToList().IndexOf("MI_Body") }));
        Console.WriteLine($"wrote {args[2]}: import {obj.Index}");
    }
}
