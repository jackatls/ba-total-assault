using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

try
{
    if (args.Length < 2) throw new Exception("Usage: kit-config configure|gateway <kit-directory> [--plan|--apply|--check|--restore]");
    var kit = new Kit(Path.GetFullPath(args[1]));
    if (args[0] == "configure") kit.Configure();
    else if (args[0] == "gateway") kit.Gateway(args.ElementAtOrDefault(2) ?? "--plan");
    else throw new Exception("Unknown operation");
    return 0;
}
catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 1; }

sealed class Kit(string root)
{
    const string Expected = "dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0";
    static readonly JsonSerializerOptions Options = new() { WriteIndented = true };
    string Work => Path.Combine(root, ".local");
    string At(string path) => Path.Combine(Work, path);
    JsonObject Install => Read(At("install.json"));
    string Game => Install["gameDirectory"]!.GetValue<string>();
    string Target => Path.Combine(Game, "BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat");
    static JsonObject Read(string path) => JsonNode.Parse(File.ReadAllText(path).TrimStart('\uFEFF'))!.AsObject();
    static void Write(string path, JsonNode node) { Directory.CreateDirectory(Path.GetDirectoryName(path)!); File.WriteAllText(path, node.ToJsonString(Options)); }
    static string Hash(byte[] bytes) => Convert.ToHexStringLower(SHA256.HashData(bytes));
    static string HashFile(string path) => Hash(File.ReadAllBytes(path));
    static string Normalize(string value) => value.Replace("\r\n", "\n").Replace('\r', '\n').TrimEnd();
    static bool SamePath(string a, string b) => Path.GetFullPath(a).Equals(Path.GetFullPath(b), StringComparison.OrdinalIgnoreCase);
    JsonObject? State => File.Exists(At("private/gateway-key-state.json")) ? Read(At("private/gateway-key-state.json")) : null;
    public void Configure()
    {
        var hash = HashFile(Target); var state = State;
        if (hash != Expected && (state == null || hash != (string?)state["patchedSha256"] || !SamePath((string)state["target"]!, Target)))
            throw new Exception("Unsupported or modified client metadata. Restore the verified original Steam 480345 client before preparing a new install.");
        var resources = new[] { "Preload/TableBundles/ExcelDB.db", "Preload/TableBundles/Excel.zip", "GameData/TableBundles/HexaMap.zip", "GameData/TableBundles/TableBoardMapData.zip" };
        var resourceRoot = Path.Combine(Game, "BlueArchive_Data/StreamingAssets/PUB/Resource");
        foreach (var relative in resources)
            if (!File.Exists(Path.Combine(resourceRoot, relative)) || new FileInfo(Path.Combine(resourceRoot, relative)).Length < 512) throw new Exception("Missing or incomplete game resource: " + relative);
        var configDir = At("server/Config"); Directory.CreateDirectory(configDir);
        var pub = Path.Combine(configDir, "GatewayPublicKey.pem"); var priv = Path.Combine(configDir, "GatewayPrivateKey.pem");
        var marker = At("private/gateway-key-generated.json");
        if (!File.Exists(marker))
        {
            if (state != null) throw new Exception("Patched client state exists but local key marker is missing; preserve the existing key pair or restore first.");
            using var rsa = RSA.Create(4096);
            File.WriteAllText(priv, Normalize(rsa.ExportPkcs8PrivateKeyPem()) + "\n");
            File.WriteAllText(pub, Normalize(rsa.ExportSubjectPublicKeyInfoPem()) + "\n");
            Write(marker, new JsonObject { ["publicKeySha256"] = HashFile(pub) });
        }
        else
        {
            if ((string?)Read(marker)["publicKeySha256"] != HashFile(pub)) throw new Exception("Gateway public key changed. Do not republish over an initialized server directory.");
            using var rsa = RSA.Create(); rsa.ImportFromPem(File.ReadAllText(priv));
            if (Normalize(rsa.ExportSubjectPublicKeyInfoPem()) != Normalize(File.ReadAllText(pub))) throw new Exception("Gateway key pair mismatch.");
        }
        Directory.CreateDirectory(At("server/Resources/Custom"));
        foreach (var relative in resources) File.Copy(Path.Combine(resourceRoot, relative), At("server/Resources/Custom/" + Path.GetFileName(relative)), true);
        var configFile = Path.Combine(configDir, "Config.json");
        var config = File.Exists(configFile) ? Read(configFile) : new JsonObject();
        var sc = config["ServerConfiguration"] as JsonObject;
        if (sc == null) { sc = new JsonObject(); config["ServerConfiguration"] = sc; }
        int apiPort = (int?)Install["apiPort"] ?? 5000, gatewayPort = (int?)Install["gatewayPort"] ?? 5100;
        var values = new JsonObject {
            ["GameVersion"]="1.96.480345",["AuthCurrentVersion"]=480345,["ClientInstallDirectory"]=Game,
            ["HostAddress"]="127.0.0.1",["HostPort"]=apiPort.ToString(),["GatewayPort"]=gatewayPort.ToString(),["EnableGateway"]=true,
            ["AutoPatchClientMetadata"]=false,["AutoPatchClientSteamOffline"]=false,["AutoPatchClientGamescaleIas"]=false,["AutoPatchClientInfaceConfig"]=false,
            ["AutoManageGrap64"]=false,["AutoPatchClientBanners"]=false,["AutoPatchClientStoreUrl"]=false,
            ["AutoCheckVersion"]=false,["AutoUpdateVersion"]=false,["AutoUpdateResources"]=false,["UseCustomExcel"]=true,
            ["OverrideVersionId"]="480345-local",["OverrideCdnBaseUrl"]=$"http://127.0.0.1:{apiPort}/local-resources",
            ["WorldRaidCoordinatorUrl"]="",["RegionDisplayText"]="",["SQLProvider"]="SQLite3",["SQLConnectionString"]="Data Source=shittim.sqlite3",
            ["BypassAuthentication"]=false,["UseEncryption"]=false,["ExcelDbSqlCipherKey"]="",
            ["PacketLogging"]=new JsonObject { ["RequestPacket"]=true,["ResponsePacket"]=false,["WireDump"]=false }
        };
        foreach (var kv in values) sc[kv.Key] = kv.Value?.DeepClone();
        Write(configFile, config);
        var api=$"http://127.0.0.1:{apiPort}/api/";var gateway=$"http://127.0.0.1:{gatewayPort}/api/";
        JsonObject Group(string name,string nxsid) => new() { ["Name"]=name,["ApiUrl"]=api,["GatewayUrl"]=gateway,["NXSID"]=nxsid };
        var review=Group("review","stage-review");review["DisableWebviewBanner"]=true;
        var beta=Group("stage-beta","stage-beta");beta["DisableWebviewBanner"]=true;
        var live=Group("live","live");var overrides=new JsonArray();
        foreach(var region in new[]{"kr","tw","asia","na","global"}) overrides.Add(Group(region,"live-"+region));
        live.Remove("NXSID");live["OverrideConnectionGroups"]=overrides;
        Write(Path.Combine(configDir,"ServerInfoConfig.json"),new JsonObject { ["DefaultConnectionGroup"]="live",["DefaultConnectionMode"]="no",["ConnectionGroupsJson"]=new JsonArray(review,beta,live).ToJsonString(),["Desc"]="1.96.480345" });
        var records=new JsonArray();foreach(var relative in resources) records.Add(new JsonObject { ["path"]=relative,["sha256"]=HashFile(Path.Combine(resourceRoot,relative)) });
        Write(At("prepared.json"),new JsonObject { ["clientVersion"]="1.96.480345",["originalMetadataSha256"]=Expected,["resources"]=records,["publicKeySha256"]=HashFile(pub) });
        Console.WriteLine("Prepared version-locked configuration, four resource files and a local RSA key pair. Secret values omitted.");
    }
    public void Gateway(string mode)
    {
        var current=File.ReadAllBytes(Target);var state=State;
        if(mode=="--restore")
        {
            if(state==null){Console.WriteLine("No patch state; nothing to restore.");return;}
            if(!SamePath((string)state["target"]!,Target))throw new Exception("Restore target changed.");
            var original=File.ReadAllBytes((string)state["backup"]!);
            if(Hash(original)!=Expected || (string?)state["originalSha256"]!=Expected)throw new Exception("Backup hash mismatch.");
            if(Hash(current)!=Expected){if(Hash(current)!=(string?)state["patchedSha256"])throw new Exception("Client changed after patch; refusing to overwrite it.");File.WriteAllBytes(Target,original);}
            if(HashFile(Target)!=Expected)throw new Exception("Restore verification failed.");
            Console.WriteLine("Original metadata restored and verified.");return;
        }
        if(!new[]{"--plan","--apply","--check"}.Contains(mode))throw new Exception("Use --plan, --apply, --check or --restore.");
        var local=Normalize(File.ReadAllText(At("server/Config/GatewayPublicKey.pem")));var publicHash=Hash(Encoding.UTF8.GetBytes(local));
        if(state!=null && Hash(current)==(string?)state["patchedSha256"] && SamePath((string)state["target"]!,Target))
        {
            if((string?)state["publicKeySha256"]!=publicHash)throw new Exception("Patched client and server public key do not match.");
            Console.WriteLine("Client metadata matches this server public key.");return;
        }
        if(mode=="--check")throw new Exception("Client public-key adaptation is missing or has changed.");
        if(Hash(current)!=Expected)throw new Exception("Unsupported client metadata; expected original Steam 1.96.480345.");
        var sourcePath=At("source/Shittim-Server/Services/ClientMetadataPatchService.cs");
        if(!File.Exists(sourcePath))sourcePath=Path.Combine(root,"source/Shittim-Server/Shittim-Server/Services/ClientMetadataPatchService.cs");
        var literal=Regex.Match(File.ReadAllText(sourcePath),@"private const string OfficialGatewayPublicKeyPem =([\s\S]*?);");
        if(!literal.Success)throw new Exception("Pinned upstream key definition missing.");
        var official=Normalize(string.Concat(Regex.Matches(literal.Groups[1].Value,"\"(?:[^\"\\\\]|\\\\.)*\"").Select(m=>JsonSerializer.Deserialize<string>(m.Value))));
        foreach(var pem in new[]{local,official}){using var rsa=RSA.Create();rsa.ImportFromPem(pem);if(Encoding.ASCII.GetByteCount(pem)!=799||rsa.KeySize!=4096)throw new Exception("Unexpected RSA-4096 public-key layout.");}
        var patched=(byte[])current.Clone();var chunks=new JsonArray();int start=0;
        foreach(var length in new[]{272,272,255})
        {
            var from=Encoding.ASCII.GetBytes(official.Substring(start,length));var to=Encoding.ASCII.GetBytes(local.Substring(start,length));start+=length;
            var offset=current.AsSpan().IndexOf(from);
            if(offset<0||current.AsSpan(offset+1).IndexOf(from)>=0)throw new Exception("Key chunk missing or ambiguous.");
            to.CopyTo(patched,offset);chunks.Add(new JsonObject { ["offset"]=offset,["length"]=length });
        }
        var backup=At("private/original-global-metadata.dat");
        var plan=new JsonObject { ["target"]=Target,["backup"]=backup,["originalSha256"]=Expected,["patchedSha256"]=Hash(patched),["publicKeySha256"]=publicHash,["chunks"]=chunks };
        if(mode=="--plan"){Write(At("gateway-key-plan.json"),plan);Console.WriteLine(plan.ToJsonString());return;}
        if(!JsonNode.DeepEquals(Read(At("gateway-key-plan.json")),plan))throw new Exception("Plan changed; run --plan again.");
        Directory.CreateDirectory(Path.GetDirectoryName(backup)!);
        if(File.Exists(backup)){if(HashFile(backup)!=Expected)throw new Exception("Existing backup hash mismatch.");}
        else {using var b=new FileStream(backup,FileMode.CreateNew);b.Write(current);}
        Write(At("private/gateway-key-state.json"),plan);
        try
        {
            using(var f=new FileStream(Target,FileMode.Open,FileAccess.Write)){foreach(var chunk in chunks){int offset=(int)chunk!["offset"]!,length=(int)chunk["length"]!;f.Position=offset;f.Write(patched,offset,length);}f.Flush(true);}
            if(HashFile(Target)!=(string?)plan["patchedSha256"])throw new Exception("Patch verification failed.");
        }
        catch{File.WriteAllBytes(Target,current);throw;}
        Console.WriteLine("Three public-key chunks applied; full original backup retained.");
    }
}
